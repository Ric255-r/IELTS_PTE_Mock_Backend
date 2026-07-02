import asyncio
import json
from datetime import datetime

from fastapi import BackgroundTasks, HTTPException
from fastapi_jwt import JwtAuthorizationCredentials
from openai import APIStatusError, OpenAI

from app.controllers.notifications_controller import create_notification
from app.core.audit import audit_action
from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
  get_max_prompt_context_chars,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.core.serializer import escape_raw_latex_json, serialize_data
from app.dependencies.auth import get_authenticated_user, token_subject
from app.models import (
  AIProcessingJobs,
  MaterialChunks,
  MaterialSummaries,
  PracticeQuestionOptions,
  PracticeQuestions,
  PracticeSets,
  StudyMaterials,
  User,
)
from app.schemas.requests.practice_sets import GeneratePracticeSetRequest

import math

_MAX_PRACTICE_CONTEXT_CHARS = get_max_prompt_context_chars()


async def generate_practice_set(
  material_id: int,
  request: GeneratePracticeSetRequest,
  background_tasks: BackgroundTasks,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  user = await get_authenticated_user(auth_user)
  material = await _get_user_material(material_id, user.id)

  await _validate_material_can_generate_practice(material)

  job = await _create_practice_generation_job(material, user, request)
  await _mark_material_as_generating_quiz(material)

  background_tasks.add_task(_process_practice_generation_job, material.id, job.id)

  return {
    "status": "success",
    "message": "Practice generation started",
    "data": {
      "material_id": material.id,
      "job": _serialize_job(job),
    },
  }


async def _process_practice_generation_job(material_id: int, job_id: int) -> None:
  material = await StudyMaterials.get_or_none(id=material_id)
  job = await AIProcessingJobs.get_or_none(id=job_id)
  if not material or not job:
    return

  try:
    job_options = _get_generation_options_from_job(job)

    await _set_generation_job_progress(
      material,
      job,
      current_step="Mengambil konteks materi...",
      progress_percentage=25,
    )

    summary = await _get_material_summary(material)
    chunks = await _get_material_chunks(material)
    context_text = _build_practice_context(chunks, summary)

    await _set_generation_job_progress(
      material,
      job,
      current_step="Membuat soal latihan dengan AI...",
      progress_percentage=50,
    )

    ai_data = await _generate_practice_data_with_ai(
      chunks=chunks,
      material=material,
      summary=summary,
      context_text=context_text,
      job_options=job_options,
    )
    valid_questions = _get_valid_generated_questions(ai_data, job_options)

    await _set_generation_job_progress(
      material,
      job,
      current_step="Menyimpan soal latihan...",
      progress_percentage=75,
    )

    practice_set = await _save_practice_set_from_ai_data(
      material=material,
      ai_data=ai_data,
      questions=valid_questions,
      job_options=job_options,
    )

    await _mark_practice_job_success(
      material=material,
      job=job,
      practice_set=practice_set,
      generated_question_count=len(valid_questions),
    )
  except Exception as exc:
    await _mark_practice_job_failed(material, job, exc)


async def generate_practice_for_existing_job(
  material: StudyMaterials,
  job: AIProcessingJobs,
  *,
  start_progress: int = 25,
  generate_progress: int = 50,
  save_progress: int = 75,
) -> PracticeSets:
  job_options = _get_generation_options_from_job(job)

  await _set_generation_job_progress(
    material,
    job,
    current_step="Mengambil konteks materi untuk soal...",
    progress_percentage=start_progress,
  )

  summary = await _get_material_summary(material)
  chunks = await _get_material_chunks(material)
  context_text = _build_practice_context(chunks, summary)

  await _set_generation_job_progress(
    material,
    job,
    current_step="Membuat soal latihan dengan AI...",
    progress_percentage=generate_progress,
  )

  ai_data = await _generate_practice_data_with_ai(
    chunks=chunks,
    material=material,
    summary=summary,
    context_text=context_text,
    job_options=job_options,
  )
  valid_questions = _get_valid_generated_questions(ai_data, job_options)

  await _set_generation_job_progress(
    material,
    job,
    current_step="Menyimpan soal latihan...",
    progress_percentage=save_progress,
  )

  practice_set = await _save_practice_set_from_ai_data(
    material=material,
    ai_data=ai_data,
    questions=valid_questions,
    job_options=job_options,
  )

  await _mark_practice_job_success(
    material=material,
    job=job,
    practice_set=practice_set,
    generated_question_count=len(valid_questions),
  )

  return practice_set


async def get_practice_sets_by_material(
  material_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  subject = token_subject(auth_user)
  material = await StudyMaterials.get_or_none(id=material_id, user_id=subject.get("id"))
  if not material:
    raise HTTPException(status_code=404, detail="Study material not found")

  practice_sets = await PracticeSets.filter(material=material).order_by("-created_at")
  serialized_practice_sets = []

  for practice_set in practice_sets:
    serialized_practice_sets.append(_serialize_practice_set(practice_set))

  return {
    "status": "success",
    "message": "Practice sets fetched",
    "data": serialized_practice_sets,
  }


async def get_practice_set_detail(
  practice_set_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  subject = token_subject(auth_user)
  practice_set = await PracticeSets.get_or_none(
    id=practice_set_id,
    user_id=subject.get("id"),
  )
  if not practice_set:
    raise HTTPException(status_code=404, detail="Practice set not found")

  questions = await PracticeQuestions.filter(practice_set=practice_set).order_by(
    "order_number"
  )
  serialized_questions = []

  for question in questions:
    options = await PracticeQuestionOptions.filter(question=question).order_by(
      "option_label"
    )
    serialized_question = _serialize_question(question, options)
    serialized_questions.append(serialized_question)

  return {
    "status": "success",
    "message": "Practice set fetched",
    "data": {
      "practice_set": _serialize_practice_set(practice_set),
      "questions": serialized_questions,
    },
  }


async def _get_user_material(material_id: int, user_id: int) -> StudyMaterials:
  material = await StudyMaterials.get_or_none(id=material_id, user_id=user_id)
  if not material:
    raise HTTPException(status_code=404, detail="Study material not found")
  return material


async def _validate_material_can_generate_practice(material: StudyMaterials) -> None:
  active_job = await AIProcessingJobs.filter(
    material=material,
    status__in=["PENDING", "RUNNING"],
  ).first()
  if active_job:
    raise HTTPException(status_code=409, detail="Material is already being processed")

  chunk_count = await MaterialChunks.filter(material=material).count()
  summary = await _get_material_summary(material)
  if chunk_count == 0 and not summary:
    raise HTTPException(
      status_code=422,
      detail="Material has no chunks or summary yet",
    )


async def _create_practice_generation_job(
  material: StudyMaterials,
  user: User,
  request: GeneratePracticeSetRequest,
) -> AIProcessingJobs:
  with audit_action("generate_practice_set", {"module": "practice_sets"}):
    job = await AIProcessingJobs.create(
      material=material,
      user=user,
      job_type="QUIZ_GENERATION",
      status="PENDING",
      current_step="Materi masuk antrean generate soal",
      progress_percentage=10,
      metadata={
        "question_count": request.question_count,
        "question_types": request.question_types,
        "difficulty": request.difficulty,
      },
    )

  return job


async def _mark_material_as_generating_quiz(material: StudyMaterials) -> None:
  material.processing_status = "GENERATING_QUIZ"
  material.error_message = None
  await material.save()


def _get_generation_options_from_job(job: AIProcessingJobs) -> dict:
  metadata = job.metadata or {}

  return {
    "question_count": int(metadata.get("question_count") or 10),
    "question_types": metadata.get("question_types") or ["MULTIPLE_CHOICE", "ESSAY"],
    "difficulty": metadata.get("difficulty") or "MIXED",
  }


async def _get_material_chunks(material: StudyMaterials) -> list[MaterialChunks]:
  return await MaterialChunks.filter(material=material).order_by("chunk_index")


async def _get_material_summary(material: StudyMaterials) -> MaterialSummaries | None:
  return (
    await MaterialSummaries.filter(material=material, summary_type="DETAILED")
    .order_by("-created_at")
    .first()
  )


def _build_practice_context(
  chunks: list[MaterialChunks],
  summary: MaterialSummaries | None,
) -> str:
  context_parts = []
  total_chars = 0

  for index, chunk in enumerate(chunks, start=1):
    content = chunk.content.strip()
    if not content:
      continue

    next_total_chars = total_chars + len(content)
    if next_total_chars > _MAX_PRACTICE_CONTEXT_CHARS:
      break

    context_parts.append(
      f"[Bagian {index}, halaman {chunk.start_page}-{chunk.end_page}]\n{content}"
    )
    total_chars = next_total_chars

  context_text = "\n\n".join(context_parts)
  if context_text:
    return context_text

  if summary and summary.content:
    return f"[Ringkasan materi]\n{summary.content.strip()}"

  raise HTTPException(status_code=422, detail="Material context is empty")


async def _generate_practice_data_with_ai(
  *,
  chunks: list[MaterialChunks],
  material: StudyMaterials,
  summary: MaterialSummaries | None,
  context_text: str,
  job_options: dict,
) -> dict:
  # Strategi 2: Map-Reduce (jika materi berupa buku tebal > 10 chunks)
  if len(chunks) > 10:
    return await _generate_map_reduce_practice(
      material=material,
      summary=summary,
      chunks=chunks,
      job_options=job_options,
    )

  summary_content = None
  if summary:
    summary_content = summary.content

  response = await asyncio.to_thread(
    _request_deepseek_practice_generation,
    title=material.title,
    summary_content=summary_content,
    context_text=context_text,
    question_count=job_options["question_count"],
    question_types=job_options["question_types"],
    difficulty=job_options["difficulty"],
  )

  content = response.choices[0].message.content
  return _parse_ai_json(content)


def _group_material_chunks_into_batches(
  chunks_list: list[MaterialChunks],
) -> list[list[MaterialChunks]]:
  """
  ==============================================================================
  PIPELINE MAP-REDUCE KUIS: GRUP BAGIAN (BATCHING ENGINE)
  ==============================================================================
  Mengelompokkan potongan teks (chunks) Tortoise ORM ke dalam beberapa kelompok
  batch besar. Setiap batch dibatasi agar total panjang karakternya tidak melebihi
  kapasitas aman model AI sesuai MAX_PRACTICE_CONTEXT_CHARS.
  """
  batches_list = []
  current_batch = []
  current_character_count = 0

  for chunk in chunks_list:
    chunk_character_length = len(chunk.content or "")

    # Jika batch saat ini tidak kosong dan penambahan chunk baru melebihi limit context.
    if current_batch and (current_character_count + chunk_character_length > 22000):
      # Simpan batch saat ini ke list penampung utama
      batches_list.append(current_batch)
      # Reset penampung batch sementara
      current_batch = []
      current_character_count = 0

    current_batch.append(chunk)
    current_character_count += chunk_character_length

  # Masukkan sisa batch terakhir jika ada data tersisa
  if current_batch:
    batches_list.append(current_batch)

  return batches_list


def _build_practice_context_for_batch(
  batch_chunks: list[MaterialChunks],
) -> str:
  """
  ==============================================================================
  PIPELINE MAP-REDUCE KUIS: PEMBUAT TEKS KONTEKS BATCH
  ==============================================================================
  Merakit potongan teks (chunks) dari satu batch tertentu menjadi satu string teks
  konteks lengkap dengan nomor halaman asli untuk memandu perumusan soal kuis.
  """
  context_parts = []
  for index, chunk in enumerate(batch_chunks, start=1):
    content = (chunk.content or "").strip()
    if not content:
      continue
    context_parts.append(
      f"[Bagian {index}, halaman {chunk.start_page}-{chunk.end_page}]\n{content}"
    )
  return "\n\n".join(context_parts)


async def _generate_practice_data_for_single_batch(
  *,
  material: StudyMaterials,
  summary: MaterialSummaries | None,
  context_text: str,
  question_count: int,
  job_options: dict,
) -> dict:
  """
  ==============================================================================
  PIPELINE MAP-REDUCE KUIS: TAHAP MAP CALL (PEMBUAT KUIS MINI BATCH)
  ==============================================================================
  Mengirimkan porsi teks batch dan jumlah soal kuis mini yang harus dibuat ke API
  DeepSeek. Mengembalikan objek dictionary yang berisi butir kuis terkompresi.
  """
  summary_content = None
  if summary:
    summary_content = summary.content

  response = await asyncio.to_thread(
    _request_deepseek_practice_generation,
    title=material.title,
    summary_content=summary_content,
    context_text=context_text,
    question_count=question_count,
    question_types=job_options["question_types"],
    difficulty=job_options["difficulty"],
  )

  content = response.choices[0].message.content
  return _parse_ai_json(content)


async def _generate_map_reduce_practice(
  *,
  material: StudyMaterials,
  summary: MaterialSummaries | None,
  chunks: list[MaterialChunks],
  job_options: dict,
) -> dict:
  """
  ==============================================================================
  PIPELINE MAP-REDUCE KUIS: TAHAP MAP-REDUCE ENGINE UTAMA
  ==============================================================================
  Metode utama untuk merumuskan soal kuis dari buku tebal (> 10 chunks).
  Mengirimkan batches secara paralel ke DeepSeek, lalu menggabungkan (Reduce)
  daftar kuis di level Python.
  """
  # 1. Kelompokkan chunks menjadi beberapa batch besar sesuai batas context kuis.
  chunk_batches = _group_material_chunks_into_batches(chunks)
  total_batches = len(chunk_batches)

  # 2. Ambil total jumlah soal kuis yang diminta oleh pengguna
  total_requested_questions = job_options["question_count"]

  # 3. Alokasikan jumlah soal kuis secara adil untuk setiap batch
  questions_to_generate_per_batch = max(
    1, math.ceil(total_requested_questions / total_batches)
  )

  # 4. Buat daftar tugas asinkron (tasks) untuk diproses secara paralel
  async_tasks = []
  for batch in chunk_batches:
    # Bangun konteks teks khusus untuk batch saat ini
    batch_context_text = _build_practice_context_for_batch(batch)

    # Masukkan pemanggilan API batch ke daftar tugas paralel
    async_tasks.append(
      _generate_practice_data_for_single_batch(
        material=material,
        summary=summary,
        context_text=batch_context_text,
        question_count=questions_to_generate_per_batch,
        job_options=job_options,
      )
    )

  # 5. Jalankan pemanggilan asinkron secara paralel (bersamaan) demi performa optimal
  batch_generation_results = await asyncio.gather(*async_tasks, return_exceptions=True)

  # 6. TAHAP REDUCE: Gabungkan hasil kuis dari semua batch ke list utama di level Python
  accumulated_questions_list = []
  for result in batch_generation_results:
    # Lewati jika ada kegagalan teknis pada batch tertentu agar proses tidak mati total
    if isinstance(result, Exception):
      continue

    batch_questions = result.get("questions", [])
    if isinstance(batch_questions, list):
      accumulated_questions_list.extend(batch_questions)

  # 7. Pengaman: Pastikan setidaknya ada soal yang berhasil dibuat
  if not accumulated_questions_list:
    raise HTTPException(
      status_code=502,
      detail="Gagal merumuskan soal latihan dari semua bagian materi buku",
    )

  # 8. Potong list soal agar jumlahnya tepat sesuai dengan permintaan pengguna
  final_questions_list = accumulated_questions_list[:total_requested_questions]

  # 9. Kembalikan format JSON kuis final terstruktur
  return {
    "title": f"Latihan Soal {material.title}",
    "questions": final_questions_list,
  }


def _request_deepseek_practice_generation(
  *,
  title: str,
  summary_content: str | None,
  context_text: str,
  question_count: int,
  question_types: list[str],
  difficulty: str,
):
  api_key = get_deepseek_api_key()
  if not api_key:
    raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")

  messages = _build_practice_generation_messages(
    title=title,
    summary_content=summary_content,
    context_text=context_text,
    question_count=question_count,
    question_types=question_types,
    difficulty=difficulty,
  )

  client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
  try:
    return client.chat.completions.create(
      model=get_deepseek_chat_model_flash(),
      messages=messages,
      stream=False,
      reasoning_effort="medium",
      # extra_body={"thinking": {"type": "enabled"}},
    )
  except APIStatusError as exc:
    raise_deepseek_http_exception(exc)


def _build_practice_generation_messages(
  *,
  title: str,
  summary_content: str | None,
  context_text: str,
  question_count: int,
  question_types: list[str],
  difficulty: str,
) -> list[dict]:
  system_message = {
    "role": "system",
    "content": (
      "You are a study question generator for a learning app. "
      "Use only the provided material. Answer in Indonesian. "
      "Return valid JSON only, without markdown fences or extra text. "
      "ATURAN RUMUS MATEMATIKA: Jika ada rumus matematika, tulis rumusnya "
      "dengan LaTeX agar bisa dirender di aplikasi. Gunakan \\( ... \\) hanya "
      "untuk rumus inline yang sangat pendek, maksimal 20 karakter, seperti "
      "\\(x^2\\) atau \\(E=mc^2\\). Untuk pecahan (\\frac), akar (\\sqrt), "
      "perkalian simbolik (\\times atau \\cdot), integral, matriks, cases, "
      "aligned, atau rumus panjang, selalu gunakan \\[ ... \\] pada baris "
      "terpisah dengan baris kosong sebelum dan sesudahnya. Jangan gunakan "
      "$$...$$. Jangan menaruh display math di tengah kalimat atau bullet. Untuk materi "
      "non-matematika, tetap gunakan teks biasa di dalam nilai JSON. Jangan gunakan "
      "LaTeX untuk kalimat biasa, label, mata uang, satuan sederhana seperti "
      "m/cm/km/kg/s, atau teks non-rumus. Jangan tampilkan source LaTeX mentah."
    ),
  }

  user_message = {
    "role": "user",
    "content": _build_practice_generation_prompt(
      title=title,
      summary_content=summary_content,
      context_text=context_text,
      question_count=question_count,
      question_types=question_types,
      difficulty=difficulty,
    ),
  }

  return [system_message, user_message]


def _build_practice_generation_prompt(
  *,
  title: str,
  summary_content: str | None,
  context_text: str,
  question_count: int,
  question_types: list[str],
  difficulty: str,
) -> str:
  question_types_text = ", ".join(question_types)

  return (
    f"Judul materi: {title}\n\n"
    f"Ringkasan materi:\n{summary_content or '-'}\n\n"
    f"Konteks materi:\n{context_text}\n\n"
    f"Jumlah soal: {question_count}\n"
    f"Tipe soal yang boleh dibuat: {question_types_text}\n"
    f"Tingkat kesulitan: {difficulty}\n\n"
    "Buat soal latihan berdasarkan materi di atas.\n"
    "Untuk MULTIPLE_CHOICE, buat 4 opsi A-D dan tepat satu opsi benar.\n"
    "Untuk ESSAY, sertakan answer_key dan explanation.\n"
    "Gunakan format JSON berikut:\n"
    "{\n"
    '  "title": "Latihan Soal ...",\n'
    '  "questions": [\n'
    "    {\n"
    '      "type": "MULTIPLE_CHOICE",\n'
    '      "question": "Teks soal",\n'
    '      "difficulty": "MEDIUM",\n'
    '      "options": [\n'
    '        {"label": "A", "text": "Opsi A", "is_correct": false},\n'
    '        {"label": "B", "text": "Opsi B", "is_correct": true},\n'
    '        {"label": "C", "text": "Opsi C", "is_correct": false},\n'
    '        {"label": "D", "text": "Opsi D", "is_correct": false}\n'
    "      ],\n"
    '      "explanation": "Pembahasan jawaban"\n'
    "    },\n"
    "    {\n"
    '      "type": "ESSAY",\n'
    '      "question": "Teks soal essay",\n'
    '      "difficulty": "MEDIUM",\n'
    '      "answer_key": "Poin jawaban ideal",\n'
    '      "explanation": "Pembahasan jawaban"\n'
    "    }\n"
    "  ]\n"
    "}"
  )


def _parse_ai_json(content: str) -> dict:
  cleaned_content = _remove_markdown_json_fence(content)
  fixed_content = escape_raw_latex_json(cleaned_content)

  try:
    return json.loads(fixed_content)
  except json.JSONDecodeError as exc:
    raise HTTPException(
      status_code=502,
      detail="AI returned invalid practice JSON",
    ) from exc


def _remove_markdown_json_fence(content: str) -> str:
  cleaned_content = content.strip()
  if not cleaned_content.startswith("```"):
    return cleaned_content

  lines = cleaned_content.splitlines()
  if lines and lines[0].strip().startswith("```"):
    lines = lines[1:]
  if lines and lines[-1].strip() == "```":
    lines = lines[:-1]

  return "\n".join(lines).strip()


def _get_valid_generated_questions(data: dict, job_options: dict) -> list[dict]:
  questions = data.get("questions")
  if not isinstance(questions, list) or not questions:
    raise HTTPException(status_code=502, detail="AI did not return any questions")

  valid_questions = []
  allowed_types = job_options["question_types"]

  for raw_question in questions:
    if _is_valid_generated_question(raw_question, allowed_types):
      valid_questions.append(raw_question)

  if not valid_questions:
    raise HTTPException(status_code=502, detail="AI returned no valid questions")

  return valid_questions


def _is_valid_generated_question(raw_question: dict, allowed_types: list[str]) -> bool:
  if not isinstance(raw_question, dict):
    return False

  question_type = _get_question_type(raw_question)
  question_text = _get_question_text(raw_question)

  if question_type not in allowed_types:
    return False
  if not question_text:
    return False

  if question_type == "MULTIPLE_CHOICE":
    return _has_valid_multiple_choice_options(raw_question)

  return True


def _has_valid_multiple_choice_options(raw_question: dict) -> bool:
  options = raw_question.get("options")
  if not isinstance(options, list):
    return False
  if len(options) < 2:
    return False

  correct_option_count = 0
  for option in options:
    if isinstance(option, dict) and option.get("is_correct") is True:
      correct_option_count += 1

  return correct_option_count == 1


async def _save_practice_set_from_ai_data(
  *,
  material: StudyMaterials,
  ai_data: dict,
  questions: list[dict],
  job_options: dict,
) -> PracticeSets:
  with audit_action("create_practice_set", {"module": "practice_sets"}):
    practice_set = await _create_practice_set(material, ai_data, questions, job_options)

    for index, raw_question in enumerate(questions, start=1):
      question = await _create_practice_question(
        practice_set=practice_set,
        material=material,
        raw_question=raw_question,
        order_number=index,
        fallback_difficulty=job_options["difficulty"],
      )

      question_type = _get_question_type(raw_question)
      if question_type == "MULTIPLE_CHOICE":
        await _create_practice_question_options(question, raw_question)

  return practice_set


async def _create_practice_set(
  material: StudyMaterials,
  ai_data: dict,
  questions: list[dict],
  job_options: dict,
) -> PracticeSets:
  practice_set_title = ai_data.get("title")
  if not practice_set_title:
    practice_set_title = f"Latihan Soal {material.title}"

  return await PracticeSets.create(
    material=material,
    user_id=material.user_id,
    title=str(practice_set_title)[:255],
    difficulty=job_options["difficulty"],
    question_count=len(questions),
    provider="DEEPSEEK",
    model=get_deepseek_chat_model_flash(),
  )


async def _create_practice_question(
  *,
  practice_set: PracticeSets,
  material: StudyMaterials,
  raw_question: dict,
  order_number: int,
  fallback_difficulty: str,
) -> PracticeQuestions:
  question_difficulty = _get_question_difficulty(raw_question, fallback_difficulty)
  question_explanation = _get_question_explanation(raw_question)

  return await PracticeQuestions.create(
    practice_set=practice_set,
    material=material,
    question_type=_get_question_type(raw_question),
    question_text=_get_question_text(raw_question),
    explanation=question_explanation,
    difficulty=question_difficulty,
    source_chunk=None,
    order_number=order_number,
  )


async def _create_practice_question_options(
  question: PracticeQuestions,
  raw_question: dict,
) -> None:
  raw_options = raw_question.get("options") or []

  for index, raw_option in enumerate(raw_options):
    if not isinstance(raw_option, dict):
      continue

    option_text = str(raw_option.get("text") or "").strip()
    if not option_text:
      continue

    await PracticeQuestionOptions.create(
      question=question,
      option_label=_get_option_label(raw_option, index),
      option_text=option_text,
      is_correct=raw_option.get("is_correct") is True,
    )


def _get_question_type(raw_question: dict) -> str:
  return str(raw_question.get("type") or "").strip().upper()


def _get_question_text(raw_question: dict) -> str:
  return str(raw_question.get("question") or "").strip()


def _get_question_difficulty(raw_question: dict, fallback_difficulty: str) -> str:
  difficulty = (
    str(raw_question.get("difficulty") or fallback_difficulty).strip().upper()
  )
  if difficulty == "MIXED":
    return "MEDIUM"
  return difficulty


def _get_question_explanation(raw_question: dict) -> str | None:
  explanation = raw_question.get("explanation") or raw_question.get("answer_key") or ""
  cleaned_explanation = str(explanation).strip()
  if not cleaned_explanation:
    return None
  return cleaned_explanation


def _get_option_label(raw_option: dict, index: int) -> str:
  option_label = raw_option.get("label")
  if not option_label:
    option_label = chr(ord("A") + index)
  return str(option_label).strip().upper()[:10]


async def _set_generation_job_progress(
  material: StudyMaterials,
  job: AIProcessingJobs,
  *,
  current_step: str,
  progress_percentage: int,
) -> None:
  material.processing_status = "GENERATING_QUIZ"
  material.error_message = None

  job.status = "RUNNING"
  job.current_step = current_step
  job.progress_percentage = progress_percentage
  if job.started_at is None:
    job.started_at = datetime.now()

  await material.save()
  await job.save()


async def _mark_practice_job_success(
  *,
  material: StudyMaterials,
  job: AIProcessingJobs,
  practice_set: PracticeSets,
  generated_question_count: int,
) -> None:
  metadata = job.metadata or {}

  material.processing_status = "READY"
  material.error_message = None

  job.status = "SUCCESS"
  job.current_step = "Soal latihan selesai dibuat"
  job.progress_percentage = 100
  job.finished_at = datetime.now()
  job.error_message = None
  job.metadata = {
    **metadata,
    "deepseek_model": get_deepseek_chat_model_flash(),
    "practice_set_id": practice_set.id,
    "generated_question_count": generated_question_count,
  }

  await material.save()
  await job.save()
  await create_notification(
    user_id=job.user_id,
    notification_type="PRACTICE_SET_READY",
    title="Soal latihan selesai dibuat",
    message=f"Soal latihan untuk {material.title} sudah tersedia.",
    data={
      "material_id": material.id,
      "job_id": job.id,
      "practice_set_id": practice_set.id,
    },
  )


async def _mark_practice_job_failed(
  material: StudyMaterials,
  job: AIProcessingJobs,
  exc: Exception,
) -> None:
  if isinstance(exc, HTTPException):
    error_message = exc.detail
  else:
    error_message = str(exc)

  material.processing_status = "READY"
  material.error_message = None

  job.status = "FAILED"
  job.current_step = "Gagal membuat soal latihan"
  job.error_message = error_message
  job.finished_at = datetime.now()

  await material.save()
  await job.save()

  # Kirim notifikasi kegagalan membuat kuis
  await create_notification(
    user_id=job.user_id,
    notification_type="QUIZ_FAILED",
    title="Gagal Membuat Soal Latihan",
    message=f"Soal latihan untuk materi '{material.title}' gagal dibuat oleh AI: {error_message}",
    data={"material_id": material.id, "job_id": job.id, "error": error_message},
  )


def _serialize_job(job: AIProcessingJobs) -> dict:
  return serialize_data(
    {
      "id": job.id,
      "material_id": job.material_id,
      "job_type": job.job_type,
      "status": job.status,
      "current_step": job.current_step,
      "progress_percentage": job.progress_percentage,
      "started_at": job.started_at,
      "finished_at": job.finished_at,
      "error_message": job.error_message,
      "metadata": job.metadata,
    }
  )


def _serialize_practice_set(practice_set: PracticeSets) -> dict:
  return serialize_data(
    {
      "id": practice_set.id,
      "material_id": practice_set.material_id,
      "user_id": practice_set.user_id,
      "title": practice_set.title,
      "difficulty": practice_set.difficulty,
      "question_count": practice_set.question_count,
      "provider": practice_set.provider,
      "model": practice_set.model,
      "created_at": practice_set.created_at,
      "updated_at": practice_set.updated_at,
    }
  )


def _serialize_question(
  question: PracticeQuestions,
  options: list[PracticeQuestionOptions],
) -> dict:
  serialized_options = []

  for option in options:
    serialized_options.append(_serialize_question_option(option))

  return serialize_data(
    {
      "id": question.id,
      "practice_set_id": question.practice_set_id,
      "material_id": question.material_id,
      "question_type": question.question_type,
      "question_text": question.question_text,
      "explanation": question.explanation,
      "difficulty": question.difficulty,
      "source_chunk_id": question.source_chunk_id,
      "order_number": question.order_number,
      "created_at": question.created_at,
      "options": serialized_options,
    }
  )


def _serialize_question_option(option: PracticeQuestionOptions) -> dict:
  return serialize_data(
    {
      "id": option.id,
      "question_id": option.question_id,
      "option_label": option.option_label,
      "option_text": option.option_text,
    }
  )

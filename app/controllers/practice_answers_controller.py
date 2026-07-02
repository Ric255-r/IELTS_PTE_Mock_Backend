import asyncio
import json
from decimal import Decimal

from fastapi import BackgroundTasks, HTTPException
from fastapi_jwt import JwtAuthorizationCredentials
from openai import APIStatusError, OpenAI

from app.core.audit import audit_action
from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.controllers.notifications_controller import (
  broadcast_realtime_event,
  create_notification,
)
from app.dependencies.auth import get_authenticated_user
from app.core.serializer import escape_raw_latex_json, serialize_data
from app.models import (
  MaterialChunks,
  MaterialSummaries,
  PracticeAnswers,
  PracticeAttempts,
  PracticeQuestionOptions,
  PracticeQuestions,
)
from app.schemas.requests.practice_answers import SubmitPracticeAnswerRequest

MAX_ESSAY_GRADING_CONTEXT_CHARS = 12000
ESSAY_GRADING_CONCURRENCY = 5
essay_grading_semaphore = asyncio.Semaphore(ESSAY_GRADING_CONCURRENCY)


async def submit_practice_answer(
  attempt_id: int,
  request: SubmitPracticeAnswerRequest,
  auth_user: JwtAuthorizationCredentials,
  background_tasks: BackgroundTasks,
) -> dict:
  user = await get_authenticated_user(auth_user)
  attempt = await _get_user_attempt(attempt_id, user.id)
  _validate_attempt_is_in_progress(attempt)

  question = await _get_attempt_question(attempt, request.question_id)

  if question.question_type == "MULTIPLE_CHOICE":
    answer = await _submit_multiple_choice_answer(attempt, question, request)
  elif question.question_type == "ESSAY":
    answer = await _submit_essay_answer(attempt, question, request, background_tasks)
  else:
    raise HTTPException(status_code=422, detail="Unsupported question type")

  return {
    "status": "success",
    "message": "Practice answer submitted",
    "data": _serialize_answer(answer),
  }


async def _get_user_attempt(attempt_id: int, user_id: int) -> PracticeAttempts:
  attempt = await PracticeAttempts.get_or_none(id=attempt_id, user_id=user_id)
  if not attempt:
    raise HTTPException(status_code=404, detail="Practice attempt not found")
  return attempt


def _validate_attempt_is_in_progress(attempt: PracticeAttempts) -> None:
  if attempt.status == "IN_PROGRESS":
    return

  raise HTTPException(status_code=409, detail="Practice attempt already completed")


async def _get_attempt_question(
  attempt: PracticeAttempts,
  question_id: int,
) -> PracticeQuestions:
  question = await PracticeQuestions.get_or_none(
    id=question_id,
    practice_set_id=attempt.practice_set_id,
  )
  if not question:
    raise HTTPException(status_code=404, detail="Practice question not found")
  return question


async def _submit_multiple_choice_answer(
  attempt: PracticeAttempts,
  question: PracticeQuestions,
  request: SubmitPracticeAnswerRequest,
) -> PracticeAnswers:
  if request.selected_option_id is None:
    raise HTTPException(status_code=422, detail="selected_option_id is required")

  selected_option = await PracticeQuestionOptions.get_or_none(
    id=request.selected_option_id,
    question=question,
  )
  if not selected_option:
    raise HTTPException(status_code=404, detail="Selected option not found")

  is_correct = selected_option.is_correct is True
  score = Decimal("100.00") if is_correct else Decimal("0.00")

  return await _save_answer_result(
    attempt=attempt,
    question=question,
    selected_option=selected_option,
    essay_answer=None,
    is_correct=is_correct,
    score=score,
    ai_feedback=None,
    ai_explanation=question.explanation,
  )


async def _submit_essay_answer(
  attempt: PracticeAttempts,
  question: PracticeQuestions,
  request: SubmitPracticeAnswerRequest,
  background_tasks: BackgroundTasks,
) -> PracticeAnswers:
  if request.essay_answer is None:
    raise HTTPException(status_code=422, detail="essay_answer is required")

  answer = await _save_answer_result(
    attempt=attempt,
    question=question,
    selected_option=None,
    essay_answer=request.essay_answer,
    is_correct=None,
    score=None,
    ai_feedback="Jawaban sedang dikoreksi oleh AI.",
    ai_explanation=None,
  )
  background_tasks.add_task(
    grade_essay_answer_background,
    answer.id,
    request.essay_answer,
  )
  return answer


async def _save_answer_result(
  *,
  attempt: PracticeAttempts,
  question: PracticeQuestions,
  selected_option: PracticeQuestionOptions | None,
  essay_answer: str | None,
  is_correct: bool | None,
  score: Decimal | None,
  ai_feedback: str | None,
  ai_explanation: str | None,
) -> PracticeAnswers:
  with audit_action("submit_practice_answer", {"module": "practice_answers"}):
    existing_answer = await PracticeAnswers.get_or_none(
      attempt=attempt,
      question=question,
    )

    if existing_answer:
      existing_answer.selected_option = selected_option
      existing_answer.essay_answer = essay_answer
      existing_answer.is_correct = is_correct
      existing_answer.score = score
      existing_answer.ai_feedback = ai_feedback
      existing_answer.ai_explanation = ai_explanation
      await existing_answer.save()
      return existing_answer

    return await PracticeAnswers.create(
      attempt=attempt,
      question=question,
      selected_option=selected_option,
      essay_answer=essay_answer,
      is_correct=is_correct,
      score=score,
      ai_feedback=ai_feedback,
      ai_explanation=ai_explanation,
    )


async def _grade_essay_answer_with_ai(
  question: PracticeQuestions,
  essay_answer: str,
) -> dict:
  summary = await _get_material_summary(question.material_id)
  context_text = await _build_essay_grading_context(question.material_id, summary)

  response = await asyncio.to_thread(
    _request_deepseek_essay_grading,
    question_text=question.question_text,
    essay_answer=essay_answer,
    answer_key=question.explanation,
    summary_content=summary.content if summary else None,
    context_text=context_text,
  )

  content = response.choices[0].message.content
  if not content:
    raise HTTPException(status_code=502, detail="AI returned empty grading response")

  return _parse_ai_json(content)


async def _get_material_summary(material_id: int) -> MaterialSummaries | None:
  return (
    await MaterialSummaries.filter(material_id=material_id, summary_type="DETAILED")
    .order_by("-created_at")
    .first()
  )


async def _build_essay_grading_context(
  material_id: int,
  summary: MaterialSummaries | None,
) -> str:
  if summary and summary.content.strip():
    return f"[Ringkasan materi]\n{summary.content.strip()}"

  chunks = await MaterialChunks.filter(material_id=material_id).order_by("chunk_index")
  context_parts = []
  total_chars = 0

  for index, chunk in enumerate(chunks, start=1):
    content = chunk.content.strip()
    if not content:
      continue

    next_total_chars = total_chars + len(content)
    if next_total_chars > MAX_ESSAY_GRADING_CONTEXT_CHARS:
      break

    context_parts.append(
      f"[Bagian {index}, halaman {chunk.start_page}-{chunk.end_page}]\n{content}"
    )
    total_chars = next_total_chars

  context_text = "\n\n".join(context_parts)
  if context_text:
    return context_text

  return "-"


def _request_deepseek_essay_grading(
  *,
  question_text: str,
  essay_answer: str,
  answer_key: str | None,
  summary_content: str | None,
  context_text: str,
):
  api_key = get_deepseek_api_key()
  if not api_key:
    raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")

  messages = _build_essay_grading_messages(
    question_text=question_text,
    essay_answer=essay_answer,
    answer_key=answer_key,
    summary_content=summary_content,
    context_text=context_text,
  )

  client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
  try:
    return client.chat.completions.create(
      model=get_deepseek_chat_model_flash(),
      messages=messages,
      stream=False,
      reasoning_effort="medium",
    )
  except APIStatusError as exc:
    raise_deepseek_http_exception(exc)


async def grade_essay_answer_background(
  answer_id: int,
  expected_essay_answer: str,
) -> None:
  answer = (
    await PracticeAnswers.filter(id=answer_id)
    .prefetch_related(
      "attempt",
      "question",
    )
    .first()
  )
  if not answer or not answer.attempt or not answer.question:
    return

  if answer.essay_answer != expected_essay_answer:
    return

  try:
    async with essay_grading_semaphore:
      grading_result = await _grade_essay_answer_with_ai(
        answer.question,
        expected_essay_answer,
      )
    score = _get_score_from_grading_result(grading_result)
    is_correct = _get_is_correct_from_grading_result(grading_result, score)

    answer.score = score
    answer.is_correct = is_correct
    answer.ai_feedback = _get_text_from_grading_result(grading_result, "feedback")
    answer.ai_explanation = _get_text_from_grading_result(
      grading_result,
      "explanation",
    )
    await answer.save()

    await _notify_essay_grading_finished(answer, "COMPLETED")
  except Exception as exc:
    answer.score = None
    answer.is_correct = None
    answer.ai_feedback = "Koreksi AI gagal. Silakan coba kirim ulang jawaban."
    answer.ai_explanation = str(exc)
    await answer.save()

    await _notify_essay_grading_finished(answer, "FAILED")


async def _notify_essay_grading_finished(
  answer: PracticeAnswers,
  grading_status: str,
) -> None:
  user_id = answer.attempt.user_id
  payload = {
    "answer_id": answer.id,
    "attempt_id": answer.attempt_id,
    "practice_set_id": answer.attempt.practice_set_id,
    "question_id": answer.question_id,
    "grading_status": grading_status,
  }

  await broadcast_realtime_event(
    {
      "event": "essay_grading_completed",
      "user_id": user_id,
      **payload,
    }
  )

  if grading_status == "COMPLETED":
    await create_notification(
      user_id=user_id,
      notification_type="ESSAY_GRADED",
      title="Jawaban essay selesai dikoreksi",
      message="Satu jawaban essay Anda sudah selesai dikoreksi oleh AI.",
      data=payload,
    )
  else:
    await create_notification(
      user_id=user_id,
      notification_type="ESSAY_GRADING_FAILED",
      title="Koreksi essay gagal",
      message="Koreksi AI untuk satu jawaban essay gagal. Silakan kirim ulang jawaban.",
      data=payload,
    )


def _build_essay_grading_messages(
  *,
  question_text: str,
  essay_answer: str,
  answer_key: str | None,
  summary_content: str | None,
  context_text: str,
) -> list[dict]:
  system_message = {
    "role": "system",
    "content": (
      "You are an essay answer grader for a study app. "
      "Grade semantic correctness, not exact wording. "
      "Use only the provided question, answer key, summary, and material context. "
      "Answer in Indonesian. Return valid JSON only, without markdown fences. "
      "ATURAN RUMUS MATEMATIKA: Jika ada rumus matematika, tulis rumusnya "
      "dengan LaTeX agar bisa dirender di aplikasi Flutter. Gunakan \\( ... \\) "
      "hanya untuk rumus inline yang sangat pendek, maksimal 20 karakter, seperti "
      "\\(x^2\\) atau \\(E=mc^2\\). Untuk pecahan (\\frac), akar (\\sqrt), "
      "perkalian simbolik (\\times atau \\cdot), integral, matriks, cases, "
      "aligned, atau rumus panjang, selalu gunakan \\[ ... \\] pada baris "
      "terpisah dengan baris kosong sebelum dan sesudahnya. Jangan gunakan "
      "$$...$$. Jangan menaruh display math di tengah kalimat atau bullet. Untuk materi "
      "non-matematika, tetap gunakan teks biasa di dalam nilai JSON. Jangan gunakan "
      "LaTeX untuk kalimat biasa, label, mata uang, satuan sederhana seperti "
      "m/cm/km/kg/s, atau teks non-rumus. Jangan tampilkan source LaTeX mentah. "
      "Nilai feedback dan explanation boleh berisi Markdown ringan, tetapi jangan "
      "gunakan nested bullet."
    ),
  }

  user_message = {
    "role": "user",
    "content": _build_essay_grading_prompt(
      question_text=question_text,
      essay_answer=essay_answer,
      answer_key=answer_key,
      summary_content=summary_content,
      context_text=context_text,
    ),
  }

  return [system_message, user_message]


def _build_essay_grading_prompt(
  *,
  question_text: str,
  essay_answer: str,
  answer_key: str | None,
  summary_content: str | None,
  context_text: str,
) -> str:
  return (
    f"Soal:\n{question_text}\n\n"
    f"Jawaban mahasiswa:\n{essay_answer}\n\n"
    f"Kunci jawaban / pembahasan:\n{answer_key or '-'}\n\n"
    f"Ringkasan materi:\n{summary_content or '-'}\n\n"
    f"Konteks materi:\n{context_text}\n\n"
    "Nilai jawaban secara semantik. Jangan menuntut kata-kata yang sama persis "
    "jika maknanya benar. Beri skor 0 sampai 100.\n\n"
    "Instruksi isi field:\n"
    "- feedback: tulis umpan balik singkat untuk mahasiswa. Jelaskan bagian yang "
    "sudah benar, bagian yang kurang/salah, dan saran belajar berikutnya.\n"
    "- explanation: WAJIB berisi pembahasan yang membantu mahasiswa mengetahui "
    "jawaban yang benar secara spesifik. Mulai dengan jawaban ideal/ringkasan "
    "konsep yang benar sesuai soal, lalu jelaskan mengapa jawaban mahasiswa "
    "mendapat skor tersebut. Jangan hanya membahas kesalahan mahasiswa. Jika "
    "jawaban mahasiswa kurang lengkap, sebutkan contoh poin jawaban benar yang "
    "seharusnya ditulis. Jika soal meminta daftar/contoh, berikan daftar/contoh "
    "yang benar sesuai jumlah minimal pada soal.\n"
    "- Gunakan bahasa Indonesia yang jelas, langsung, dan sesuai konteks materi. "
    "Jangan mengarang di luar kunci jawaban, ringkasan, atau konteks materi.\n"
    "- Format matematika harus kompatibel dengan renderer aplikasi: gunakan \\( ... \\) "
    "hanya untuk rumus inline sangat pendek, dan gunakan \\[ ... \\] pada baris "
    "terpisah untuk pecahan, akar, integral, matriks, atau rumus panjang. Jangan "
    "memakai $$...$$ atau menulis LaTeX tanpa delimiter.\n\n"
    "Return JSON dengan format berikut:\n"
    "{\n"
    '  "score": 0,\n'
    '  "is_correct": false,\n'
    '  "feedback": "Umpan balik singkat untuk mahasiswa",\n'
    '  "explanation": "Alasan penilaian dan jawaban ideal"\n'
    "}"
  )


def _parse_ai_json(content: str) -> dict:
  cleaned_content = _remove_markdown_json_fence(content)
  fixed_content = escape_raw_latex_json(cleaned_content)

  try:
    data = json.loads(fixed_content)
  except json.JSONDecodeError as exc:
    raise HTTPException(
      status_code=502,
      detail="AI returned invalid essay grading JSON",
    ) from exc

  if not isinstance(data, dict):
    raise HTTPException(status_code=502, detail="AI returned invalid grading data")

  return data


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


def _get_score_from_grading_result(grading_result: dict) -> Decimal:
  raw_score = grading_result.get("score")

  try:
    score = Decimal(str(raw_score))
  except Exception as exc:
    raise HTTPException(
      status_code=502,
      detail="AI returned invalid essay score",
    ) from exc

  if score < 0:
    return Decimal("0.00")
  if score > 100:
    return Decimal("100.00")
  return score.quantize(Decimal("0.01"))


def _get_is_correct_from_grading_result(grading_result: dict, score: Decimal) -> bool:
  """
  KKM Default Setiap Soal adalah 70.00
  """
  raw_is_correct = grading_result.get("is_correct")
  if isinstance(raw_is_correct, bool):
    return raw_is_correct

  return score >= Decimal("70.00")


def _get_text_from_grading_result(grading_result: dict, field_name: str) -> str | None:
  value = grading_result.get(field_name)
  if value is None:
    return None

  cleaned_value = str(value).strip()
  if not cleaned_value:
    return None

  return cleaned_value


def _serialize_answer(answer: PracticeAnswers) -> dict:
  grading_status = None
  if answer.essay_answer is not None:
    grading_status = "COMPLETED" if answer.score is not None else "PENDING"
    if (
      answer.score is None
      and answer.ai_feedback
      and "gagal" in answer.ai_feedback.lower()
    ):
      grading_status = "FAILED"

  return serialize_data(
    {
      "id": answer.id,
      "attempt_id": answer.attempt_id,
      "question_id": answer.question_id,
      "selected_option_id": answer.selected_option_id,
      "essay_answer": answer.essay_answer,
      "is_correct": answer.is_correct,
      "score": answer.score,
      "ai_feedback": answer.ai_feedback,
      "ai_explanation": answer.ai_explanation,
      "grading_status": grading_status,
      "created_at": answer.created_at,
      "updated_at": answer.updated_at,
    }
  )

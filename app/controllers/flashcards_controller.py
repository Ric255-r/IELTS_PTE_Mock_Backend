import asyncio
import json
from datetime import datetime
from fastapi import BackgroundTasks, HTTPException
from fastapi_jwt import JwtAuthorizationCredentials
from openai import APIStatusError, OpenAI

from app.controllers.gamification_controller import add_xp
from app.controllers.notifications_controller import create_notification
from app.core.audit import audit_action
from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
  get_max_prompt_context_chars,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.core.serializer import escape_raw_latex_json
from app.dependencies.auth import get_authenticated_user, token_subject
from app.models import (
  AIProcessingJobs,
  FlashcardDecks,
  Flashcards,
  MaterialChunks,
  MaterialSummaries,
  StudyMaterials,
  UserFlashcardProgress,
)

_MAX_CONTEXT_CHARS = get_max_prompt_context_chars()


async def list_flashcard_decks(auth_user: JwtAuthorizationCredentials) -> dict:
  """
  Mengambil semua dek flashcard milik pengguna yang terautentikasi.
  """
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  decks = await FlashcardDecks.filter(user_id=user_id).order_by("-created_at")
  items = []

  for deck in decks:
    # Hitung progress
    total_cards = deck.total_cards
    learned_cards = await UserFlashcardProgress.filter(
      user_id=user_id,
      flashcard__deck=deck,
      status="PAHAM",
    ).count()

    items.append(
      {
        "id": deck.id,
        "item_type": "DECK",
        "job_id": None,
        "job_status": "SUCCESS",
        "job_current_step": None,
        "job_progress_percentage": 100,
        "title": deck.title,
        "material_id": deck.material_id,
        "total_cards": total_cards,
        "learned_cards": learned_cards,
        "source_type": deck.source_type,
        "page_start": deck.page_start,
        "page_end": deck.page_end,
        "created_at": deck.created_at.isoformat() if deck.created_at else None,
      }
    )

  active_jobs = (
    await AIProcessingJobs.filter(
      user_id=user_id,
      job_type__in=["FLASHCARD_GENERATION", "SUMMARY_FLASHCARD_PIPELINE"],
      status__in=["PENDING", "RUNNING"],
    )
    .prefetch_related("material")
    .order_by("-created_at")
  )
  material_ids_with_decks = {item["material_id"] for item in items}

  for job in active_jobs:
    material = job.material
    metadata = job.metadata or {}
    if material.id in material_ids_with_decks:
      continue

    items.append(
      {
        "id": -job.id,
        "item_type": "JOB",
        "job_id": job.id,
        "job_status": job.status,
        "job_current_step": job.current_step,
        "job_progress_percentage": job.progress_percentage,
        "title": f"Dek Flashcard {material.title}",
        "material_id": material.id,
        "total_cards": 0,
        "learned_cards": 0,
        "source_type": metadata.get("source") or "SUMMARY",
        "page_start": metadata.get("page_start"),
        "page_end": metadata.get("page_end"),
        "created_at": job.created_at.isoformat() if job.created_at else None,
      }
    )

  return {
    "status": "success",
    "message": "Flashcard decks fetched",
    "data": items,
  }


async def get_flashcard_deck_cards(
  deck_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  """
  Mengambil semua kartu di dalam dek tertentu beserta riwayat progres pengguna.
  """
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  deck = await FlashcardDecks.get_or_none(id=deck_id, user_id=user_id)
  if not deck:
    raise HTTPException(status_code=404, detail="Flashcard deck not found")

  cards = await Flashcards.filter(deck=deck).order_by("id")
  serialized_cards = []

  for card in cards:
    progress = await UserFlashcardProgress.get_or_none(user_id=user_id, flashcard=card)
    progress_data = None
    if progress:
      progress_data = {
        "status": progress.status,
        "repetitions": progress.repetitions,
        "last_reviewed_at": (
          progress.last_reviewed_at.isoformat() if progress.last_reviewed_at else None
        ),
      }
    else:
      progress_data = {
        "status": "BELUM_PAHAM",
        "repetitions": 0,
        "last_reviewed_at": None,
      }

    serialized_cards.append(
      {
        "id": card.id,
        "front_content": card.front_content,
        "back_content": card.back_content,
        "user_progress": progress_data,
      }
    )

  return {
    "status": "success",
    "message": "Flashcards fetched",
    "data": {
      "deck_id": deck.id,
      "deck_title": deck.title,
      "total_cards": deck.total_cards,
      "last_studied_index": deck.last_studied_index,
      "cards": serialized_cards,
    },
  }


async def save_flashcard_progress(
  card_id: int,
  status_req: str,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  """
  Menyimpan pemahaman pengguna pada kartu tertentu.
  """
  user = await get_authenticated_user(auth_user)
  card = await Flashcards.get_or_none(id=card_id)
  if not card:
    raise HTTPException(status_code=404, detail="Flashcard not found")

  # Dapatkan dek untuk verifikasi akses kepemilikan
  deck = await FlashcardDecks.get_or_none(id=card.deck_id, user_id=user.id)
  if not deck:
    raise HTTPException(status_code=403, detail="Access denied to this card")

  cleaned_status = status_req.strip().upper()
  if cleaned_status not in {"PAHAM", "BELUM_PAHAM"}:
    raise HTTPException(status_code=422, detail="Status must be PAHAM or BELUM_PAHAM")

  progress, created = await UserFlashcardProgress.get_or_create(
    user=user,
    flashcard=card,
    defaults={
      "status": cleaned_status,
      "repetitions": 1,
      "last_reviewed_at": datetime.now(),
    },
  )

  xp_gained = 0
  if not created:
    # Update progress yang sudah ada
    progress.repetitions += 1
    progress.last_reviewed_at = datetime.now()
    # Jika sebelumnya BELUM_PAHAM dan sekarang PAHAM, beri apresiasi XP!
    if progress.status != "PAHAM" and cleaned_status == "PAHAM":
      progress.status = "PAHAM"
      xp_gained = 5
    else:
      progress.status = cleaned_status
    await progress.save()
  else:
    # First time review
    if cleaned_status == "PAHAM":
      xp_gained = 5

  if xp_gained > 0:
    await add_xp(user.id, xp_gained)

  return {
    "status": "success",
    "message": "Progress saved successfully",
    "data": {
      "flashcard_id": card.id,
      "status": progress.status,
      "repetitions": progress.repetitions,
      "xp_gained": xp_gained,
    },
  }


async def reset_deck_progress(
  deck_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  """
  Mereset seluruh riwayat progres hafalan di dek tertentu kembali ke awal.
  """
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  deck = await FlashcardDecks.get_or_none(id=deck_id, user_id=user_id)
  if not deck:
    raise HTTPException(status_code=404, detail="Flashcard deck not found")

  cards = await Flashcards.filter(deck=deck)
  card_ids = [c.id for c in cards]

  deleted_count = 0
  if card_ids:
    deleted_count = await UserFlashcardProgress.filter(
      user_id=user_id,
      flashcard_id__in=card_ids,
    ).delete()

  return {
    "status": "success",
    "message": "Progres dek berhasil direset",
    "data": {
      "deck_id": deck.id,
      "deleted_records": deleted_count,
    },
  }


async def save_deck_checkpoint(
  deck_id: int,
  index: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  """
  Menyimpan checkpoint indeks kartu terakhir yang dipelajari pada dek tertentu.
  Dilengkapi pengaman pencocokan user_id.
  """
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  deck = await FlashcardDecks.get_or_none(id=deck_id, user_id=user_id)
  if not deck:
    raise HTTPException(status_code=404, detail="Flashcard deck not found")

  if index < 0 or index >= deck.total_cards:
    raise HTTPException(status_code=422, detail="Indeks kartu di luar batas (out of bounds).")

  deck.last_studied_index = index
  await deck.save()

  return {
    "status": "success",
    "message": "Checkpoint berhasil disimpan",
    "data": {
      "deck_id": deck.id,
      "last_studied_index": deck.last_studied_index,
    },
  }


# ==============================================================================
# PIPELINE GENERASI FLASHCARD DENGAN AI (DEEPSEEK)
# ==============================================================================


async def generate_flashcards_for_existing_job(
  material: StudyMaterials,
  job: AIProcessingJobs,
  *,
  start_progress: int = 75,
  end_progress: int = 100,
) -> FlashcardDecks:
  """
  Fungsi generator flashcard otomatis pada pipeline background upload upload.
  """
  # Ubah status step
  job.current_step = "Mulai merumuskan Flashcard hafalan..."
  job.progress_percentage = start_progress
  job.metadata = {
    **(job.metadata or {}),
    "stage": "GENERATING_FLASHCARD",
    "stage_label": "Menyiapkan flashcard",
  }
  await job.save()

  # Ambil text chunks dari halaman terpilih
  metadata = job.metadata or {}
  page_start = metadata.get("page_start")
  page_end = metadata.get("page_end")

  chunks = await MaterialChunks.filter(material=material).order_by("chunk_index")

  # Filter chunk berdasarkan halaman
  filtered_chunks = chunks
  if page_start is not None or page_end is not None:
    start = page_start or 1
    end = page_end or 99999
    filtered_chunks = [
      c
      for c in chunks
      if c.start_page is not None
      and c.end_page is not None
      and c.start_page <= end
      and c.end_page >= start
    ]

  # Dapatkan context text
  context_parts = []
  total_chars = 0
  for index, chunk in enumerate(filtered_chunks, start=1):
    content = chunk.content.strip()
    if not content:
      continue
    next_chars = total_chars + len(content)
    if next_chars > _MAX_CONTEXT_CHARS:
      break
    context_parts.append(content)
    total_chars = next_chars

  context_text = "\n\n".join(context_parts)
  if not context_text:
    # Fallback ke summary jika kosong
    summary = await MaterialSummaries.filter(
      material=material, summary_type="DETAILED"
    ).first()
    if summary and summary.content:
      context_text = summary.content

  if not context_text:
    raise Exception("Gagal mengumpulkan konteks materi untuk flashcard")

  job.current_step = "Menyusun Flashcard dengan AI..."
  job.progress_percentage = start_progress + int((end_progress - start_progress) / 2)
  job.metadata = {
    **(job.metadata or {}),
    "stage": "GENERATING_FLASHCARD",
    "stage_label": "Menyusun Flashcard dengan AI",
  }
  await job.save()

  # Pemanggilan AI DeepSeek
  ai_data = await _call_deepseek_flashcard_generation(
    title=material.title,
    context_text=context_text,
    source_type="ORIGINAL_DOCUMENT",
  )

  # Simpan dek dan kartu
  deck = await _save_flashcard_deck(
    material=material,
    user_id=job.user_id,
    title=ai_data.get("deck_title") or f"Dek Hafalan {material.title}",
    cards_data=ai_data.get("cards") or [],
    source_type="ORIGINAL_DOCUMENT",
    page_start=page_start,
    page_end=page_end,
  )

  material.processing_status = "READY"
  material.error_message = None
  job.status = "SUCCESS"
  job.current_step = "Dek Flashcard selesai disusun"
  job.progress_percentage = end_progress
  job.finished_at = datetime.now()
  job.error_message = None
  job.metadata = {
    **(job.metadata or {}),
    "stage": "FLASHCARD_SUCCESS",
    "stage_label": "Flashcard selesai",
    "flashcard_deck_id": deck.id,
  }
  await material.save()
  await job.save()

  # Pemicu notifikasi sukses
  await create_notification(
    user_id=job.user_id,
    notification_type="FLASHCARD_READY",
    title="Flashcard hafalan siap dipelajari",
    message=f"Dek Flashcard untuk '{material.title}' telah selesai dibuat oleh AI. Mulai asah memorimu!",
    data={"material_id": material.id, "deck_id": deck.id},
  )

  return deck


async def generate_flashcard_deck_from_summary(
  material_id: int,
  auth_user: JwtAuthorizationCredentials,
  background_tasks: BackgroundTasks,
) -> dict:
  """
  Memicu background job instan untuk membuat dek flashcard langsung dari ringkasan.
  """
  user = await get_authenticated_user(auth_user)
  material = await StudyMaterials.get_or_none(id=material_id, user_id=user.id)
  if not material:
    raise HTTPException(status_code=404, detail="Study material not found")

  # Cek apakah ada summary aktif
  summary = await MaterialSummaries.filter(
    material=material, summary_type="DETAILED"
  ).first()
  if not summary or not (summary.content or "").strip():
    raise HTTPException(
      status_code=400,
      detail="Modul belum memiliki ringkasan cerdas. Silakan generate ringkasan terlebih dahulu.",
    )

  active_job = await AIProcessingJobs.filter(
    material=material,
    status__in=["PENDING", "RUNNING"],
  ).first()
  if active_job:
    raise HTTPException(
      status_code=409, detail="Materi sedang dalam pemrosesan AI lain."
    )

  # Buat job antrean
  with audit_action("generate_flashcard_from_summary", {"module": "flashcards"}):
    job = await AIProcessingJobs.create(
      material=material,
      user=user,
      job_type="FLASHCARD_GENERATION",
      status="PENDING",
      current_step="Pembuatan dek flashcard instan masuk antrean",
      progress_percentage=10,
      metadata={
        "source": "SUMMARY",
        "original_filename": material.original_filename,
      },
    )

  # Jalankan di background
  background_tasks.add_task(
    _process_summary_flashcard_job, material.id, job.id, summary.id
  )

  return {
    "status": "success",
    "message": "Flashcard generation from summary started",
    "data": {
      "material_id": material.id,
      "job_id": job.id,
    },
  }


async def _process_summary_flashcard_job(
  material_id: int, job_id: int, summary_id: int
) -> None:
  material = await StudyMaterials.get_or_none(id=material_id)
  job = await AIProcessingJobs.get_or_none(id=job_id)
  summary = await MaterialSummaries.get_or_none(id=summary_id)
  if not material or not job or not summary:
    return

  try:
    job.status = "RUNNING"
    job.current_step = "Menyusun Flashcard langsung dari teks Ringkasan Cerdas..."
    job.progress_percentage = 40
    await job.save()

    # AI call
    ai_data = await _call_deepseek_flashcard_generation(
      title=material.title,
      context_text=summary.content,
      source_type="SUMMARY",
    )

    job.current_step = "Menyimpan dek kartu hafalan..."
    job.progress_percentage = 80
    await job.save()

    # Simpan
    deck = await _save_flashcard_deck(
      material=material,
      user_id=job.user_id,
      title=ai_data.get("deck_title") or f"Dek Hafalan {material.title}",
      cards_data=ai_data.get("cards") or [],
      source_type="SUMMARY",
      page_start=None,
      page_end=None,
    )

    job.status = "SUCCESS"
    job.current_step = "Dek Flashcard selesai disusun"
    job.progress_percentage = 100
    job.finished_at = datetime.now()
    await job.save()

    # Gamifikasi & Notifikasi
    await add_xp(job.user_id, 15)  # Bonus 15 XP
    await create_notification(
      user_id=job.user_id,
      notification_type="FLASHCARD_READY",
      title="Flashcard instan siap!",
      message=f"Dek Flashcard dari ringkasan '{material.title}' selesai dibuat. Anda mendapat 15 XP.",
      data={"material_id": material.id, "deck_id": deck.id},
    )
  except Exception as exc:
    error_msg = str(exc)

    job.status = "FAILED"
    job.current_step = "Gagal memproses pembuatan flashcard"
    job.error_message = error_msg
    job.finished_at = datetime.now()
    await job.save()

    await create_notification(
      user_id=job.user_id,
      notification_type="FLASHCARD_FAILED",
      title="Gagal Generate Flashcard",
      message=f"Pembuatan dek flashcard untuk '{material.title}' gagal: {error_msg}",
      data={"material_id": material.id, "error": error_msg},
    )


# ==============================================================================
# PROMPT BUILDER & AI REQUEST EXTRACTORS
# ==============================================================================


async def _call_deepseek_flashcard_generation(
  *,
  title: str,
  context_text: str,
  source_type: str,
) -> dict:
  api_key = get_deepseek_api_key()
  if not api_key:
    raise Exception("DEEPSEEK_API_KEY is not configured")

  system_prompt = (
    "You are an expert educational assistant specializing in active recall.\n"
    "Your task is to extract the most important core concepts, definitions, formulas, and key facts "
    "from the provided context and format them as highly effective Flashcards for students.\n"
    "Create pairs of front_content (Question/Concept) and back_content (Answer/Definition).\n"
    "- The front_content must be a sharp, clear question or a key term (e.g. 'Apa itu RAG?', 'Sebutkan 3 komponen utama CPU!').\n"
    "- The back_content must be a concise, definitive explanation or answer (e.g. 'RAG adalah...', '1. Control Unit, 2. ALU, 3. Registers').\n"
    "- Respond in Indonesian.\n"
    "- Make sure questions are highly targeted and answers are concise enough to read quickly (under 30 words per card).\n"
    "- If mathematical notation is needed, write it with LaTeX delimiters so the app can render it. Use \\( ... \\) only for very short inline formulas, maximum 20 characters, such as \\(x^2\\). Use \\[ ... \\] for fractions (\\frac), roots (\\sqrt), products (\\times or \\cdot), integrals, matrices, cases, aligned equations, or formulas with more than one operator. Display math \\[...\\] must stand alone with a blank line before and after it; never place it in the middle of a sentence or bullet. Do not use $$...$$. Do not output plain slash fractions like 1/3; write them as LaTeX fractions. Do not use LaTeX for ordinary non-math text, labels, currency, or simple units like m/cm/km/kg/s. Do not show raw LaTeX source sections.\n"
    "- Return ONLY valid JSON format, without markdown fences or extra text outside of the JSON block.\n\n"
    "Expected JSON format:\n"
    "{\n"
    '  "deck_title": "Dek Flashcard ...",\n'
    '  "cards": [\n'
    "    {\n"
    '      "front_content": "Apa itu ...?",\n'
    '      "back_content": "..."\n'
    "    }\n"
    "  ]\n"
    "}"
  )

  user_prompt = (
    f"Judul materi: {title}\n"
    f"Sumber Pembuatan: {source_type}\n\n"
    f"Teks Konteks:\n{context_text}\n\n"
    "Berdasarkan teks di atas, buatlah 10-15 butir flashcard tanya-jawab pendek bertipe JSON sesuai spesifikasi sistem. "
    "Jika ada pecahan angka di front_content atau back_content, wajib ubah ke LaTeX \\frac{...}{...}, bukan format 1/3. Gunakan delimiter \\[...\\] jika pecahan atau rumusnya menjadi fokus utama kartu."
  )

  client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
  try:
    response = await asyncio.to_thread(
      client.chat.completions.create,
      model=get_deepseek_chat_model_flash(),
      messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
      ],
      stream=False,
      reasoning_effort="medium",
    )
  except APIStatusError as exc:
    raise_deepseek_http_exception(exc)

  content = response.choices[0].message.content.strip()
  cleaned_content = _remove_markdown_json_fence(content)

  try:
    fixed_content = escape_raw_latex_json(cleaned_content)
    return json.loads(fixed_content)
  except json.JSONDecodeError as exc:
    raise Exception(f"AI returned invalid flashcard JSON format: {exc}")


def _remove_markdown_json_fence(content: str) -> str:
  cleaned = content.strip()
  if not cleaned.startswith("```"):
    return cleaned

  lines = cleaned.splitlines()
  if lines and lines[0].strip().startswith("```"):
    lines = lines[1:]
  if lines and lines[-1].strip() == "```":
    lines = lines[:-1]

  return "\n".join(lines).strip()


async def _save_flashcard_deck(
  *,
  material: StudyMaterials,
  user_id: int,
  title: str,
  cards_data: list,
  source_type: str,
  page_start: int | None,
  page_end: int | None,
) -> FlashcardDecks:
  with audit_action("create_flashcard_deck", {"module": "flashcards"}):
    # Buat deck
    deck = await FlashcardDecks.create(
      material=material,
      user_id=user_id,
      title=str(title)[:255],
      total_cards=len(cards_data),
      source_type=source_type,
      page_start=page_start,
      page_end=page_end,
    )

    card_objects = []
    for card_data in cards_data:
      front = card_data.get("front_content") or card_data.get("front") or ""
      back = card_data.get("back_content") or card_data.get("back") or ""
      if not front.strip() or not back.strip():
        continue

      card_objects.append(
        Flashcards(
          deck=deck,
          front_content=front.strip(),
          back_content=back.strip(),
        )
      )

    if card_objects:
      await Flashcards.bulk_create(card_objects)
      deck.total_cards = len(card_objects)
      await deck.save()

  return deck

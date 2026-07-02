import asyncio
from datetime import datetime
import json
from decimal import Decimal

from fastapi import HTTPException
from fastapi_jwt import JwtAuthorizationCredentials
from openai import APIStatusError, OpenAI

from app.controllers.notifications_controller import create_notification
from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
  get_max_prompt_context_chars,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.core.serializer import escape_raw_latex_json, serialize_data
from app.dependencies.auth import token_subject
from app.models import (
  PracticeAnswers,
  PracticeAttempts,
  PracticeQuestions,
  PracticeSets,
  StudyMaterials,
  StudyPlans,
  User,
)

_MAX_STUDY_PLAN_CONTEXT_CHARS = get_max_prompt_context_chars()


async def get_latest_study_plan(auth_user: JwtAuthorizationCredentials) -> dict:
  subject = token_subject(auth_user)
  study_plan = (
    await StudyPlans.filter(user_id=subject.get("id")).order_by("-created_at").first()
  )
  if not study_plan:
    return {
      "status": "success",
      "message": "Study plan not generated yet",
      "data": None,
    }

  return {
    "status": "success",
    "message": "Latest study plan fetched",
    "data": _serialize_study_plan(study_plan),
  }


async def get_study_plan_detail(
  study_plan_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  study_plan = await StudyPlans.get_or_none(id=study_plan_id, user_id=user_id)
  if not study_plan:
    raise HTTPException(status_code=404, detail="Rencana belajar tidak ditemukan")

  return {
    "status": "success",
    "message": "Detail rencana belajar berhasil dimuat",
    "data": _serialize_study_plan(study_plan),
  }


async def generate_study_plan(
  auth_user: JwtAuthorizationCredentials,
  target_date: str | None = None,
  material_ids: list[int] | None = None,
) -> dict:
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")
  material_ids = material_ids or []
  created_at = datetime.now()

  if target_date:
    try:
      selected_date = datetime.strptime(
        target_date,
        "%Y-%m-%d",
      )

      # supaya tetap masuk ke awal hari
      created_at = selected_date.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
      )

    except ValueError:
      raise HTTPException(
        status_code=400,
        detail="Format target_date harus YYYY-MM-DD",
      )
  try:
    context = await _build_user_learning_context(
      user.id,
      material_ids,
    )

    if not context.get("materials"):
      # Dynamic Onboarding Study Plan
      ai_data = {
        "title": "Mulai Perjalanan Belajarmu! 🚀",
        "focus_topics": ["Unggah Materi Pertama Anda"],
        "weaknesses": ["Belum ada aktivitas belajar terdeteksi"],
        "today_plan": [
          "Ketuk tab 'Upload' di bagian bawah layar.",
          "Unggah dokumen pelajaran pertama Anda (PDF, DOCX, TXT, atau PPTX).",
          "Gunakan opsi 'Ringkas Materi' untuk memahami dokumen secara instan.",
        ],
        "weekly_plan": [
          {
            "day": "Hari 1",
            "tasks": [
              "Unggah materi belajar pertama Anda di menu Upload.",
              "Baca ringkasan AI untuk memahami dokumen secara cepat.",
            ],
          },
          {
            "day": "Hari 2",
            "tasks": [
              "Jalankan fitur Latihan Soal AI untuk menguji pemahaman awal Anda."
            ],
          },
        ],
        "recommended_materials": [],
      }

      study_plan = await StudyPlans.create(
        created_at=created_at,
        user=user,
        title=ai_data["title"],
        focus_topics=ai_data["focus_topics"],
        weaknesses=ai_data["weaknesses"],
        today_plan=ai_data["today_plan"],
        weekly_plan=ai_data["weekly_plan"],
        recommended_materials=ai_data["recommended_materials"],
        raw_plan=ai_data,
        provider="LOCAL",
        model="ONBOARDING",
        prompt_tokens=0,
        completion_tokens=0,
        total_tokens=0,
      )

      await create_notification(
        user_id=user.id,
        notification_type="STUDY_PLAN_READY",
        title="Rencana belajar onboarding siap",
        message="Selamat datang! Kami telah menyiapkan panduan belajar perdana untuk Anda.",
        data={"study_plan_id": study_plan.id},
      )

      return {
        "status": "success",
        "message": "Onboarding study plan generated",
        "data": _serialize_study_plan(study_plan),
      }

    response = await asyncio.to_thread(_request_deepseek_study_plan, context)
    content = response.choices[0].message.content
    if not content:
      raise HTTPException(status_code=502, detail="AI returned empty study plan")

    ai_data = _parse_ai_json(content)

    user_materials = await StudyMaterials.filter(user_id=user.id)
    valid_materials_map = {material.id: material.title for material in user_materials}

    validated_materials = []
    raw_recommendations = _get_list(ai_data, "recommended_materials")
    for item in raw_recommendations:
      if isinstance(item, dict):
        raw_material_id = item.get("material_id")
        try:
          material_id = int(raw_material_id) if raw_material_id is not None else None
        except (ValueError, TypeError):
          material_id = None

        if material_id and material_id in valid_materials_map:
          validated_materials.append(
            {
              "material_id": material_id,
              "title": valid_materials_map[material_id],
              "reason": str(item.get("reason") or "Rekomendasi materi."),
            }
          )

    usage = getattr(response, "usage", None)
    study_plan = await StudyPlans.create(
      created_at=created_at,
      user=user,
      title=str(ai_data.get("title") or "Rencana Belajar AI")[:150],
      focus_topics=_get_list(ai_data, "focus_topics"),
      weaknesses=_get_list(ai_data, "weaknesses"),
      today_plan=_get_list(ai_data, "today_plan"),
      weekly_plan=_get_list(ai_data, "weekly_plan"),
      recommended_materials=validated_materials,
      raw_plan=ai_data,
      provider="DEEPSEEK",
      model=get_deepseek_chat_model_flash(),
      prompt_tokens=getattr(usage, "prompt_tokens", None),
      completion_tokens=getattr(usage, "completion_tokens", None),
      total_tokens=getattr(usage, "total_tokens", None),
    )

    await create_notification(
      user_id=user.id,
      notification_type="STUDY_PLAN_READY",
      title="Rencana belajar AI tersedia",
      message="AI sudah membuat rekomendasi belajar terbaru berdasarkan progres Anda.",
      data={"study_plan_id": study_plan.id},
    )

    return {
      "status": "success",
      "message": "Study plan generated",
      "data": _serialize_study_plan(study_plan),
    }
  except Exception as exc:
    error_message = exc.detail if isinstance(exc, HTTPException) else str(exc)
    await create_notification(
      user_id=user.id,
      notification_type="STUDY_PLAN_FAILED",
      title="Gagal Membuat Rencana Belajar AI",
      message=f"Rencana belajar belajar AI gagal dibuat: {error_message}",
      data={"error": error_message},
    )
    raise exc


async def _build_user_learning_context(
  user_id: int,
  material_ids,
) -> dict:
  materials = (
    await StudyMaterials.filter(
      user_id=user_id,
      id__in=material_ids,
    )
    .order_by("-uploaded_at")
    .limit(8)
  )
  attempts = (
    await PracticeAttempts.filter(user_id=user_id, status="COMPLETED")
    .order_by("-completed_at", "-created_at")
    .limit(8)
  )
  wrong_answers = (
    await PracticeAnswers.filter(attempt__user_id=user_id, is_correct=False)
    .order_by("-created_at")
    .limit(12)
  )

  material_items = [
    {
      "id": material.id,
      "title": material.title,
      "filename": material.original_filename,
      "status": material.processing_status,
      "total_pages": material.total_pages,
      "total_chunks": material.total_chunks,
    }
    for material in materials
  ]

  attempt_items = []
  for attempt in attempts:
    practice_set = await PracticeSets.get_or_none(id=attempt.practice_set_id)
    attempt_items.append(
      {
        "practice_set_title": practice_set.title if practice_set else "-",
        "score": float(attempt.score)
        if isinstance(attempt.score, Decimal)
        else attempt.score,
        "correct_count": attempt.correct_count,
        "wrong_count": attempt.wrong_count,
        "total_questions": attempt.total_questions,
      }
    )

  weak_question_items = []
  for answer in wrong_answers:
    question = await PracticeQuestions.get_or_none(id=answer.question_id)
    if not question:
      continue
    weak_question_items.append(
      {
        "question": question.question_text[:400],
        "difficulty": question.difficulty,
        "type": question.question_type,
        "feedback": (answer.ai_feedback or answer.ai_explanation or "")[:400],
      }
    )

  return {
    "materials": material_items,
    "completed_attempts": attempt_items,
    "wrong_answers": weak_question_items,
  }


def _request_deepseek_study_plan(context: dict):
  api_key = get_deepseek_api_key()
  if not api_key:
    raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")

  context_text = json.dumps(context, ensure_ascii=False)
  if len(context_text) > _MAX_STUDY_PLAN_CONTEXT_CHARS:
    context_text = context_text[:_MAX_STUDY_PLAN_CONTEXT_CHARS]

  messages = [
    {
      "role": "system",
      "content": (
        "You are an AI study coach for an Indonesian study app. "
        "Create practical, concise, personalized study recommendations. "
        "Return valid JSON only, without markdown fences. "
        "CRITICAL: Do NOT include any technical attributes, database IDs, or "
        "system terms (like 'material_id', 'id', 'chunk', 'total_chunks', 'status') "
        "in the readable text of study plans, tasks, focus topics, or weaknesses. "
        "Always refer to study materials by their user-friendly titles only, "
        "never by their IDs or technical attributes. "
        "If a mathematical formula is needed, write only the formula in LaTeX. "
        "Use \\( ... \\) only for very short inline formulas, maximum 20 characters, "
        "like \\(x^2\\) or \\(E=mc^2\\). For fractions (\\frac), roots (\\sqrt), "
        "symbolic multiplication (\\times or \\cdot), integrals, matrices, cases, "
        "aligned equations, or long formulas, always use \\[ ... \\] on separate "
        "lines with a blank line before and after. Do not use $$...$$. "
        "Do not use LaTeX for ordinary non-math text, labels, "
        "currency, or simple units like m/cm/km/kg/s. Do not show raw LaTeX "
        "source sections."
      ),
    },
    {
      "role": "user",
      "content": (
        "Buat rencana belajar personal dalam bahasa Indonesia berdasarkan data berikut.\n"
        f"{context_text}\n\n"
        "Aturan Penulisan Penting:\n"
        "- JANGAN pernah menuliskan istilah teknis, nama atribut database, atau ID "
        "(seperti 'material_id', 'id', 'chunk', 'status', dll.) di dalam deskripsi rencana belajar, "
        "hari belajar, fokus topik, maupun kelemahan belajar.\n"
        "- Cukup sebutkan judul materi/buku belajarnya saja (misal: 'Full PDF Buku Matematika' "
        "atau 'Artikel Media Manipulatif'). Jangan sertakan ID atau ekstensi file yang kaku.\n"
        "- CRITICAL: Dalam recommended_materials, nilai material_id HARUS berupa angka ID yang benar-benar ada dalam daftar materials yang diberikan di atas. Jangan mengarang ID baru.\n\n"
        "- Jika ada rumus matematika, tulis rumusnya dengan LaTeX. Gunakan \\( ... \\) hanya untuk rumus inline sangat pendek, maksimal 20 karakter, seperti \\(x^2\\) atau \\(E=mc^2\\). Untuk pecahan (\\frac), akar (\\sqrt), perkalian simbolik (\\times atau \\cdot), integral, matriks, cases, aligned, atau rumus panjang, selalu gunakan \\[ ... \\] pada baris terpisah dengan baris kosong sebelum dan sesudahnya. Jangan gunakan $$...$$. Jangan gunakan LaTeX untuk teks biasa, label, mata uang, atau satuan sederhana seperti m/cm/km/kg/s.\n\n"
        "Return JSON dengan format:\n"
        "{\n"
        '  "title": "Rencana Belajar Minggu Ini",\n'
        '  "focus_topics": ["topik utama"],\n'
        '  "weaknesses": ["kelemahan belajar"],\n'
        '  "today_plan": ["tugas belajar hari ini"],\n'
        '  "weekly_plan": [{"day": "Hari 1", "tasks": ["tugas"]}],\n'
        '  "recommended_materials": [{"material_id": 1, "title": "judul", "reason": "alasan"}]\n'
        "}"
      ),
    },
  ]

  client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
  try:
    return client.chat.completions.create(
      model=get_deepseek_chat_model_flash(),
      messages=messages,
      stream=False,
      reasoning_effort="medium",
      extra_body={"thinking": {"type": "enabled"}},
    )
  except APIStatusError as exc:
    raise_deepseek_http_exception(exc)


def _parse_ai_json(content: str) -> dict:
  cleaned_content = _remove_markdown_json_fence(content)
  fixed_content = escape_raw_latex_json(cleaned_content)
  try:
    data = json.loads(fixed_content)
  except json.JSONDecodeError as exc:
    raise HTTPException(
      status_code=502, detail="AI returned invalid study plan JSON"
    ) from exc

  if not isinstance(data, dict):
    raise HTTPException(status_code=502, detail="AI returned invalid study plan data")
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


def _get_list(data: dict, key: str) -> list:
  value = data.get(key)
  if isinstance(value, list):
    return value
  return []


def _safe_parse_today_plan(today_plan_raw) -> list:
  if not today_plan_raw:
    return []
  parsed = []
  for item in today_plan_raw:
    if isinstance(item, str):
      parsed.append({"task": item, "is_completed": False})
    elif isinstance(item, dict):
      parsed.append(
        {"task": item.get("task", ""), "is_completed": item.get("is_completed", False)}
      )
  return parsed


def _serialize_study_plan(study_plan: StudyPlans) -> dict:
  return serialize_data(
    {
      "id": study_plan.id,
      "title": study_plan.title,
      "focus_topics": study_plan.focus_topics or [],
      "weaknesses": study_plan.weaknesses or [],
      "today_plan": _safe_parse_today_plan(study_plan.today_plan),
      "weekly_plan": study_plan.weekly_plan or [],
      "recommended_materials": study_plan.recommended_materials or [],
      "provider": study_plan.provider,
      "model": study_plan.model,
      "total_tokens": study_plan.total_tokens,
      "created_at": study_plan.created_at,
    }
  )


async def update_study_plan_tasks(
  study_plan_id: int,
  task_index: int,
  is_completed: bool,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  study_plan = await StudyPlans.get_or_none(id=study_plan_id, user_id=user_id)
  if not study_plan:
    raise HTTPException(status_code=404, detail="Rencana belajar tidak ditemukan")

  tasks = _safe_parse_today_plan(study_plan.today_plan)
  if task_index < 0 or task_index >= len(tasks):
    raise HTTPException(status_code=400, detail="Indeks tugas tidak valid")

  tasks[task_index]["is_completed"] = is_completed
  study_plan.today_plan = tasks

  # Gamification trigger on 100% completion
  all_completed = all(t.get("is_completed", False) for t in tasks)
  xp_awarded = False

  if all_completed:
    raw_plan_data = study_plan.raw_plan or {}
    if not isinstance(raw_plan_data, dict):
      raw_plan_data = {}

    if not raw_plan_data.get("is_xp_awarded"):
      from app.controllers.gamification_controller import add_xp, update_daily_streak

      await add_xp(user_id=user_id, amount=50)
      await update_daily_streak(user_id=user_id)

      raw_plan_data["is_xp_awarded"] = True
      study_plan.raw_plan = raw_plan_data
      xp_awarded = True

  await study_plan.save()

  return {
    "status": "success",
    "message": "Status tugas berhasil diperbarui",
    "data": _serialize_study_plan(study_plan),
    "xp_awarded": xp_awarded,
  }


async def list_my_study_plans_history(
  auth_user: JwtAuthorizationCredentials,
  limit: int = 10,
  offset: int = 0,
  date: str = None,
) -> dict:
  import datetime

  subject = token_subject(auth_user)
  user_id = subject.get("id")

  query = StudyPlans.filter(user_id=user_id)

  if date:
    try:
      parsed_date = datetime.datetime.strptime(date, "%Y-%m-%d").date()
      start_dt = datetime.datetime.combine(parsed_date, datetime.time.min)
      end_dt = datetime.datetime.combine(parsed_date, datetime.time.max)
      query = query.filter(created_at__range=(start_dt, end_dt))
    except ValueError:
      raise HTTPException(
        status_code=400, detail="Format tanggal tidak valid. Gunakan YYYY-MM-DD"
      )

  study_plans = await query.order_by("-created_at").limit(limit).offset(offset)

  total_count = await query.count()
  serialized_plans = [_serialize_study_plan(plan) for plan in study_plans]

  return {
    "status": "success",
    "message": "Riwayat rencana belajar berhasil dimuat",
    "data": {
      "items": serialized_plans,
      "total": total_count,
      "limit": limit,
      "offset": offset,
      "has_more": offset + len(study_plans) < total_count,
    },
  }


async def list_my_study_plans_dates(
  auth_user: JwtAuthorizationCredentials,
) -> dict:

  subject = token_subject(auth_user)
  user_id = subject.get("id")

  plans = await StudyPlans.filter(user_id=user_id).only("created_at")
  active_dates = set()
  for p in plans:
    dt = p.created_at
    if dt:
      active_dates.add(dt.strftime("%Y-%m-%d"))

  return {
    "status": "success",
    "message": "Tanggal riwayat rencana belajar berhasil dimuat",
    "data": sorted(list(active_dates)),
  }

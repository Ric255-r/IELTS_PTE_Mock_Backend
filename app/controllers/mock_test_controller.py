import json
import os
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, HTTPException, Request, UploadFile
from fastapi_jwt import JwtAuthorizationCredentials
from tortoise.expressions import Q

from app.controllers.ai_evaluation_controller import (
  calculate_overall_score,
  evaluate_speaking_async,
  evaluate_writing_async,
)
from app.core.config import BASE_DIR
from app.core.serializer import serialize_data
from app.dependencies.auth import token_subject
from app.models import (
  MockTestAttempts,
  MockTests,
  SectionAttempts,
  TestQuestions,
  TestSections,
  UserAnswers,
)

_SPEAKING_AUDIO_STORAGE = BASE_DIR / "storage" / "speaking_records"
REQUIRED_SECTION_TYPES = ["LISTENING", "READING", "WRITING", "SPEAKING"]


def _normalize_answer_value(value: object) -> str:
  return " ".join(str(value or "").strip().lower().split())


def _parse_answer_list(value: object) -> list[str]:
  if value is None:
    return []
  if isinstance(value, list):
    return [_normalize_answer_value(item) for item in value if _normalize_answer_value(item)]
  raw_value = str(value).strip()
  if not raw_value:
    return []
  try:
    decoded = json.loads(raw_value)
  except json.JSONDecodeError:
    decoded = None
  if isinstance(decoded, list):
    return [_normalize_answer_value(item) for item in decoded if _normalize_answer_value(item)]
  if "|" in raw_value:
    return [_normalize_answer_value(item) for item in raw_value.split("|") if _normalize_answer_value(item)]
  return [_normalize_answer_value(raw_value)]


def _question_response_mode(question: TestQuestions) -> str:
  options = question.options or {}
  mode = options.get("response_mode")
  if mode:
    return str(mode)
  metadata = options.get("metadata")
  if isinstance(metadata, dict) and metadata.get("response_mode"):
    return str(metadata["response_mode"])
  if question.speaking_prompt_id:
    return "audio"
  if question.writing_task_id or question.question_type in ["ESSAY", "SUMMARIZE_WRITTEN_TEXT", "WRITE_ESSAY", "SUMMARIZE_SPOKEN_TEXT"]:
    return "essay"
  if options.get("choices"):
    return "single_choice"
  return "text"


def _is_audio_response_question(question: TestQuestions) -> bool:
  return _question_response_mode(question) == "audio"


def _is_ai_writing_question(question: TestQuestions) -> bool:
  return _question_response_mode(question) == "essay"


def _objective_answer_keys(question: TestQuestions) -> set[str]:
  answer_keys: set[str] = set()
  options = question.options or {}

  for key in ("correct_answer", "answer", "answer_key"):
    if options.get(key) is not None and not isinstance(options.get(key), list):
      answer_keys.add(_normalize_answer_value(options.get(key)))

  for key in ("correct_answers", "accepted_answers", "answer_keys", "correct_order"):
    values = options.get(key)
    if isinstance(values, list):
      for value in values:
        answer_keys.add(_normalize_answer_value(value))

  correct_answer = options.get("correct_answer")
  if isinstance(correct_answer, list):
    for value in correct_answer:
      answer_keys.add(_normalize_answer_value(value))

  if question.sample_answer:
    answer_keys.add(_normalize_answer_value(question.sample_answer))

  return {answer for answer in answer_keys if answer}


def _is_objective_answer_correct(question: TestQuestions, user_answer_text: str | None) -> bool | None:
  options = question.options or {}
  mode = _question_response_mode(question)

  if mode in {"multiple_choice", "reorder"}:
    expected_source = options.get("correct_order") if mode == "reorder" else options.get("correct_answer")
    if expected_source is None:
      expected_source = options.get("correct_answers")
    expected = _parse_answer_list(expected_source)
    submitted = _parse_answer_list(user_answer_text)
    if not expected:
      return None
    return submitted == expected if mode == "reorder" else sorted(submitted) == sorted(expected)

  answer_keys = _objective_answer_keys(question)
  if not answer_keys:
    return None
  return _normalize_answer_value(user_answer_text) in answer_keys

async def get_available_mock_tests(auth_user: JwtAuthorizationCredentials) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  tests = await MockTests.filter(
    Q(owner_user_id=None) | Q(owner_user_id=user_id),
    is_active=True,
    generation_status="READY",
  ).order_by("-id")
  return {"status": "success", "data": serialize_data(tests)}


async def get_user_mock_test_history(auth_user: JwtAuthorizationCredentials) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  attempts = (
    await MockTestAttempts.filter(user_id=user_id)
    .prefetch_related("mock_test")
    .order_by("-started_at")
  )
  return {"status": "success", "data": serialize_data(attempts)}


async def start_mock_test(
  mock_test_id: int, auth_user: JwtAuthorizationCredentials, request: Request
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  mock_test = await _get_ready_mock_test_for_user(mock_test_id, user_id)
  existing_attempt = await MockTestAttempts.filter(
    user_id=user_id, mock_test_id=mock_test.id, status="IN_PROGRESS"
  ).first()
  if existing_attempt:
    await _ensure_section_attempts(existing_attempt.id, mock_test.id)
    data = await _serialize_attempt_workspace(existing_attempt.id, request)
    return {"status": "success", "message": "Sesi simulasi dilanjutkan", "data": data}

  attempt = await MockTestAttempts.create(
    user_id=user_id, mock_test_id=mock_test.id, status="IN_PROGRESS"
  )
  await _ensure_section_attempts(attempt.id, mock_test.id)
  await _initialize_attempt_timer(attempt.id, mock_test.id)
  data = await _serialize_attempt_workspace(attempt.id, request)
  return {"status": "success", "message": "Sesi simulasi dimulai", "data": data}


async def get_mock_test_attempt(
  attempt_id: int, auth_user: JwtAuthorizationCredentials, request: Request
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  attempt = await MockTestAttempts.get_or_none(id=attempt_id, user_id=user_id)
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")
  if attempt.status != "IN_PROGRESS":
    raise HTTPException(status_code=409, detail="Sesi ujian tidak aktif untuk dilanjutkan")
  await _ensure_section_attempts(attempt.id, attempt.mock_test_id)
  data = await _serialize_attempt_workspace(attempt.id, request)
  return {"status": "success", "message": "Sesi simulasi dimuat", "data": data}


async def sync_mock_test_timer(
  attempt_id: int,
  section_type: str,
  question_id: int | None,
  remaining_seconds: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  attempt = await MockTestAttempts.get_or_none(id=attempt_id, user_id=user_id)
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")
  if attempt.status != "IN_PROGRESS":
    raise HTTPException(status_code=400, detail="Ujian sudah selesai atau tidak aktif")

  attempt.current_section_type = section_type
  attempt.current_question_id = question_id
  attempt.remaining_seconds = max(0, remaining_seconds)
  attempt.timer_started_at = datetime.now()
  attempt.last_activity_at = datetime.now()
  await attempt.save()
  return {"status": "success", "data": serialize_data(attempt)}

async def submit_question_answer(
  attempt_id: int,
  question_id: int,
  user_answer_text: str | None,
  audio_file: UploadFile | None,
  auth_user: JwtAuthorizationCredentials,
  background_tasks: BackgroundTasks,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  attempt = await MockTestAttempts.get_or_none(id=attempt_id, user_id=user_id)
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")
  if attempt.status != "IN_PROGRESS":
    raise HTTPException(status_code=400, detail="Ujian sudah selesai atau tidak aktif")

  question = await TestQuestions.filter(id=question_id).prefetch_related("section").first()
  if not question:
    raise HTTPException(status_code=404, detail="Pertanyaan tidak ditemukan")
  if question.section.mock_test_id != attempt.mock_test_id:
    raise HTTPException(status_code=400, detail="Pertanyaan tidak termasuk dalam sesi ujian ini")

  section_attempt = await SectionAttempts.filter(
    test_attempt_id=attempt.id, section_type=question.section.section_type
  ).first()
  if not section_attempt:
    raise HTTPException(status_code=404, detail="Bagian ujian tidak ditemukan")

  if section_attempt.status == "NOT_STARTED":
    section_attempt.status = "IN_PROGRESS"
    await section_attempt.save()

  attempt.current_section_type = question.section.section_type
  attempt.current_question_id = question.id
  attempt.last_activity_at = datetime.now()
  if attempt.remaining_seconds is None:
    attempt.remaining_seconds = question.section.duration_minutes * 60
    attempt.timer_started_at = datetime.now()
  await attempt.save()

  answer = await UserAnswers.get_or_none(
    section_attempt_id=section_attempt.id, question_id=question.id
  )
  if not answer:
    answer = UserAnswers(section_attempt_id=section_attempt.id, question_id=question.id)

  if _is_audio_response_question(question):
    if not audio_file:
      raise HTTPException(status_code=400, detail="File audio wajib dikirim untuk pertanyaan speaking/audio")

    os.makedirs(_SPEAKING_AUDIO_STORAGE, exist_ok=True)
    file_extension = Path(audio_file.filename).suffix or ".wav"
    unique_filename = f"{uuid4()}{file_extension}"
    file_path = _SPEAKING_AUDIO_STORAGE / unique_filename
    with open(file_path, "wb") as f:
      f.write(await audio_file.read())

    answer.user_audio_url = f"/storage/speaking_records/{unique_filename}"
    answer.score = None
    answer.ai_feedback = "Menganalisis audio dan suara..."
    await answer.save()
    background_tasks.add_task(evaluate_speaking_async, answer.id, str(file_path))
  elif _is_ai_writing_question(question):
    answer.user_answer_text = user_answer_text
    answer.score = None
    answer.ai_feedback = "Sedang dikoreksi oleh AI..."
    await answer.save()
    background_tasks.add_task(evaluate_writing_async, answer.id)
  else:
    answer.user_answer_text = user_answer_text
    answer.is_correct = _is_objective_answer_correct(question, user_answer_text)
    await answer.save()

  return {"status": "success", "message": "Jawaban berhasil disimpan", "data": serialize_data(answer)}


async def finish_mock_test(attempt_id: int, auth_user: JwtAuthorizationCredentials) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  attempt = (
    await MockTestAttempts.filter(id=attempt_id, user_id=user_id)
    .prefetch_related("mock_test", "section_attempts")
    .first()
  )
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")

  if attempt.status != "IN_PROGRESS":
    return {"status": "success", "message": "Ujian sudah diselesaikan sebelumnya", "data": serialize_data(attempt)}

  await _ensure_section_attempts(attempt.id, attempt.mock_test_id)
  await _create_missing_answers(attempt.id, attempt.mock_test_id)
  for section_attempt in await SectionAttempts.filter(test_attempt_id=attempt.id):
    if section_attempt.status in ["NOT_STARTED", "IN_PROGRESS"]:
      section_attempt.status = "COMPLETED"
      await section_attempt.save()

  await calculate_overall_score(attempt.id)
  attempt = await MockTestAttempts.get(id=attempt.id)
  return {
    "status": "success",
    "message": "Ujian berhasil disubmit. Nilai sedang diproses oleh AI jika ada sesi Writing/Speaking.",
    "data": serialize_data(attempt),
  }


async def get_mock_test_results(
  attempt_id: int, auth_user: JwtAuthorizationCredentials, request: Request
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  await calculate_overall_score(attempt_id)
  attempt = (
    await MockTestAttempts.filter(id=attempt_id, user_id=user_id)
    .prefetch_related(
      "mock_test",
      "section_attempts__answers__question__reading_passage",
      "section_attempts__answers__question__audio_source",
      "section_attempts__answers__question__writing_task",
      "section_attempts__answers__question__speaking_prompt",
    )
    .first()
  )
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")

  results = []
  for section_attempt in attempt.section_attempts:
    answers_data = []
    for ans in section_attempt.answers:
      answers_data.append(
        {
          "id": ans.id,
          "question": _serialize_question_for_client(ans.question, request),
          "user_answer_text": ans.user_answer_text,
          "user_audio_url": _absolute_media_url(request, ans.user_audio_url),
          "is_correct": ans.is_correct,
          "score": ans.score,
          "ai_feedback": ans.ai_feedback,
        }
      )
    results.append(
      {
        "section_type": section_attempt.section_type,
        "score": section_attempt.score,
        "feedback": section_attempt.feedback,
        "status": section_attempt.status,
        "answers": answers_data,
      }
    )

  return {"status": "success", "data": {"attempt": serialize_data(attempt), "sections": results}}


async def _get_ready_mock_test_for_user(mock_test_id: int, user_id: int) -> MockTests:
  mock_test = await MockTests.filter(
    Q(owner_user_id=None) | Q(owner_user_id=user_id), id=mock_test_id
  ).first()
  if not mock_test:
    raise HTTPException(status_code=404, detail="Simulasi ujian tidak ditemukan")
  if not mock_test.is_active or mock_test.generation_status != "READY":
    raise HTTPException(status_code=409, detail="Simulasi ujian belum siap digunakan")
  return mock_test


async def _initialize_attempt_timer(attempt_id: int, mock_test_id: int) -> None:
  attempt = await MockTestAttempts.get(id=attempt_id)
  if attempt.current_section_type and attempt.remaining_seconds is not None:
    return
  first_section = await TestSections.filter(mock_test_id=mock_test_id).order_by("order_number").first()
  if not first_section:
    return
  first_question = await TestQuestions.filter(section_id=first_section.id).order_by("order_number").first()
  attempt.current_section_type = first_section.section_type
  attempt.current_question_id = first_question.id if first_question else None
  attempt.remaining_seconds = first_section.duration_minutes * 60
  attempt.timer_started_at = datetime.now()
  attempt.last_activity_at = datetime.now()
  await attempt.save()


def _resolved_remaining_seconds(attempt: MockTestAttempts) -> int | None:
  if attempt.remaining_seconds is None:
    return None
  if not attempt.timer_started_at:
    return max(0, attempt.remaining_seconds)
  elapsed = int((datetime.now() - attempt.timer_started_at.replace(tzinfo=None)).total_seconds())
  return max(0, attempt.remaining_seconds - max(0, elapsed))

async def _ensure_section_attempts(attempt_id: int, mock_test_id: int) -> None:
  sections = await TestSections.filter(mock_test_id=mock_test_id).order_by("order_number")
  for section in sections:
    exists = await SectionAttempts.filter(
      test_attempt_id=attempt_id, section_type=section.section_type
    ).exists()
    if not exists:
      await SectionAttempts.create(
        test_attempt_id=attempt_id, section_type=section.section_type, status="NOT_STARTED"
      )


async def _create_missing_answers(attempt_id: int, mock_test_id: int) -> None:
  section_attempts = await SectionAttempts.filter(test_attempt_id=attempt_id)
  section_attempt_by_type = {item.section_type: item for item in section_attempts}
  sections = await TestSections.filter(mock_test_id=mock_test_id).order_by("order_number")

  for section in sections:
    section_attempt = section_attempt_by_type.get(section.section_type)
    if not section_attempt:
      continue
    questions = await TestQuestions.filter(section_id=section.id)
    for question in questions:
      exists = await UserAnswers.filter(
        section_attempt_id=section_attempt.id, question_id=question.id
      ).exists()
      if exists:
        continue
      answer = UserAnswers(section_attempt_id=section_attempt.id, question_id=question.id)
      if _is_audio_response_question(question):
        answer.user_answer_text = "[Audio tidak dikirim]"
        answer.score = Decimal("0.00")
        answer.ai_feedback = "Audio tidak dikirim. Sistem memberi skor 0 untuk prompt ini."
      elif _is_ai_writing_question(question):
        answer.user_answer_text = ""
        answer.score = Decimal("0.00")
        answer.ai_feedback = "Jawaban kosong. Sistem memberi skor 0 karena tidak ada respons yang dikirim."
      else:
        answer.user_answer_text = ""
        answer.is_correct = False
      await answer.save()


async def _serialize_attempt_workspace(attempt_id: int, request: Request) -> dict:
  attempt = await MockTestAttempts.get(id=attempt_id).prefetch_related("mock_test")
  sections = await TestSections.filter(mock_test_id=attempt.mock_test_id).order_by("order_number")
  section_attempts = await SectionAttempts.filter(test_attempt_id=attempt.id)
  section_attempt_by_type = {item.section_type: item for item in section_attempts}

  sections_data = []
  existing_answers: dict[int, dict] = {}
  for section in sections:
    section_attempt = section_attempt_by_type.get(section.section_type)
    answers = []
    if section_attempt:
      answers = await UserAnswers.filter(section_attempt_id=section_attempt.id)
      for answer in answers:
        existing_answers[answer.question_id] = _serialize_answer_for_workspace(answer, request)

    questions = await TestQuestions.filter(section_id=section.id).prefetch_related(
      "reading_passage", "audio_source", "writing_task", "speaking_prompt"
    ).order_by("order_number")
    questions_data = []
    for question in questions:
      question_data = _serialize_question_for_client(question, request)
      if question.id in existing_answers:
        question_data["user_answer"] = existing_answers[question.id]
      questions_data.append(question_data)

    sections_data.append(
      {
        "id": section.id,
        "section_attempt_id": section_attempt.id if section_attempt else None,
        "section_type": section.section_type,
        "instructions": section.instructions,
        "duration_minutes": section.duration_minutes,
        "status": section_attempt.status if section_attempt else "NOT_STARTED",
        "questions": questions_data,
      }
    )

  return {
    "attempt_id": attempt.id,
    "attempt": serialize_data(attempt),
    "mock_test": serialize_data(attempt.mock_test),
    "sections": sections_data,
    "existing_answers": existing_answers,
    "timer_state": {
      "current_section_type": attempt.current_section_type,
      "current_question_id": attempt.current_question_id,
      "remaining_seconds": _resolved_remaining_seconds(attempt),
      "last_activity_at": attempt.last_activity_at,
    },
  }


def _serialize_answer_for_workspace(answer: UserAnswers, request: Request) -> dict:
  return {
    "id": answer.id,
    "question_id": answer.question_id,
    "user_answer_text": answer.user_answer_text,
    "user_audio_url": _absolute_media_url(request, answer.user_audio_url),
    "is_correct": answer.is_correct,
    "score": answer.score,
    "ai_feedback": answer.ai_feedback,
  }


def _serialize_question_for_client(question: TestQuestions, request: Request) -> dict:
  question_data = serialize_data(question)
  _normalize_media_fields(question_data, request)
  if getattr(question, "reading_passage", None):
    question_data["reading_passage"] = serialize_data(question.reading_passage)
    question_data["passage_text"] = question.reading_passage.passage_text
  if getattr(question, "audio_source", None):
    question_data["audio_source"] = serialize_data(question.audio_source)
    _normalize_media_fields(question_data["audio_source"], request)
  if getattr(question, "writing_task", None):
    question_data["writing_task"] = serialize_data(question.writing_task)
    _normalize_media_fields(question_data["writing_task"], request)
  if getattr(question, "speaking_prompt", None):
    question_data["speaking_prompt"] = serialize_data(question.speaking_prompt)
  return question_data


def _normalize_media_fields(data: dict, request: Request) -> None:
  for key in (
    "media_url",
    "audio_url",
    "image_url",
    "imageUrl",
    "chart_image_url",
    "visual_image_url",
    "user_audio_url",
  ):
    if key in data:
      data[key] = _absolute_media_url(request, data.get(key))

  options = data.get("options")
  if isinstance(options, dict):
    _normalize_media_fields(options, request)

  writing_task = data.get("writing_task")
  if isinstance(writing_task, dict):
    _normalize_media_fields(writing_task, request)


def _absolute_media_url(request: Request, value: str | None) -> str | None:
  if not value:
    return value
  raw_value = str(value).strip()
  if raw_value.startswith("http://") or raw_value.startswith("https://"):
    return raw_value
  path = raw_value if raw_value.startswith("/") else f"/{raw_value}"
  return str(request.base_url).rstrip("/") + path







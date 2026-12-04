import copy
from datetime import datetime
from decimal import Decimal
import os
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
from app.schemas.responses.mock_tests import (
  MockTestAttemptWorkspacePayload,
  MockTestResultSectionPayload,
)
from app.services.mock_tests.scoring import (
  evaluate_objective_answer,
  question_response_mode,
)
from app.services.mock_tests.settings_service import (
  get_mock_test_settings_payload,
  is_strict_navigation_enabled,
  update_mock_test_settings_payload,
)

_SPEAKING_AUDIO_STORAGE = BASE_DIR / "storage" / "speaking_records"
REQUIRED_SECTION_TYPES = ["LISTENING", "READING", "WRITING", "SPEAKING"]

_SECRET_OPTION_KEYS = {
  "correct_answer",
  "correct_answers",
  "accepted_answers",
  "answer",
  "answer_key",
  "answer_keys",
  "correct_order",
  "model_answer",
}


def _question_response_mode(question: TestQuestions) -> str:
  return question_response_mode(question)


def _is_audio_response_question(question: TestQuestions) -> bool:
  return _question_response_mode(question) == "audio"


def _is_ai_writing_question(question: TestQuestions) -> bool:
  return _question_response_mode(question) == "essay"


def _minimum_subjective_score(test_type: str) -> Decimal:
  return Decimal("10.00") if test_type.upper() == "PTE" else Decimal("0.00")


async def get_mock_test_settings(auth_user: JwtAuthorizationCredentials) -> dict:
  _ = token_subject(auth_user)
  data = await get_mock_test_settings_payload()
  return {"status": "success", "data": data}


async def update_mock_test_settings(
  strict_navigation: bool,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  _ = token_subject(auth_user)
  data = await update_mock_test_settings_payload(strict_navigation=strict_navigation)
  return {
    "status": "success",
    "message": "Pengaturan simulasi ujian berhasil diperbarui",
    "data": data,
  }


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
  mock_test_id: int,
  auth_user: JwtAuthorizationCredentials,
  request: Request,
  restart: bool = False,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  mock_test = await _get_ready_mock_test_for_user(mock_test_id, user_id)
  existing_attempt = await MockTestAttempts.filter(
    user_id=user_id, mock_test_id=mock_test.id, status="IN_PROGRESS"
  ).first()
  was_restarted = False
  if existing_attempt:
    if restart:
      await existing_attempt.delete()
      was_restarted = True
    else:
      await _ensure_section_attempts(existing_attempt.id, mock_test.id)
      await _activate_resumed_timer(existing_attempt.id, mock_test.id)
      data = await _serialize_attempt_workspace(existing_attempt.id, request)
      return {"status": "success", "message": "Sesi simulasi dilanjutkan", "data": data}

  attempt = await MockTestAttempts.create(
    user_id=user_id, mock_test_id=mock_test.id, status="IN_PROGRESS"
  )
  await _ensure_section_attempts(attempt.id, mock_test.id)
  await _initialize_attempt_timer(attempt.id, mock_test.id)
  data = await _serialize_attempt_workspace(attempt.id, request)
  message = "Sesi simulasi dimulai ulang dari awal" if was_restarted else "Sesi simulasi dimulai"
  return {"status": "success", "message": message, "data": data}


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
  await _activate_resumed_timer(attempt.id, attempt.mock_test_id)
  data = await _serialize_attempt_workspace(attempt.id, request)
  return {"status": "success", "message": "Sesi simulasi dimuat", "data": data}


async def _enforce_navigation_policy(
  *,
  attempt: MockTestAttempts,
  target_section: TestSections,
  target_section_attempt: SectionAttempts,
  target_question: TestQuestions | None,
) -> None:
  strict = await is_strict_navigation_enabled()
  if not strict:
    return

  if target_section_attempt.status == "COMPLETED":
    raise HTTPException(
      status_code=409,
      detail="Mode navigasi ketat aktif: sesi ini sudah selesai dan tidak dapat dibuka kembali.",
    )

  if attempt.current_section_type and attempt.current_section_type != target_section.section_type:
    current_section = await TestSections.filter(
      mock_test_id=attempt.mock_test_id, section_type=attempt.current_section_type
    ).first()
    if current_section and target_section.order_number < current_section.order_number:
      raise HTTPException(
        status_code=409,
        detail="Mode navigasi ketat aktif: tidak dapat kembali ke sesi sebelumnya.",
      )

  if (
    target_question is not None
    and attempt.current_section_type == target_section.section_type
    and attempt.current_question_id is not None
    and attempt.current_question_id != target_question.id
  ):
    current_question = await TestQuestions.get_or_none(id=attempt.current_question_id)
    if (
      current_question
      and current_question.section_id == target_section.id
      and target_question.order_number < current_question.order_number
    ):
      raise HTTPException(
        status_code=409,
        detail="Mode navigasi ketat aktif: tidak dapat kembali ke soal sebelumnya.",
      )


async def _freeze_other_section_timers(
  attempt_id: int,
  active_section_type: str,
  *,
  complete_previous_in_strict: bool = False,
  previous_section_type: str | None = None,
) -> None:
  other_attempts = await SectionAttempts.filter(test_attempt_id=attempt_id).exclude(
    section_type=active_section_type
  )
  for other in other_attempts:
    changed = False
    if other.timer_started_at is not None:
      other.remaining_seconds = _resolved_section_remaining_seconds(other)
      other.timer_started_at = None
      changed = True
    if (
      complete_previous_in_strict
      and previous_section_type
      and other.section_type == previous_section_type
      and other.status != "COMPLETED"
    ):
      other.status = "COMPLETED"
      changed = True
    if changed:
      await other.save()


async def sync_mock_test_timer(
  attempt_id: int,
  section_type: str,
  question_id: int | None,
  remaining_seconds: int,
  auth_user: JwtAuthorizationCredentials,
  paused: bool = False,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  attempt = await MockTestAttempts.get_or_none(id=attempt_id, user_id=user_id)
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")
  if attempt.status != "IN_PROGRESS":
    raise HTTPException(status_code=400, detail="Ujian sudah selesai atau tidak aktif")

  section = await TestSections.filter(
    mock_test_id=attempt.mock_test_id, section_type=section_type
  ).first()
  section_attempt = await SectionAttempts.filter(
    test_attempt_id=attempt.id, section_type=section_type
  ).first()
  if not section or not section_attempt:
    raise HTTPException(status_code=404, detail="Bagian ujian tidak ditemukan")

  target_question: TestQuestions | None = None
  if question_id is not None:
    target_question = await TestQuestions.filter(id=question_id, section_id=section.id).first()
    if not target_question:
      raise HTTPException(status_code=400, detail="Pertanyaan tidak termasuk dalam bagian ujian ini")

  if not paused:
    await _enforce_navigation_policy(
      attempt=attempt,
      target_section=section,
      target_section_attempt=section_attempt,
      target_question=target_question,
    )

  strict = await is_strict_navigation_enabled()
  prev_section_type = attempt.current_section_type
  await _freeze_other_section_timers(
    attempt.id,
    section_type,
    complete_previous_in_strict=(
      strict and not paused and bool(prev_section_type) and prev_section_type != section_type
    ),
    previous_section_type=prev_section_type,
  )

  now = datetime.now()
  max_seconds = max(60, section.duration_minutes * 60)
  safe_remaining = max(0, min(max_seconds, remaining_seconds))

  attempt.current_section_type = section_type
  if question_id is not None:
    attempt.current_question_id = question_id
  attempt.remaining_seconds = safe_remaining
  attempt.timer_started_at = None if paused else now
  attempt.last_activity_at = now
  await attempt.save()

  if question_id is not None:
    section_attempt.current_question_id = question_id
  section_attempt.remaining_seconds = safe_remaining
  section_attempt.timer_started_at = None if paused else now
  section_attempt.last_activity_at = now
  if section_attempt.status == "NOT_STARTED" and not paused:
    section_attempt.status = "IN_PROGRESS"
  await section_attempt.save()

  return {
    "status": "success",
    "data": {
      "attempt": serialize_data(attempt),
      "section_timer_state": _serialize_section_timer_state(section_attempt),
    },
  }


async def submit_question_answer(
  attempt_id: int,
  question_id: int,
  user_answer_text: str | None,
  audio_file: UploadFile | None,
  auth_user: JwtAuthorizationCredentials,
  background_tasks: BackgroundTasks | None = None,
) -> dict:
  _ = background_tasks  # AI grading ditunda sampai finish_mock_test agar sesi aktif tidak terkunci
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

  await _enforce_navigation_policy(
    attempt=attempt,
    target_section=question.section,
    target_section_attempt=section_attempt,
    target_question=question,
  )

  strict = await is_strict_navigation_enabled()
  prev_section_type = attempt.current_section_type
  await _freeze_other_section_timers(
    attempt.id,
    question.section.section_type,
    complete_previous_in_strict=(
      strict and bool(prev_section_type) and prev_section_type != question.section.section_type
    ),
    previous_section_type=prev_section_type,
  )

  now = datetime.now()
  if section_attempt.status == "NOT_STARTED":
    section_attempt.status = "IN_PROGRESS"
  section_attempt.current_question_id = question.id
  section_attempt.last_activity_at = now
  if section_attempt.remaining_seconds is None:
    section_attempt.remaining_seconds = question.section.duration_minutes * 60
    section_attempt.timer_started_at = now
  elif section_attempt.timer_started_at is None:
    section_attempt.timer_started_at = now
  await section_attempt.save()

  resolved_sec_remaining = _resolved_section_remaining_seconds(section_attempt)
  attempt.current_section_type = question.section.section_type
  attempt.current_question_id = question.id
  attempt.last_activity_at = now
  attempt.remaining_seconds = resolved_sec_remaining
  attempt.timer_started_at = now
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
    file_extension = Path(audio_file.filename or "").suffix or ".wav"
    unique_filename = f"{uuid4()}{file_extension}"
    file_path = _SPEAKING_AUDIO_STORAGE / unique_filename
    with open(file_path, "wb") as f:
      f.write(await audio_file.read())

    answer.user_audio_url = f"/storage/speaking_records/{unique_filename}"
    answer.is_correct = None
    answer.score = None
    answer.grading_status = "PENDING"
    answer.ai_feedback = "Rekaman tersimpan. Akan dinilai oleh AI saat ujian disubmit."
    await answer.save()
  elif _is_ai_writing_question(question):
    answer.user_answer_text = user_answer_text
    answer.is_correct = None
    answer.score = None
    answer.grading_status = "PENDING"
    answer.ai_feedback = "Jawaban tersimpan. Akan dikoreksi oleh AI saat ujian disubmit."
    await answer.save()
  else:
    eval_res = evaluate_objective_answer(
      response_mode=_question_response_mode(question),
      options=question.options,
      sample_answer=question.sample_answer,
      user_answer_text=user_answer_text,
    )
    answer.user_answer_text = user_answer_text
    answer.is_correct = eval_res.is_correct
    answer.score = None
    answer.grading_status = "NOT_REQUIRED"
    await answer.save()

  return {"status": "success", "message": "Jawaban berhasil disimpan", "data": serialize_data(answer)}


async def finish_mock_test(
  attempt_id: int,
  auth_user: JwtAuthorizationCredentials,
  background_tasks: BackgroundTasks | None = None,
) -> dict:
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
    return {
      "status": "success",
      "message": "Ujian sudah diselesaikan sebelumnya",
      "data": serialize_data(attempt),
    }

  test_type = attempt.mock_test.test_type.upper()
  min_subj_score = _minimum_subjective_score(test_type)

  await _ensure_section_attempts(attempt.id, attempt.mock_test_id)
  await _create_missing_answers(attempt.id, attempt.mock_test_id, test_type)

  writing_answer_ids: list[int] = []
  speaking_jobs: list[tuple[int, str]] = []

  section_attempts = await SectionAttempts.filter(test_attempt_id=attempt.id)
  for section_attempt in section_attempts:
    if section_attempt.timer_started_at is not None:
      section_attempt.remaining_seconds = _resolved_section_remaining_seconds(section_attempt)
      section_attempt.timer_started_at = None
    answers = await UserAnswers.filter(section_attempt_id=section_attempt.id).prefetch_related("question")
    has_section_pending = False

    for ans in answers:
      if ans.grading_status != "PENDING":
        continue
      q = ans.question
      if _is_audio_response_question(q):
        rel_path = (ans.user_audio_url or "").strip().lstrip("/")
        abs_path = BASE_DIR / rel_path if rel_path else None
        if not abs_path or not abs_path.exists():
          ans.score = min_subj_score
          ans.grading_status = "FAILED"
          ans.ai_feedback = "File audio tidak ditemukan. Sistem memberi skor minimum untuk prompt ini."
          await ans.save()
        else:
          speaking_jobs.append((ans.id, str(abs_path)))
          has_section_pending = True
      elif _is_ai_writing_question(q):
        if not (ans.user_answer_text or "").strip():
          ans.score = min_subj_score
          ans.grading_status = "FAILED"
          ans.ai_feedback = "Jawaban kosong. Sistem memberi skor minimum karena tidak ada respons yang dikirim."
          await ans.save()
        else:
          writing_answer_ids.append(ans.id)
          has_section_pending = True
      else:
        eval_res = evaluate_objective_answer(
          response_mode=_question_response_mode(q),
          options=q.options,
          sample_answer=q.sample_answer,
          user_answer_text=ans.user_answer_text,
        )
        ans.is_correct = eval_res.is_correct
        ans.grading_status = "NOT_REQUIRED"
        await ans.save()

    section_attempt.status = "IN_PROGRESS" if has_section_pending else "COMPLETED"
    await section_attempt.save()

  has_pending_ai = bool(writing_answer_ids or speaking_jobs)
  attempt.timer_started_at = None
  attempt.status = "GRADING" if has_pending_ai else "COMPLETED"
  if not has_pending_ai:
    attempt.completed_at = datetime.now()
  await attempt.save()

  await calculate_overall_score(attempt.id)

  if background_tasks is not None:
    for ans_id in writing_answer_ids:
      background_tasks.add_task(evaluate_writing_async, ans_id)
    for ans_id, audio_path in speaking_jobs:
      background_tasks.add_task(evaluate_speaking_async, ans_id, audio_path)
  else:
    for ans_id in writing_answer_ids:
      await evaluate_writing_async(ans_id)
    for ans_id, audio_path in speaking_jobs:
      await evaluate_speaking_async(ans_id, audio_path)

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

  # Validasi kepemilikan & status sebelum menghitung ulang skor
  owned_attempt = await MockTestAttempts.filter(id=attempt_id, user_id=user_id).first()
  if not owned_attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")
  if owned_attempt.status == "IN_PROGRESS":
    raise HTTPException(
      status_code=409,
      detail="Ujian masih berlangsung. Selesaikan ujian terlebih dahulu untuk melihat hasil.",
    )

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
          "question_id": ans.question_id,
          "question": _serialize_question_for_client(
            ans.question, request, include_answer_keys=True
          ),
          "user_answer_text": ans.user_answer_text,
          "user_audio_url": _absolute_media_url(request, ans.user_audio_url),
          "is_correct": ans.is_correct,
          "score": ans.score,
          "ai_feedback": ans.ai_feedback,
          "grading_status": ans.grading_status,
        }
      )
    results.append(
      {
        "section_type": section_attempt.section_type,
        "score": section_attempt.score,
        "feedback": section_attempt.feedback,
        "status": section_attempt.status,
        "timer_state": _serialize_section_timer_state(section_attempt),
        "answers": answers_data,
      }
    )

  validated_sections = [MockTestResultSectionPayload.model_validate(item).model_dump() for item in results]
  return {"status": "success", "data": {"attempt": serialize_data(attempt), "sections": validated_sections}}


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
  sections = await TestSections.filter(mock_test_id=mock_test_id).order_by("order_number")
  if not sections:
    return
  first_section = sections[0]
  first_question = await TestQuestions.filter(section_id=first_section.id).order_by("order_number").first()
  now = datetime.now()
  current_question_id = first_question.id if first_question else None
  attempt.current_section_type = first_section.section_type
  attempt.current_question_id = current_question_id
  attempt.remaining_seconds = first_section.duration_minutes * 60
  attempt.timer_started_at = now
  attempt.last_activity_at = now
  await attempt.save()

  for section in sections:
    section_attempt = await SectionAttempts.filter(
      test_attempt_id=attempt_id, section_type=section.section_type
    ).first()
    if not section_attempt:
      continue
    if section.id == first_section.id:
      section_attempt.current_question_id = current_question_id
      section_attempt.remaining_seconds = first_section.duration_minutes * 60
      section_attempt.timer_started_at = now
      section_attempt.last_activity_at = now
      section_attempt.status = "IN_PROGRESS"
    elif section_attempt.remaining_seconds is None:
      section_attempt.remaining_seconds = section.duration_minutes * 60
      section_attempt.timer_started_at = None
    await section_attempt.save()


async def _activate_resumed_timer(attempt_id: int, mock_test_id: int) -> None:
  attempt = await MockTestAttempts.get(id=attempt_id)
  if not attempt.current_section_type:
    await _initialize_attempt_timer(attempt_id, mock_test_id)
    return

  now = datetime.now()
  section_attempt = await SectionAttempts.filter(
    test_attempt_id=attempt_id, section_type=attempt.current_section_type
  ).first()
  if section_attempt:
    if section_attempt.remaining_seconds is None:
      sec = await TestSections.filter(
        mock_test_id=mock_test_id, section_type=attempt.current_section_type
      ).first()
      section_attempt.remaining_seconds = (sec.duration_minutes * 60) if sec else 1800
    else:
      section_attempt.remaining_seconds = _resolved_section_remaining_seconds(section_attempt)
    section_attempt.timer_started_at = now
    section_attempt.last_activity_at = now
    if section_attempt.status == "NOT_STARTED":
      section_attempt.status = "IN_PROGRESS"
    await section_attempt.save()

    attempt.remaining_seconds = section_attempt.remaining_seconds
    attempt.timer_started_at = now
    attempt.last_activity_at = now
    await attempt.save()


def _resolved_remaining_seconds(attempt: MockTestAttempts) -> int | None:
  if attempt.remaining_seconds is None:
    return None
  if not attempt.timer_started_at:
    return max(0, attempt.remaining_seconds)
  elapsed = int((datetime.now() - attempt.timer_started_at.replace(tzinfo=None)).total_seconds())
  return max(0, attempt.remaining_seconds - max(0, elapsed))


def _resolved_section_remaining_seconds(section_attempt: SectionAttempts | None) -> int | None:
  if not section_attempt or section_attempt.remaining_seconds is None:
    return None
  if not section_attempt.timer_started_at:
    return max(0, section_attempt.remaining_seconds)
  elapsed = int((datetime.now() - section_attempt.timer_started_at.replace(tzinfo=None)).total_seconds())
  return max(0, section_attempt.remaining_seconds - max(0, elapsed))


async def _backfill_current_section_timer(
  attempt: MockTestAttempts, section_attempts: list[SectionAttempts]
) -> None:
  if not attempt.current_section_type or attempt.remaining_seconds is None:
    return
  for section_attempt in section_attempts:
    if section_attempt.section_type != attempt.current_section_type:
      continue
    if section_attempt.remaining_seconds is not None:
      return
    section_attempt.current_question_id = attempt.current_question_id
    section_attempt.remaining_seconds = _resolved_remaining_seconds(attempt)
    section_attempt.timer_started_at = datetime.now() if attempt.timer_started_at else None
    section_attempt.last_activity_at = attempt.last_activity_at
    await section_attempt.save()
    return


def _serialize_section_timer_state(section_attempt: SectionAttempts | None) -> dict | None:
  if not section_attempt:
    return None
  return serialize_data({
    "section_attempt_id": section_attempt.id,
    "section_type": section_attempt.section_type,
    "current_question_id": section_attempt.current_question_id,
    "remaining_seconds": _resolved_section_remaining_seconds(section_attempt),
    "timer_started_at": section_attempt.timer_started_at,
    "last_activity_at": section_attempt.last_activity_at,
  })


async def _ensure_section_attempts(attempt_id: int, mock_test_id: int) -> None:
  sections = await TestSections.filter(mock_test_id=mock_test_id).order_by("order_number")
  for section in sections:
    existing = await SectionAttempts.filter(
      test_attempt_id=attempt_id, section_type=section.section_type
    ).first()
    if not existing:
      await SectionAttempts.create(
        test_attempt_id=attempt_id,
        section_type=section.section_type,
        status="NOT_STARTED",
        remaining_seconds=section.duration_minutes * 60,
      )


async def _create_missing_answers(attempt_id: int, mock_test_id: int, test_type: str) -> None:
  section_attempts = await SectionAttempts.filter(test_attempt_id=attempt_id)
  section_attempt_by_type = {item.section_type: item for item in section_attempts}
  sections = await TestSections.filter(mock_test_id=mock_test_id).order_by("order_number")
  min_subj_score = _minimum_subjective_score(test_type)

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
        answer.score = min_subj_score
        answer.grading_status = "FAILED"
        answer.ai_feedback = "Audio tidak dikirim. Sistem memberi skor minimum untuk prompt ini."
      elif _is_ai_writing_question(question):
        answer.user_answer_text = ""
        answer.score = min_subj_score
        answer.grading_status = "FAILED"
        answer.ai_feedback = "Jawaban kosong. Sistem memberi skor minimum karena tidak ada respons yang dikirim."
      else:
        answer.user_answer_text = ""
        answer.is_correct = False
        answer.grading_status = "NOT_REQUIRED"
      await answer.save()


async def _serialize_attempt_workspace(attempt_id: int, request: Request) -> dict:
  attempt = await MockTestAttempts.get(id=attempt_id).prefetch_related("mock_test")
  sections = await TestSections.filter(mock_test_id=attempt.mock_test_id).order_by("order_number")
  section_attempts = await SectionAttempts.filter(test_attempt_id=attempt.id)
  await _backfill_current_section_timer(attempt, list(section_attempts))
  section_attempts = await SectionAttempts.filter(test_attempt_id=attempt.id)
  section_attempt_by_type = {item.section_type: item for item in section_attempts}
  strict = await is_strict_navigation_enabled()

  sections_data = []
  existing_answers: dict[int, dict] = {}
  for section in sections:
    section_attempt = section_attempt_by_type.get(section.section_type)
    if section_attempt:
      answers = await UserAnswers.filter(section_attempt_id=section_attempt.id)
      for answer in answers:
        existing_answers[answer.question_id] = _serialize_answer_for_workspace(answer, request)

    questions = await TestQuestions.filter(section_id=section.id).prefetch_related(
      "reading_passage", "audio_source", "writing_task", "speaking_prompt"
    ).order_by("order_number")
    questions_data = []
    for question in questions:
      question_data = _serialize_question_for_client(
        question, request, include_answer_keys=False
      )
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
        "timer_state": _serialize_section_timer_state(section_attempt) if section_attempt else None,
        "questions": questions_data,
      }
    )

  section_timer_states = [
    _serialize_section_timer_state(section_attempt)
    for section_attempt in section_attempts
  ]
  active_sa = section_attempt_by_type.get(attempt.current_section_type or "")
  resolved_active_remaining = (
    _resolved_section_remaining_seconds(active_sa)
    if active_sa is not None
    else _resolved_remaining_seconds(attempt)
  )
  payload = {
    "attempt_id": attempt.id,
    "attempt": serialize_data(attempt),
    "mock_test": serialize_data(attempt.mock_test),
    "sections": sections_data,
    "existing_answers": existing_answers,
    "timer_state": serialize_data({
      "current_section_type": attempt.current_section_type,
      "current_question_id": attempt.current_question_id,
      "remaining_seconds": resolved_active_remaining,
      "last_activity_at": attempt.last_activity_at,
    }),
    "section_timer_states": section_timer_states,
    "strict_navigation": strict,
  }
  return MockTestAttemptWorkspacePayload.model_validate(payload).model_dump()


def _serialize_answer_for_workspace(answer: UserAnswers, request: Request) -> dict:
  # Sembunyikan is_correct selama ujian aktif agar peserta tidak menebak kunci jawaban secara trial-and-error
  return {
    "id": answer.id,
    "question_id": answer.question_id,
    "user_answer_text": answer.user_answer_text,
    "user_audio_url": _absolute_media_url(request, answer.user_audio_url),
    "is_correct": None,
    "score": answer.score,
    "ai_feedback": answer.ai_feedback,
    "grading_status": answer.grading_status,
  }


def _serialize_question_for_client(
  question: TestQuestions,
  request: Request,
  *,
  include_answer_keys: bool = False,
) -> dict:
  question_data = copy.deepcopy(serialize_data(question))
  question_data["response_mode"] = _question_response_mode(question)

  if getattr(question, "reading_passage", None):
    reading_dict = copy.deepcopy(serialize_data(question.reading_passage))
    question_data["reading_passage"] = reading_dict
    question_data["passage_text"] = question.reading_passage.passage_text
  elif question.passage_text:
    question_data["passage_text"] = question.passage_text

  if getattr(question, "audio_source", None):
    audio_dict = copy.deepcopy(serialize_data(question.audio_source))
    if not include_answer_keys:
      audio_dict.pop("transcript", None)
    question_data["audio_source"] = audio_dict

  if getattr(question, "writing_task", None):
    writing_dict = copy.deepcopy(serialize_data(question.writing_task))
    if not include_answer_keys:
      writing_dict.pop("model_answer", None)
    question_data["writing_task"] = writing_dict

  if getattr(question, "speaking_prompt", None):
    question_data["speaking_prompt"] = copy.deepcopy(serialize_data(question.speaking_prompt))

  if not include_answer_keys:
    question_data["sample_answer"] = None
    opts = question_data.get("options")
    if isinstance(opts, dict):
      sanitized_opts = {k: v for k, v in opts.items() if k not in _SECRET_OPTION_KEYS}
      if isinstance(sanitized_opts.get("metadata"), dict):
        sanitized_meta = {
          mk: mv
          for mk, mv in sanitized_opts["metadata"].items()
          if mk not in {"transcript_reference", "answer", "correct_answer"}
        }
        sanitized_opts["metadata"] = sanitized_meta
      question_data["options"] = sanitized_opts

  _normalize_media_fields(question_data, request)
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

  audio_source = data.get("audio_source")
  if isinstance(audio_source, dict):
    _normalize_media_fields(audio_source, request)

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

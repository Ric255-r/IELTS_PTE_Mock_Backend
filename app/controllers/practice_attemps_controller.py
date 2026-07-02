from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from fastapi_jwt import JwtAuthorizationCredentials

from app.core.audit import audit_action
from app.core.serializer import serialize_data
from app.controllers.gamification_controller import add_xp, check_and_unlock_achievements, update_daily_streak
from app.controllers.notifications_controller import create_notification
from app.dependencies.auth import get_authenticated_user
from app.models import (
  PracticeAnswers,
  PracticeAttempts,
  PracticeQuestionOptions,
  PracticeQuestions,
  PracticeSets,
)


async def start_practice_attempt(
  practice_set_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  user = await get_authenticated_user(auth_user)
  practice_set = await _get_user_practice_set(practice_set_id, user.id)
  total_questions = await PracticeQuestions.filter(practice_set=practice_set).count()

  if total_questions == 0:
    raise HTTPException(status_code=422, detail="Practice set has no questions")

  latest_attempt = await _get_latest_user_attempt_for_practice_set(
    practice_set,
    user.id,
  )
  if latest_attempt:
    return {
      "status": "success",
      "message": "Practice attempt fetched",
      "data": await _serialize_attempt_detail(latest_attempt),
    }

  with audit_action("start_practice_attempt", {"module": "practice_attempts"}):
    attempt = await PracticeAttempts.create(
      practice_set=practice_set,
      user=user,
      status="IN_PROGRESS",
      total_questions=total_questions,
      correct_count=0,
      wrong_count=0,
      score=None,
    )

  return {
    "status": "success",
    "message": "Practice attempt started",
    "data": await _serialize_attempt_detail(attempt),
  }


async def get_practice_attempt_detail(
  attempt_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  user = await get_authenticated_user(auth_user)
  attempt = await _get_user_attempt(attempt_id, user.id)

  return {
    "status": "success",
    "message": "Practice attempt fetched",
    "data": await _serialize_attempt_detail(attempt),
  }


async def finish_practice_attempt(
  attempt_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  user = await get_authenticated_user(auth_user)
  attempt = await _get_user_attempt(attempt_id, user.id)

  if attempt.status == "COMPLETED":
    return {
      "status": "success",
      "message": "Practice attempt already completed",
      "data": await _serialize_attempt_detail(attempt),
    }

  answers = await PracticeAnswers.filter(attempt=attempt)
  answered_question_count = len(answers)
  if answered_question_count == 0:
    raise HTTPException(status_code=422, detail="No answers submitted yet")

  pending_grading_count = _count_pending_essay_grading(answers)
  if pending_grading_count > 0:
    raise HTTPException(
      status_code=409,
      detail=f"{pending_grading_count} essay answer(s) are still being graded",
    )

  correct_count = _count_correct_answers(answers)
  wrong_count = attempt.total_questions - correct_count
  final_score = _calculate_final_attempt_score(answers, attempt.total_questions)

  with audit_action("finish_practice_attempt", {"module": "practice_attempts"}):
    attempt.status = "COMPLETED"
    attempt.correct_count = correct_count
    attempt.wrong_count = wrong_count
    attempt.score = final_score
    attempt.completed_at = datetime.now()
    await attempt.save()

  # === Gamification: award XP based on score ===
  xp_amount = int(final_score)  # XP = final score (e.g. score 85.00 -> 85 XP)
  await add_xp(user.id, xp_amount)
  await create_notification(
    user_id=user.id,
    notification_type="PRACTICE_COMPLETED",
    title="Latihan selesai",
    message=f"Skor akhir Anda {final_score}. Anda mendapat {xp_amount} XP.",
    data={"attempt_id": attempt.id, "practice_set_id": attempt.practice_set_id},
  )

  # === Gamification: update daily streak ===
  await update_daily_streak(user.id)

  # === Gamification: check and unlock achievements ===
  await check_and_unlock_achievements(user.id)

  return {
    "status": "success",
    "message": "Practice attempt completed",
    "data": await _serialize_attempt_detail(attempt),
  }


async def _get_user_practice_set(practice_set_id: int, user_id: int) -> PracticeSets:
  practice_set = await PracticeSets.get_or_none(id=practice_set_id, user_id=user_id)
  if not practice_set:
    raise HTTPException(status_code=404, detail="Practice set not found")
  return practice_set


async def _get_user_attempt(attempt_id: int, user_id: int) -> PracticeAttempts:
  attempt = await PracticeAttempts.get_or_none(id=attempt_id, user_id=user_id)
  if not attempt:
    raise HTTPException(status_code=404, detail="Practice attempt not found")
  return attempt


async def _get_latest_user_attempt_for_practice_set(
  practice_set: PracticeSets,
  user_id: int,
) -> PracticeAttempts | None:
  completed_attempt = (
    await PracticeAttempts.filter(
      practice_set=practice_set,
      user_id=user_id,
      status="COMPLETED",
    )
    .order_by("-completed_at", "-created_at")
    .first()
  )
  if completed_attempt:
    return completed_attempt

  attempts = await PracticeAttempts.filter(
    practice_set=practice_set,
    user_id=user_id,
  ).order_by("-created_at")

  latest_empty_attempt = None
  for attempt in attempts:
    if latest_empty_attempt is None:
      latest_empty_attempt = attempt

    answer_count = await PracticeAnswers.filter(attempt=attempt).count()
    if answer_count > 0:
      return attempt

  return latest_empty_attempt


def _count_correct_answers(answers: list[PracticeAnswers]) -> int:
  correct_count = 0
  for answer in answers:
    if answer.is_correct is True:
      correct_count += 1
  return correct_count


def _count_pending_essay_grading(answers: list[PracticeAnswers]) -> int:
  pending_count = 0
  for answer in answers:
    if answer.essay_answer is not None and answer.score is None:
      pending_count += 1
  return pending_count


def _calculate_final_attempt_score(
  answers: list[PracticeAnswers],
  total_questions: int,
) -> Decimal:
  if total_questions <= 0:
    return Decimal("0.00")

  total_answer_score = Decimal("0.00")
  for answer in answers:
    if answer.score is not None:
      total_answer_score += Decimal(str(answer.score))

  final_score = total_answer_score / Decimal(total_questions)
  return final_score.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def _serialize_attempt_detail(attempt: PracticeAttempts) -> dict:
  practice_set = await PracticeSets.get(id=attempt.practice_set_id)
  questions = await PracticeQuestions.filter(practice_set=practice_set).order_by(
    "order_number"
  )
  answers = await PracticeAnswers.filter(attempt=attempt)
  answers_by_question_id = {answer.question_id: answer for answer in answers}

  serialized_questions = []
  for question in questions:
    options = await PracticeQuestionOptions.filter(question=question).order_by(
      "option_label"
    )
    answer = answers_by_question_id.get(question.id)
    serialized_questions.append(
      _serialize_question_with_answer(question, options, answer)
    )

  return serialize_data(
    {
      "attempt": _serialize_attempt(attempt),
      "practice_set": _serialize_practice_set(practice_set),
      "questions": serialized_questions,
    }
  )


def _serialize_attempt(attempt: PracticeAttempts) -> dict:
  return serialize_data(
    {
      "id": attempt.id,
      "practice_set_id": attempt.practice_set_id,
      "user_id": attempt.user_id,
      "status": attempt.status,
      "total_questions": attempt.total_questions,
      "correct_count": attempt.correct_count,
      "wrong_count": attempt.wrong_count,
      "score": attempt.score,
      "started_at": attempt.started_at,
      "completed_at": attempt.completed_at,
      "created_at": attempt.created_at,
      "updated_at": attempt.updated_at,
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


def _serialize_question_with_answer(
  question: PracticeQuestions,
  options: list[PracticeQuestionOptions],
  answer: PracticeAnswers | None,
) -> dict:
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
      "options": [_serialize_option(option) for option in options],
      "answer": _serialize_answer(answer) if answer else None,
    }
  )


def _serialize_option(option: PracticeQuestionOptions) -> dict:
  return serialize_data(
    {
      "id": option.id,
      "question_id": option.question_id,
      "option_label": option.option_label,
      "option_text": option.option_text,
    }
  )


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

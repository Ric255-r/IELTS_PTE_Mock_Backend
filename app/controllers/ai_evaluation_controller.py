import asyncio
from datetime import datetime
from decimal import Decimal
import os

from fastapi import HTTPException
import speech_recognition as sr

from app.models import MockTestAttempts, UserAnswers
from app.prompts.grading import (
  build_speaking_grading_prompt,
  build_writing_grading_prompt,
)
from app.schemas.ai.grading import AIGradingResponse
from app.services.ai.providers import get_default_ai_provider
from app.services.ai.retry import RetryService
from app.services.ai.service import AIService
from app.services.mock_tests.scoring import (
  compute_ielts_writing_score,
  evaluate_objective_answer,
  normalize_exam_score,
  pte_item_score_from_credit,
  question_response_mode,
  round_ielts_band,
  round_pte_score,
)

import weakref

# Kunci concurrency untuk AI (loop-safe untuk Python 3.10 + Uvicorn / test loops)
AI_GRADING_CONCURRENCY = 3
_ai_grading_semaphores: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
  weakref.WeakKeyDictionary()
)


def _get_ai_grading_semaphore() -> asyncio.Semaphore:
  loop = asyncio.get_running_loop()
  sem = _ai_grading_semaphores.get(loop)
  if sem is None:
    sem = asyncio.Semaphore(AI_GRADING_CONCURRENCY)
    _ai_grading_semaphores[loop] = sem
  return sem

IELTS_OBJECTIVE_BAND_TABLE: tuple[tuple[int, Decimal], ...] = (
  (39, Decimal("9.0")),
  (37, Decimal("8.5")),
  (35, Decimal("8.0")),
  (32, Decimal("7.5")),
  (30, Decimal("7.0")),
  (26, Decimal("6.5")),
  (23, Decimal("6.0")),
  (18, Decimal("5.5")),
  (16, Decimal("5.0")),
  (13, Decimal("4.5")),
  (10, Decimal("4.0")),
  (8, Decimal("3.5")),
  (6, Decimal("3.0")),
  (4, Decimal("2.5")),
  (2, Decimal("2.0")),
  (1, Decimal("1.0")),
  (0, Decimal("0.0")),
)


def _scaled_correct_count(correct_count: int | float, total_answers: int, target_total: int = 40) -> int:
  if total_answers <= 0:
    return 0
  return round((float(correct_count) / total_answers) * target_total)


def _ielts_objective_score(correct_count: int | float, total_answers: int) -> tuple[Decimal, int]:
  scaled_correct = _scaled_correct_count(correct_count, total_answers)
  for minimum_correct, band in IELTS_OBJECTIVE_BAND_TABLE:
    if scaled_correct >= minimum_correct:
      return band, scaled_correct
  return Decimal("0.0"), scaled_correct


def _minimum_subjective_score(test_type: str) -> Decimal:
  return Decimal("10.00") if test_type.upper() == "PTE" else Decimal("0.00")


def transcribe_audio(audio_path: str) -> str:
  """
  Mengonversi file audio WAV menjadi teks menggunakan SpeechRecognition (Google API Gratis).
  """
  if not os.path.exists(audio_path):
    raise FileNotFoundError(f"Audio file not found: {audio_path}")

  recognizer = sr.Recognizer()
  try:
    with sr.AudioFile(audio_path) as source:
      audio_data = recognizer.record(source)
      text = recognizer.recognize_google(audio_data, language="en-US")
      return text
  except sr.UnknownValueError:
    print("Google Speech Recognition tidak bisa mengidentifikasi suara.")
    return ""
  except sr.RequestError as e:
    print(f"Gagal melakukan request ke Google Speech Recognition: {e}")
    raise HTTPException(
      status_code=502,
      detail="Modul Speech-to-Text gagal memproses audio. Periksa koneksi internet.",
    )
  except Exception as exc:
    print(f"Error pada transkripsi: {exc}")
    return ""


def _get_grading_ai_service() -> AIService:
  return AIService(get_default_ai_provider(), RetryService(max_attempts=3, base_delay_seconds=1.0))


async def _request_ai_grading(prompt: str) -> AIGradingResponse:
  return await _get_grading_ai_service().generate_schema(
    prompt,
    AIGradingResponse,
    system_prompt="You are a professional IELTS and PTE academic examiner. Answer exactly with valid JSON.",
    temperature=0.2,
  )


async def evaluate_writing_async(user_answer_id: int) -> None:
  """
  Proses penilaian essay menulis secara asinkron setelah ujian disubmit.
  """
  answer = (
    await UserAnswers.filter(id=user_answer_id)
    .prefetch_related("question__writing_task", "section_attempt__test_attempt__mock_test")
    .first()
  )
  if not answer:
    return

  question = answer.question
  test_type = answer.section_attempt.test_attempt.mock_test.test_type.upper()
  min_score = _minimum_subjective_score(test_type)

  essay_text = (answer.user_answer_text or "").strip()
  if not essay_text:
    answer.score = min_score
    answer.grading_status = "FAILED"
    answer.ai_feedback = "Jawaban kosong. Sistem memberi skor minimum karena tidak ada respons yang dikirim."
    await answer.save()
    await calculate_overall_score(answer.section_attempt.test_attempt_id)
    return

  answer.grading_status = "GRADING"
  await answer.save()

  options = question.options or {}
  writing_task = getattr(question, "writing_task", None)
  word_limit = (
    getattr(writing_task, "word_limit", None)
    or options.get("word_limit")
  )
  visual_description = getattr(writing_task, "visual_description", None)
  model_answer = (
    getattr(writing_task, "model_answer", None)
    or options.get("model_answer")
    or question.sample_answer
  )

  try:
    async with _get_ai_grading_semaphore():
      prompt = build_writing_grading_prompt(
        question.question_text,
        essay_text,
        test_type,
        question_type=question.question_type,
        word_limit=int(word_limit) if isinstance(word_limit, int) else None,
        visual_description=visual_description,
        model_answer=model_answer,
      )
      result = await _request_ai_grading(prompt)

    answer.score = result.resolved_overall_score(test_type)
    feedback_details = []
    for key, val in result.breakdown.items():
      name = key.replace("_", " ").title()
      feedback_details.append(f"**{name} (Score: {val.score})**: {val.feedback}")

    answer.ai_feedback = (
      f"{result.feedback}\n\n" + "\n\n".join(feedback_details)
      if feedback_details
      else result.feedback
    )
    answer.grading_status = "GRADED"
    await answer.save()
    await calculate_overall_score(answer.section_attempt.test_attempt_id)
  except Exception as exc:
    print(f"Error grading writing: {exc}")
    answer.score = min_score
    answer.ai_feedback = f"Koreksi AI gagal: {str(exc)}"
    answer.grading_status = "FAILED"
    await answer.save()
    await calculate_overall_score(answer.section_attempt.test_attempt_id)


async def evaluate_speaking_async(user_answer_id: int, audio_path: str) -> None:
  """
  Proses penilaian rekaman berbicara secara asinkron setelah ujian disubmit.
  """
  answer = (
    await UserAnswers.filter(id=user_answer_id)
    .prefetch_related(
      "question__speaking_prompt",
      "question__audio_source",
      "section_attempt__test_attempt__mock_test",
    )
    .first()
  )
  if not answer:
    return

  question = answer.question
  test_type = answer.section_attempt.test_attempt.mock_test.test_type.upper()
  min_score = _minimum_subjective_score(test_type)
  answer.grading_status = "GRADING"
  await answer.save()

  try:
    transcription = await asyncio.to_thread(transcribe_audio, audio_path)
    answer.user_answer_text = transcription if transcription else "[Suara tidak terdeteksi]"

    if not transcription:
      answer.score = min_score
      answer.grading_status = "FAILED"
      answer.ai_feedback = "Koreksi gagal karena sistem tidak dapat mendeteksi suara Anda dengan jelas."
      await answer.save()
      await calculate_overall_score(answer.section_attempt.test_attempt_id)
      return

    audio_source = getattr(question, "audio_source", None)
    reference_text = getattr(audio_source, "transcript", None) or question.sample_answer

    async with _get_ai_grading_semaphore():
      prompt = build_speaking_grading_prompt(
        question.question_text,
        transcription,
        test_type,
        question_type=question.question_type,
        reference_text=reference_text,
      )
      result = await _request_ai_grading(prompt)

    answer.score = result.resolved_overall_score(test_type)
    feedback_details = []
    for key, val in result.breakdown.items():
      name = key.replace("_", " ").title()
      feedback_details.append(f"**{name} (Score: {val.score})**: {val.feedback}")

    answer.ai_feedback = (
      f"{result.feedback}\n\n" + "\n\n".join(feedback_details)
      if feedback_details
      else result.feedback
    )
    answer.grading_status = "GRADED"
    await answer.save()
    await calculate_overall_score(answer.section_attempt.test_attempt_id)
  except Exception as exc:
    print(f"Error grading speaking: {exc}")
    answer.score = min_score
    answer.ai_feedback = f"Koreksi AI gagal: {str(exc)}"
    answer.grading_status = "FAILED"
    await answer.save()
    await calculate_overall_score(answer.section_attempt.test_attempt_id)


def _build_attempt_feedback_summary(
  attempt: MockTestAttempts, test_type: str, pending_ai_grading: bool
) -> str:
  completed_intro = (
    "Skor sementara berdasarkan bagian yang sudah selesai dinilai:"
    if pending_ai_grading
    else "Seluruh bagian sudah selesai dinilai oleh sistem dan AI:"
  )
  section_lines: list[str] = []
  weak_sections: list[str] = []
  strong_sections: list[str] = []
  objective_gaps: list[str] = []

  for section_attempt in attempt.section_attempts:
    score_label = section_attempt.score if section_attempt.score is not None else "menunggu AI"
    section_lines.append(f"- **Sesi {section_attempt.section_type}**: Skor {score_label}")
    if section_attempt.score is None:
      continue
    score_value = float(section_attempt.score)
    if test_type == "IELTS":
      if score_value >= 7.0:
        strong_sections.append(section_attempt.section_type)
      elif score_value < 6.0:
        weak_sections.append(section_attempt.section_type)
    else:
      if score_value >= 70:
        strong_sections.append(section_attempt.section_type)
      elif score_value < 58:
        weak_sections.append(section_attempt.section_type)

    objective_answers = [
      answer
      for answer in section_attempt.answers
      if getattr(answer, "grading_status", "NOT_REQUIRED") == "NOT_REQUIRED"
      and answer.is_correct is not None
    ]
    if objective_answers:
      wrong_count = sum(1 for answer in objective_answers if answer.is_correct is False)
      if wrong_count:
        objective_gaps.append(f"{section_attempt.section_type}: {wrong_count} jawaban objektif belum tepat")

  recommendation_lines = []
  if weak_sections:
    recommendation_lines.append(
      "Prioritas latihan: " + ", ".join(weak_sections) + ". Fokus pada tipe soal dengan skor paling rendah terlebih dahulu."
    )
  if objective_gaps:
    recommendation_lines.append("Review jawaban objektif: " + "; ".join(objective_gaps[:3]) + ".")
  if strong_sections:
    recommendation_lines.append(
      "Kekuatan utama: " + ", ".join(strong_sections) + ". Pertahankan strategi pada bagian ini."
    )
  if not recommendation_lines:
    recommendation_lines.append(
      "Performa cukup merata. Lanjutkan latihan timed practice dan review ulang jawaban kosong atau ragu-ragu."
    )

  return (
    completed_intro
    + "\n\n"
    + "\n".join(section_lines)
    + "\n\n**Ringkasan AI**\n"
    + "\n".join(f"- {line}" for line in recommendation_lines)
  )


def _resolve_objective_credit(ans: UserAnswers) -> Decimal:
  question = getattr(ans, "question", None)
  if question is not None:
    eval_res = evaluate_objective_answer(
      response_mode=question_response_mode(question),
      options=question.options,
      sample_answer=question.sample_answer,
      user_answer_text=ans.user_answer_text,
    )
    if eval_res.credit is not None:
      return eval_res.credit
  return Decimal("1") if ans.is_correct is True else Decimal("0")


async def calculate_overall_score(attempt_id: int) -> None:
  """
  Menghitung skor attempt user-only setelah ujian disubmit (GRADING / COMPLETED).
  - Tidak pernah mengubah attempt yang masih IN_PROGRESS.
  - IELTS Reading/Listening memakai konversi band 40 soal; Writing memakai bobot 1/3 Task 1 & 2/3 Task 2;
    pembulatan band mengikuti aturan resmi IELTS (ROUND_HALF_UP ke 0.5 terdekat).
  - PTE memakai rata-rata per item pada skala 10-90 (termasuk partial credit objektif).
  """
  attempt = (
    await MockTestAttempts.filter(id=attempt_id)
    .prefetch_related("mock_test", "section_attempts__answers__question")
    .first()
  )
  if not attempt:
    return

  # Guard kritis: jangan pernah mengunci atau mengubah status attempt yang masih sedang dikerjakan!
  if attempt.status == "IN_PROGRESS":
    return

  test_type = attempt.mock_test.test_type.upper()
  section_scores: list[Decimal] = []
  pending_ai_grading = False

  for section_attempt in attempt.section_attempts:
    answers = list(section_attempt.answers)
    if not answers:
      continue

    if test_type == "IELTS" and section_attempt.section_type in ["READING", "LISTENING"]:
      exact_correct = sum(1 for ans in answers if ans.is_correct is True)
      total_answers = len(answers)
      score, scaled_correct = _ielts_objective_score(exact_correct, total_answers)
      section_attempt.score = score
      section_attempt.feedback = (
        f"Benar {exact_correct} dari {total_answers} soal. "
        f"Estimasi konversi IELTS: {scaled_correct}/40 = band {score}."
      )
      section_attempt.status = "COMPLETED"
      await section_attempt.save()
      section_scores.append(section_attempt.score)
      continue

    objective_answers = [
      ans
      for ans in answers
      if getattr(ans, "grading_status", "NOT_REQUIRED") == "NOT_REQUIRED"
      and ans.is_correct is not None
    ]
    ai_scored_answers = [
      ans
      for ans in answers
      if getattr(ans, "grading_status", "NOT_REQUIRED") != "NOT_REQUIRED"
      and ans.score is not None
    ]
    unresolved_answers = [
      ans
      for ans in answers
      if getattr(ans, "grading_status", "NOT_REQUIRED") in {"PENDING", "GRADING"}
      and ans.score is None
    ]

    if unresolved_answers:
      pending_ai_grading = True
      section_attempt.status = "IN_PROGRESS"
      section_attempt.feedback = "Sebagian jawaban masih dinilai oleh AI."

    if test_type == "IELTS":
      if section_attempt.section_type == "WRITING" and ai_scored_answers:
        task_pairs = [
          (getattr(ans.question, "order_number", None), Decimal(str(ans.score)))
          for ans in ai_scored_answers
        ]
        section_attempt.score = compute_ielts_writing_score(task_pairs)
      elif ai_scored_answers:
        avg_ai = sum((Decimal(str(ans.score)) for ans in ai_scored_answers), Decimal("0")) / Decimal(
          len(ai_scored_answers)
        )
        section_attempt.score = round_ielts_band(avg_ai)
      elif objective_answers:
        exact_correct = sum(1 for ans in objective_answers if ans.is_correct is True)
        score, _ = _ielts_objective_score(exact_correct, len(objective_answers))
        section_attempt.score = score
      else:
        section_attempt.score = None

      if section_attempt.score is not None and not unresolved_answers:
        section_attempt.status = "COMPLETED"
        section_attempt.feedback = "Selesai dinilai oleh AI."
    else:
      # PTE: setiap item diberi bobot setara pada skala 10-90 (termasuk partial credit objektif)
      pte_item_scores: list[Decimal] = []
      exact_correct = 0
      for ans in objective_answers:
        if ans.is_correct is True:
          exact_correct += 1
        credit = _resolve_objective_credit(ans)
        pte_item_scores.append(pte_item_score_from_credit(credit))

      for ans in ai_scored_answers:
        pte_item_scores.append(round_pte_score(Decimal(str(ans.score))))

      if pte_item_scores:
        avg_pte = sum(pte_item_scores, Decimal("0")) / Decimal(len(pte_item_scores))
        section_attempt.score = round_pte_score(avg_pte)
        if not unresolved_answers:
          section_attempt.status = "COMPLETED"
          if objective_answers and ai_scored_answers:
            section_attempt.feedback = (
              f"Benar penuh {exact_correct}/{len(objective_answers)} item objektif "
              f"dan {len(ai_scored_answers)} item subjektif selesai dinilai AI "
              f"(skor sesi {section_attempt.score}/90)."
            )
          elif objective_answers:
            section_attempt.feedback = (
              f"Benar penuh {exact_correct}/{len(objective_answers)} item objektif "
              f"(termasuk kredit parsial PTE, skor sesi {section_attempt.score}/90)."
            )
          else:
            section_attempt.feedback = f"Selesai dinilai oleh AI (skor sesi {section_attempt.score}/90)."
      else:
        section_attempt.score = None

    await section_attempt.save()
    if section_attempt.score is not None:
      section_scores.append(section_attempt.score)

  if not section_scores:
    return

  overall = sum(section_scores, Decimal("0")) / Decimal(len(section_scores))
  attempt.overall_score = normalize_exam_score(overall, test_type)

  if pending_ai_grading:
    attempt.status = "GRADING"
  else:
    attempt.status = "COMPLETED"
    if attempt.completed_at is None:
      attempt.completed_at = datetime.now()

  attempt.ai_feedback = _build_attempt_feedback_summary(attempt, test_type, pending_ai_grading)
  await attempt.save()

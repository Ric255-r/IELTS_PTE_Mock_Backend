import os
from uuid import uuid4
from datetime import datetime
from fastapi import HTTPException, UploadFile, BackgroundTasks
from fastapi_jwt import JwtAuthorizationCredentials

from app.core.config import BASE_DIR
from app.core.serializer import serialize_data
from app.dependencies.auth import token_subject
from app.models import (
  MockTests,
  TestSections,
  TestQuestions,
  MockTestAttempts,
  SectionAttempts,
  UserAnswers,
)
from app.controllers.ai_evaluation_controller import (
  evaluate_writing_async,
  evaluate_speaking_async,
  calculate_overall_score,
)
from pathlib import Path

_SPEAKING_AUDIO_STORAGE = BASE_DIR / "storage" / "speaking_records"


async def get_available_mock_tests() -> dict:
  tests = await MockTests.filter(is_active=True).order_by("-id")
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
  mock_test_id: int, auth_user: JwtAuthorizationCredentials
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  mock_test = await MockTests.get_or_none(id=mock_test_id)
  if not mock_test:
    raise HTTPException(status_code=404, detail="Simulasi ujian tidak ditemukan")

  # Ambal data sections dan questions
  sections = await TestSections.filter(mock_test_id=mock_test.id).order_by(
    "order_number"
  )

  # Inisialisasi attempt
  attempt = await MockTestAttempts.create(
    user_id=user_id, mock_test_id=mock_test.id, status="IN_PROGRESS"
  )

  # Buat record section attempt untuk masing-masing bagian
  for sec in sections:
    await SectionAttempts.create(
      test_attempt_id=attempt.id, section_type=sec.section_type, status="NOT_STARTED"
    )

  # Susun payload data untuk dikirim ke frontend
  sections_data = []
  for sec in sections:
    questions = await TestQuestions.filter(section_id=sec.id).prefetch_related("reading_passage", "audio_source", "writing_task", "speaking_prompt").order_by("order_number")
    questions_data = []
    for question in questions:
      question_data = serialize_data(question)
      if getattr(question, "reading_passage", None):
        question_data["reading_passage"] = serialize_data(question.reading_passage)
        question_data["passage_text"] = question.reading_passage.passage_text
      if getattr(question, "audio_source", None):
        question_data["audio_source"] = serialize_data(question.audio_source)
      if getattr(question, "writing_task", None):
        question_data["writing_task"] = serialize_data(question.writing_task)
      if getattr(question, "speaking_prompt", None):
        question_data["speaking_prompt"] = serialize_data(question.speaking_prompt)
      questions_data.append(question_data)

    sections_data.append(
      {
        "id": sec.id,
        "section_type": sec.section_type,
        "instructions": sec.instructions,
        "duration_minutes": sec.duration_minutes,
        "questions": questions_data,
      }
    )

  return {
    "status": "success",
    "message": "Sesi simulasi dimulai",
    "data": {
      "attempt_id": attempt.id,
      "mock_test": serialize_data(mock_test),
      "sections": sections_data,
    },
  }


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

  question = (
    await TestQuestions.filter(id=question_id).prefetch_related("section").first()
  )
  if not question:
    raise HTTPException(status_code=404, detail="Pertanyaan tidak ditemukan")

  # Cari section_attempt yang sesuai
  section_attempt = await SectionAttempts.filter(
    test_attempt_id=attempt.id, section_type=question.section.section_type
  ).first()
  if not section_attempt:
    raise HTTPException(status_code=404, detail="Bagian ujian tidak ditemukan")

  # Set status section_attempt menjadi IN_PROGRESS jika belum
  if section_attempt.status == "NOT_STARTED":
    section_attempt.status = "IN_PROGRESS"
    await section_attempt.save()

  # Ambil atau buat record UserAnswers
  answer = await UserAnswers.get_or_none(
    section_attempt_id=section_attempt.id, question_id=question.id
  )
  if not answer:
    answer = UserAnswers(section_attempt_id=section_attempt.id, question_id=question.id)

  # 1. Penanganan Sesi Listening / Reading (MCQ atau Isian Singkat)
  if question.section.section_type in ["LISTENING", "READING"]:
    answer.user_answer_text = user_answer_text

    # Grading dasar otomatis jika kunci jawaban tersedia
    if question.options and "correct_answer" in question.options:
      correct = str(question.options.get("correct_answer")).strip().lower()
      user_ans = str(user_answer_text).strip().lower()
      answer.is_correct = correct == user_ans
    elif question.sample_answer:
      # Jika isian singkat, cocokkan dengan sample_answer
      correct = str(question.sample_answer).strip().lower()
      user_ans = str(user_answer_text).strip().lower()
      answer.is_correct = correct == user_ans

    await answer.save()

  # 2. Penanganan Sesi Writing (Esai)
  elif question.section.section_type == "WRITING":
    answer.user_answer_text = user_answer_text
    # Reset score karena dikoreksi ulang oleh AI
    answer.score = None
    answer.ai_feedback = "Sedang dikoreksi oleh AI..."
    await answer.save()

    # Tambahkan background task untuk penilaian esai
    background_tasks.add_task(evaluate_writing_async, answer.id)

  # 3. Penanganan Sesi Speaking (Perekaman Suara per nomor soal)
  elif question.section.section_type == "SPEAKING":
    if not audio_file:
      raise HTTPException(
        status_code=400, detail="File audio wajib dikirim untuk sesi Speaking"
      )

    # Buat storage folder jika belum ada
    os.makedirs(_SPEAKING_AUDIO_STORAGE, exist_ok=True)

    # Buat nama file unik
    file_extension = Path(audio_file.filename).suffix or ".wav"
    unique_filename = f"{uuid4()}{file_extension}"
    file_path = _SPEAKING_AUDIO_STORAGE / unique_filename

    # Simpan file audio secara lokal
    with open(file_path, "wb") as f:
      f.write(await audio_file.read())

    # Simpan path file ke database
    answer.user_audio_url = f"/storage/speaking_records/{unique_filename}"
    answer.score = None
    answer.ai_feedback = "Menganalisis audio dan suara..."
    await answer.save()

    # Tambahkan background task untuk Speech-to-Text dan Penilaian Speaking
    background_tasks.add_task(evaluate_speaking_async, answer.id, str(file_path))

  return {
    "status": "success",
    "message": "Jawaban berhasil disimpan",
    "data": serialize_data(answer),
  }


async def finish_mock_test(
  attempt_id: int, auth_user: JwtAuthorizationCredentials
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

  # Ubah status section_attempt yang belum selesai
  for s_att in attempt.section_attempts:
    if s_att.status == "IN_PROGRESS":
      s_att.status = "COMPLETED"
      await s_att.save()

  await calculate_overall_score(attempt.id)
  attempt = await MockTestAttempts.get(id=attempt.id)

  return {
    "status": "success",
    "message": "Ujian berhasil disubmit. Nilai sedang diproses oleh AI jika ada sesi Writing/Speaking.",
    "data": serialize_data(attempt),
  }


async def get_mock_test_results(
  attempt_id: int, auth_user: JwtAuthorizationCredentials
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  await calculate_overall_score(attempt_id)

  attempt = (
    await MockTestAttempts.filter(id=attempt_id, user_id=user_id)
    .prefetch_related("mock_test", "section_attempts__answers__question__reading_passage", "section_attempts__answers__question__audio_source", "section_attempts__answers__question__writing_task", "section_attempts__answers__question__speaking_prompt")
    .first()
  )
  if not attempt:
    raise HTTPException(status_code=404, detail="Sesi ujian tidak ditemukan")

  # Susun detail jawaban per bagian
  results = []
  for s_att in attempt.section_attempts:
    answers_data = []
    for ans in s_att.answers:
      answers_data.append(
        {
          "id": ans.id,
          "question": _serialize_result_question(ans.question),
          "user_answer_text": ans.user_answer_text,
          "user_audio_url": ans.user_audio_url,
          "is_correct": ans.is_correct,
          "score": ans.score,
          "ai_feedback": ans.ai_feedback,
        }
      )
    results.append(
      {
        "section_type": s_att.section_type,
        "score": s_att.score,
        "feedback": s_att.feedback,
        "status": s_att.status,
        "answers": answers_data,
      }
    )

  return {
    "status": "success",
    "data": {"attempt": serialize_data(attempt), "sections": results},
  }


def _serialize_result_question(question: TestQuestions) -> dict:
  question_data = serialize_data(question)
  if getattr(question, "reading_passage", None):
    question_data["reading_passage"] = serialize_data(question.reading_passage)
    question_data["passage_text"] = question.reading_passage.passage_text
  if getattr(question, "audio_source", None):
    question_data["audio_source"] = serialize_data(question.audio_source)
  if getattr(question, "writing_task", None):
    question_data["writing_task"] = serialize_data(question.writing_task)
  if getattr(question, "speaking_prompt", None):
    question_data["speaking_prompt"] = serialize_data(question.speaking_prompt)
  return question_data

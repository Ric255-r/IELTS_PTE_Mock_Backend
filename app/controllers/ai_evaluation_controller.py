import os
import json
import asyncio
from decimal import Decimal
import speech_recognition as sr
from fastapi import HTTPException
from openai import OpenAI, APIStatusError

from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.core.serializer import escape_raw_latex_json
from app.models import MockTestAttempts, UserAnswers

# Kunci concurrency untuk AI
AI_GRADING_CONCURRENCY = 3
ai_grading_semaphore = asyncio.Semaphore(AI_GRADING_CONCURRENCY)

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


def _scaled_correct_count(correct_count: int, total_answers: int, target_total: int = 40) -> int:
  if total_answers <= 0:
    return 0
  return round((correct_count / total_answers) * target_total)


def _ielts_objective_score(correct_count: int, total_answers: int) -> tuple[Decimal, int]:
  scaled_correct = _scaled_correct_count(correct_count, total_answers)
  for minimum_correct, band in IELTS_OBJECTIVE_BAND_TABLE:
    if scaled_correct >= minimum_correct:
      return band, scaled_correct
  return Decimal("0.0"), scaled_correct


def _pte_objective_score(correct_count: int, total_answers: int) -> Decimal:
  if total_answers <= 0:
    return Decimal("10")
  raw_score = 10 + ((correct_count / total_answers) * 80)
  return Decimal(str(round(raw_score)))


def _normalize_overall_score(score: Decimal, test_type: str) -> Decimal:
  if test_type.upper() == "IELTS":
    return Decimal(str(round(float(score) * 2) / 2))
  return Decimal(str(round(float(score))))


def transcribe_audio(audio_path: str) -> str:
  """
  Mengonversi file audio WAV menjadi teks menggunakan SpeechRecognition (Google API Gratis).
  """
  if not os.path.exists(audio_path):
    raise FileNotFoundError(f"Audio file not found: {audio_path}")

  recognizer = sr.Recognizer()
  try:
    with sr.AudioFile(audio_path) as source:
      # Rekam seluruh data audio
      audio_data = recognizer.record(source)
      # Transkripsi audio (menggunakan bahasa Inggris untuk IELTS/PTE)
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


def _parse_ai_json(content: str) -> dict:
  cleaned_content = _remove_markdown_json_fence(content)
  fixed_content = escape_raw_latex_json(cleaned_content)
  try:
    return json.loads(fixed_content)
  except json.JSONDecodeError as exc:
    print("JSON Decode Error raw content:", content)
    raise HTTPException(
      status_code=502, detail="Format penilaian AI tidak valid (JSON Decode Error)."
    ) from exc


def _request_deepseek_grading(prompt: str) -> dict:
  api_key = get_deepseek_api_key()
  if not api_key:
    raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")

  client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
  try:
    response = client.chat.completions.create(
      model=get_deepseek_chat_model(),
      messages=[
        {
          "role": "system",
          "content": "You are a professional IELTS and PTE academic examiner. Answer exactly with JSON.",
        },
        {"role": "user", "content": prompt},
      ],
      stream=False,
    )
    content = response.choices[0].message.content
    if not content:
      raise HTTPException(status_code=502, detail="AI returned empty grading response")
    return _parse_ai_json(content)
  except APIStatusError as exc:
    raise_deepseek_http_exception(exc)


def _build_writing_grading_prompt(
  question_text: str, essay_answer: str, test_type: str
) -> str:
  if test_type.upper() == "IELTS":
    return f"""
        Evaluate the following IELTS writing response based on official IELTS descriptors.
        Task/Question:
        {question_text}

        User Response:
        {essay_answer}

        Provide a detailed evaluation and band scores for:
        1. Task Achievement / Task Response (score 0.0 - 9.0)
        2. Coherence and Cohesion (score 0.0 - 9.0)
        3. Lexical Resource (score 0.0 - 9.0)
        4. Grammatical Range and Accuracy (score 0.0 - 9.0)

        Calculate the overall score as the average of the four sub-scores, rounded to the nearest half-band (e.g., 6.0, 6.5, 7.0). The overall score must be between 0.0 and 9.0.

        Provide the feedback in Indonesian.
        Return ONLY a valid JSON object matching this schema:
        {{
        "overall_score": 7.0,
        "feedback": "...",
        "breakdown": {{
            "task_response": {{ "score": 7.0, "feedback": "..." }},
            "coherence_cohesion": {{ "score": 6.5, "feedback": "..." }},
            "lexical_resource": {{ "score": 7.0, "feedback": "..." }},
            "grammatical_accuracy": {{ "score": 7.5, "feedback": "..." }}
        }}
        }}
    """
  else:  # PTE
    return f"""
        Evaluate the following PTE Academic writing response based on official PTE guidelines.
        Task/Question:
        {question_text}

        User Response:
        {essay_answer}

        Provide a detailed evaluation and scores for:
        1. Content (score 0.0 - 3.0)
        2. Form (score 0.0 - 2.0)
        3. Grammar (score 0.0 - 2.0)
        4. Vocabulary (score 0.0 - 2.0)
        5. Spelling (score 0.0 - 2.0)
        6. Written Discourse (score 0.0 - 2.0)

        Calculate the overall score out of 90, matching the PTE Academic scale (10 to 90). (Formulate the sub-scores and scale the score proportionally to fit 10-90, where 90 is perfect, and 10 is the base score).

        Provide the feedback in Indonesian.
        Return ONLY a valid JSON object matching this schema:
        {{
        "overall_score": 65.0,
        "feedback": "...",
        "breakdown": {{
            "content": {{ "score": 2.5, "feedback": "..." }},
            "form": {{ "score": 2.0, "feedback": "..." }},
            "grammar": {{ "score": 1.5, "feedback": "..." }},
            "vocabulary": {{ "score": 2.0, "feedback": "..." }},
            "spelling": {{ "score": 2.0, "feedback": "..." }},
            "written_discourse": {{ "score": 1.5, "feedback": "..." }}
        }}
        }}
    """


def _build_speaking_grading_prompt(
  question_text: str, transcription: str, test_type: str
) -> str:
  if test_type.upper() == "IELTS":
    return f"""
Evaluate the following IELTS speaking response transcript based on official IELTS speaking descriptors.
Note: The response was transcribed from audio using Speech-to-Text. Treat spelling/transcription errors leniently, focusing on grammar and coherence.

Task/Question:
{question_text}

Transcribed Speech:
{transcription}

Provide a detailed evaluation and band scores for:
1. Fluency and Coherence (score 0.0 - 9.0)
2. Lexical Resource (score 0.0 - 9.0)
3. Grammatical Range and Accuracy (score 0.0 - 9.0)
4. Pronunciation (score 0.0 - 9.0) - estimate based on the clarity, phonetics indicated by standard STT output, and syntax.

Calculate the overall score as the average of the four sub-scores, rounded to the nearest half-band (e.g., 6.0, 6.5, 7.0). The overall score must be between 0.0 and 9.0.

Provide the feedback in Indonesian.
Return ONLY a valid JSON object matching this schema:
{{
  "overall_score": 6.5,
  "feedback": "...",
  "breakdown": {{
    "fluency_coherence": {{ "score": 6.5, "feedback": "..." }},
    "lexical_resource": {{ "score": 6.0, "feedback": "..." }},
    "grammatical_accuracy": {{ "score": 7.0, "feedback": "..." }},
    "pronunciation": {{ "score": 6.5, "feedback": "..." }}
  }}
}}
"""
  else:  # PTE
    return f"""
Evaluate the following PTE Academic speaking response transcript based on official PTE guidelines.
Note: The response was transcribed from audio using Speech-to-Text.

Task/Question:
{question_text}

Transcribed Speech:
{transcription}

Provide a detailed evaluation and scores for:
1. Oral Fluency (score 0.0 - 5.0)
2. Pronunciation (score 0.0 - 5.0)
3. Content Accuracy (score 0.0 - 5.0)

Calculate the overall score out of 90, matching the PTE Academic scale (10 to 90). (Formulate the sub-scores and scale the score proportionally to fit 10-90, where 90 is perfect, and 10 is the base score).

Provide the feedback in Indonesian.
Return ONLY a valid JSON object matching this schema:
{{
  "overall_score": 58.0,
  "feedback": "...",
  "breakdown": {{
    "oral_fluency": {{ "score": 4.0, "feedback": "..." }},
    "pronunciation": {{ "score": 3.5, "feedback": "..." }},
    "content": {{ "score": 4.0, "feedback": "..." }}
  }}
}}
"""


async def evaluate_writing_async(user_answer_id: int):
  """
  Proses penilaian essay menulis secara asinkron.
  """
  answer = (
    await UserAnswers.filter(id=user_answer_id)
    .prefetch_related("question", "section_attempt__test_attempt__mock_test")
    .first()
  )
  if not answer:
    return

  question = answer.question
  test_type = answer.section_attempt.test_attempt.mock_test.test_type

  try:
    async with ai_grading_semaphore:
      prompt = _build_writing_grading_prompt(
        question.question_text, answer.user_answer_text, test_type
      )
      result = await asyncio.to_thread(_request_deepseek_grading, prompt)

    answer.score = Decimal(str(result.get("overall_score", 0)))
    # Format feedback gabungan dari sub-scores
    feedback_details = []
    for key, val in result.get("breakdown", {}).items():
      name = key.replace("_", " ").title()
      feedback_details.append(
        f"**{name} (Score: {val.get('score')})**: {val.get('feedback')}"
      )

    answer.ai_feedback = f"{result.get('feedback')}\n\n" + "\n\n".join(feedback_details)
    await answer.save()
  except Exception as exc:
    print(f"Error grading writing: {exc}")
    answer.score = Decimal("0.00")
    answer.ai_feedback = f"Koreksi AI gagal: {str(exc)}"
    await answer.save()


async def evaluate_speaking_async(user_answer_id: int, audio_path: str):
  """
  Proses penilaian rekaman berbicara secara asinkron.
  """
  answer = (
    await UserAnswers.filter(id=user_answer_id)
    .prefetch_related("question", "section_attempt__test_attempt__mock_test")
    .first()
  )
  if not answer:
    return

  question = answer.question
  test_type = answer.section_attempt.test_attempt.mock_test.test_type

  try:
    # 1. Transkripsi audio menggunakan library SpeechRecognition
    transcription = await asyncio.to_thread(transcribe_audio, audio_path)
    answer.user_answer_text = (
      transcription if transcription else "[Suara tidak terdeteksi]"
    )

    if not transcription:
      answer.score = Decimal("0.00")
      answer.ai_feedback = "Koreksi gagal karena AI tidak dapat mendeteksi atau merekam suara Anda dengan jelas."
      await answer.save()
      return

    # 2. Kirim transkrip ke DeepSeek untuk penilaian
    async with ai_grading_semaphore:
      prompt = _build_speaking_grading_prompt(
        question.question_text, transcription, test_type
      )
      result = await asyncio.to_thread(_request_deepseek_grading, prompt)

    answer.score = Decimal(str(result.get("overall_score", 0)))

    feedback_details = []
    for key, val in result.get("breakdown", {}).items():
      name = key.replace("_", " ").title()
      feedback_details.append(
        f"**{name} (Score: {val.get('score')})**: {val.get('feedback')}"
      )

    answer.ai_feedback = f"{result.get('feedback')}\n\n" + "\n\n".join(feedback_details)
    await answer.save()
  except Exception as exc:
    print(f"Error grading speaking: {exc}")
    answer.score = Decimal("0.00")
    answer.ai_feedback = f"Koreksi AI gagal: {str(exc)}"
    await answer.save()


def _build_attempt_feedback_summary(attempt: MockTestAttempts, test_type: str, pending_ai_grading: bool) -> str:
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

    objective_answers = [answer for answer in section_attempt.answers if answer.is_correct is not None]
    if objective_answers:
      wrong_count = sum(1 for answer in objective_answers if answer.is_correct is False)
      if wrong_count:
        objective_gaps.append(f"{section_attempt.section_type}: {wrong_count} jawaban objektif salah")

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


async def calculate_overall_score(attempt_id: int):
  """
  Menghitung skor attempt user-only.
  IELTS Reading/Listening memakai konversi band 40 soal.
  PTE dapat berisi section campuran: objective items + AI-graded essay/audio items.
  """
  attempt = (
    await MockTestAttempts.filter(id=attempt_id)
    .prefetch_related("mock_test", "section_attempts__answers")
    .first()
  )
  if not attempt:
    return

  test_type = attempt.mock_test.test_type.upper()
  section_scores: list[Decimal] = []
  pending_ai_grading = False

  for section_attempt in attempt.section_attempts:
    answers = list(section_attempt.answers)
    if not answers:
      continue

    if test_type == "IELTS" and section_attempt.section_type in ["READING", "LISTENING"]:
      correct_count = sum(1 for ans in answers if ans.is_correct is True)
      total_answers = len(answers)
      score, scaled_correct = _ielts_objective_score(correct_count, total_answers)
      section_attempt.score = score
      section_attempt.feedback = (
        f"Benar {correct_count} dari {total_answers} soal. "
        f"Estimasi konversi IELTS: {scaled_correct}/40 = band {score}."
      )
      section_attempt.status = "COMPLETED"
      await section_attempt.save()
      section_scores.append(section_attempt.score)
      continue

    objective_answers = [ans for ans in answers if ans.is_correct is not None]
    ai_scored_answers = [ans for ans in answers if ans.score is not None]
    unresolved_answers = [ans for ans in answers if ans.is_correct is None and ans.score is None]

    if unresolved_answers:
      pending_ai_grading = True
      section_attempt.status = "IN_PROGRESS"
      section_attempt.feedback = "Sebagian jawaban masih dinilai oleh AI."

    score_parts: list[Decimal] = []
    if objective_answers:
      correct_count = sum(1 for ans in objective_answers if ans.is_correct is True)
      total_objective = len(objective_answers)
      if test_type == "IELTS":
        objective_score, scaled_correct = _ielts_objective_score(correct_count, total_objective)
        objective_feedback = (
          f"Benar {correct_count} dari {total_objective} soal objektif. "
          f"Estimasi konversi IELTS: {scaled_correct}/40 = band {objective_score}."
        )
      else:
        objective_score = _pte_objective_score(correct_count, total_objective)
        objective_feedback = (
          f"Benar {correct_count} dari {total_objective} item objektif. "
          f"Estimasi skor PTE objektif: {objective_score}/90."
        )
      score_parts.append(objective_score)
    else:
      objective_feedback = None

    if ai_scored_answers:
      ai_average = sum(ans.score for ans in ai_scored_answers) / len(ai_scored_answers)
      score_parts.append(_normalize_overall_score(ai_average, test_type))

    if score_parts:
      section_attempt.score = _normalize_overall_score(sum(score_parts) / len(score_parts), test_type)
      if not unresolved_answers:
        section_attempt.status = "COMPLETED"
        if objective_feedback and ai_scored_answers:
          section_attempt.feedback = f"{objective_feedback} Item subjektif selesai dinilai AI."
        elif objective_feedback:
          section_attempt.feedback = objective_feedback
        else:
          section_attempt.feedback = "Selesai dinilai oleh AI."
    else:
      section_attempt.score = None

    await section_attempt.save()
    if section_attempt.score is not None:
      section_scores.append(section_attempt.score)

  if not section_scores:
    return

  overall = sum(section_scores) / len(section_scores)
  attempt.overall_score = _normalize_overall_score(overall, test_type)

  if pending_ai_grading:
    attempt.status = "GRADING"
  else:
    attempt.status = "COMPLETED"
    from datetime import datetime

    attempt.completed_at = datetime.now()

  attempt.ai_feedback = _build_attempt_feedback_summary(attempt, test_type, pending_ai_grading)
  await attempt.save()
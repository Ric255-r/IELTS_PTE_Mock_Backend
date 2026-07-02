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
  get_deepseek_chat_model_flash,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.core.serializer import escape_raw_latex_json
from app.models import MockTestAttempts, UserAnswers

# Kunci concurrency untuk AI
AI_GRADING_CONCURRENCY = 3
ai_grading_semaphore = asyncio.Semaphore(AI_GRADING_CONCURRENCY)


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
      model=get_deepseek_chat_model_flash(),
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


async def calculate_overall_score(attempt_id: int):
  """
  Menghitung total nilai rata-rata dari seluruh skill yang dikerjakan.
  """
  attempt = (
    await MockTestAttempts.filter(id=attempt_id)
    .prefetch_related("mock_test", "section_attempts__answers")
    .first()
  )
  if not attempt:
    return

  section_scores = []

  # Hitung nilai per bagian (Listening, Reading, Writing, Speaking)
  for section_attempt in attempt.section_attempts:
    answers = section_attempt.answers
    if not answers:
      continue

    total_answers = len(answers)

    if section_attempt.section_type in ["READING", "LISTENING"]:
      # Rule-based grading: persentase jawaban benar
      correct_count = sum(1 for ans in answers if ans.is_correct is True)
      raw_percent = (correct_count / total_answers) * 100 if total_answers > 0 else 0

      # Map ke IELTS (0-9) atau PTE (10-90)
      if attempt.mock_test.test_type.upper() == "IELTS":
        # Konversi 0-100% ke 0.0-9.0 band
        # Sederhananya: percentage / 100 * 9, bulatkan ke terdekat 0.5
        score = round((raw_percent / 100 * 9) * 2) / 2
        section_attempt.score = Decimal(str(score))
      else:  # PTE
        # Konversi 0-100% ke 10-90 scale
        score = 10 + (raw_percent / 100 * 80)
        section_attempt.score = Decimal(str(round(score)))

      section_attempt.feedback = (
        f"Menjawab dengan benar {correct_count} dari {total_answers} soal."
      )
      section_attempt.status = "COMPLETED"
      await section_attempt.save()
      section_scores.append(section_attempt.score)

    elif section_attempt.section_type in ["WRITING", "SPEAKING"]:
      # AI-based grading: rata-rata skor per soal esai/speaking
      valid_scores = [ans.score for ans in answers if ans.score is not None]
      if valid_scores:
        avg_score = sum(valid_scores) / len(valid_scores)
        # Bulatkan sesuai tipe tes
        if attempt.mock_test.test_type.upper() == "IELTS":
          avg_score = Decimal(str(round(float(avg_score) * 2) / 2))
        else:  # PTE
          avg_score = Decimal(str(round(float(avg_score))))
        section_attempt.score = avg_score
        section_attempt.status = "COMPLETED"
        section_attempt.feedback = "Selesai dinilai oleh AI."
        await section_attempt.save()
        section_scores.append(section_attempt.score)

  if section_scores:
    overall = sum(section_scores) / len(section_scores)
    if attempt.mock_test.test_type.upper() == "IELTS":
      overall = Decimal(str(round(float(overall) * 2) / 2))
    else:  # PTE
      overall = Decimal(str(round(float(overall))))

    attempt.overall_score = overall
    attempt.status = "COMPLETED"

    # Buat feedback ringkasan gabungan
    feedback_list = []
    for s in attempt.section_attempts:
      feedback_list.append(f"- **Sesi {s.section_type}**: Skor {s.score}")

    attempt.ai_feedback = (
      "Simulasi selesai. Berikut adalah ringkasan skor Anda:\n\n"
      + "\n".join(feedback_list)
    )

    # Gunakan standard import untuk timezone datetime
    from datetime import datetime

    attempt.completed_at = datetime.now()
    await attempt.save()

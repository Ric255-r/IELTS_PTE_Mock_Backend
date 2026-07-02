import json
from fastapi import HTTPException
from openai import OpenAI, APIStatusError

from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
)
from app.core.deepseek_errors import raise_deepseek_http_exception
from app.core.serializer import escape_raw_latex_json
from app.models import MockTests, TestSections, TestQuestions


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
      status_code=502,
      detail="Format data generator AI tidak valid (JSON Decode Error).",
    ) from exc


async def generate_mock_test_from_ai(
  test_type: str = "IELTS", difficulty: str = "MEDIUM"
) -> MockTests:
  api_key = get_deepseek_api_key()
  if not api_key:
    raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")

  client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())

  prompt = f"""
    Generate a complete, high-quality simulated {test_type} Mock Test package.
    Difficulty: {difficulty}.
    The test must contain 4 sections: Reading, Listening, Writing, and Speaking.
    Return EXACTLY a JSON structure matching this format, with no extra text or markdown code blocks:

    {{
      "title": "{test_type} Academic Practice Test - [Generate a relevant academic topic name like 'Renewable Energy Technologies' or 'Urbanization Trends']",
      "reading": {{
        "passage": "Write a 400-500 words academic passage about the topic. Use paragraph breaks.",
        "questions": [
          {{
            "question_text": "Write a multiple choice question based on the passage.",
            "choices": ["A. Choice 1", "B. Choice 2", "C. Choice 3", "D. Choice 4"],
            "correct_answer": "A. Choice 1"
          }},
          {{
            "question_text": "Write another multiple choice question based on the passage.",
            "choices": ["A. Choice 1", "B. Choice 2", "C. Choice 3", "D. Choice 4"],
            "correct_answer": "B. Choice 2"
          }},
          {{
            "question_text": "Write a third multiple choice question based on the passage.",
            "choices": ["A. Choice 1", "B. Choice 2", "C. Choice 3", "D. Choice 4"],
            "correct_answer": "C. Choice 3"
          }}
        ]
      }},
      "listening": {{
        "transcript_description": "Write a transcript representing what is spoken in the audio dialog or lecture.",
        "questions": [
          {{
            "question_text": "Write a multiple choice question based on the listening transcript.",
            "choices": ["A. Choice 1", "B. Choice 2", "C. Choice 3", "D. Choice 4"],
            "correct_answer": "A. Choice 1"
          }},
          {{
            "question_text": "Write another multiple choice question based on the listening transcript.",
            "choices": ["A. Choice 1", "B. Choice 2", "C. Choice 3", "D. Choice 4"],
            "correct_answer": "C. Choice 3"
          }}
        ]
      }},
      "writing": {{
        "question_text": "Describe the main features of the energy production chart or write an essay discussing the advantages and disadvantages of urbanization.",
        "sample_answer": "Provide a high-quality model band 9 essay here."
      }},
      "speaking": {{
        "question_text": "Speaking cue card: Describe a positive change in your life. You should say: what it was, when it happened, and explain why it was positive."
      }}
    }}
    """

  try:
    response = client.chat.completions.create(
      model=get_deepseek_chat_model_flash(),
      messages=[
        {
          "role": "system",
          "content": "You are a professional IELTS and PTE academic test builder. Output only structured JSON matching the requested schema exactly.",
        },
        {"role": "user", "content": prompt},
      ],
      stream=False,
      temperature=0.7,
    )
    content = response.choices[0].message.content
    if not content:
      raise HTTPException(status_code=502, detail="AI returned empty mock test content")

    data = _parse_ai_json(content)

    # 1. Create Mock Test
    mock_test = await MockTests.create(
      title=data.get("title", f"{test_type} Practice Test"),
      test_type=test_type,
      total_duration_minutes=120 if test_type == "IELTS" else 180,
      is_active=True,
    )

    # 2. Create Sections
    sections_data = [
      ("LISTENING", 30),
      ("READING", 60),
      ("WRITING", 60),
      ("SPEAKING", 15),
    ]

    for sec_name, duration in sections_data:
      section = await TestSections.create(
        mock_test=mock_test,
        section_type=sec_name,
        duration_minutes=duration,
        order=1
        if sec_name == "LISTENING"
        else (2 if sec_name == "READING" else (3 if sec_name == "WRITING" else 4)),
      )

      # Populate Questions
      if sec_name == "READING":
        reading_info = data.get("reading", {})
        passage = reading_info.get("passage", "")
        questions = reading_info.get("questions", [])
        for idx, q in enumerate(questions):
          await TestQuestions.create(
            section=section,
            question_type="MCQ",
            question_text=q.get("question_text", ""),
            passage_text=passage
            if idx == 0
            else None,  # only store passage on the first question to avoid duplicate UI display
            options={
              "choices": q.get("choices", []),
              "correct_answer": q.get("correct_answer", ""),
            },
            order_number=idx + 1,
          )
      elif sec_name == "LISTENING":
        listening_info = data.get("listening", {})
        questions = listening_info.get("questions", [])
        for idx, q in enumerate(questions):
          await TestQuestions.create(
            section=section,
            question_type="MCQ",
            question_text=q.get("question_text", ""),
            media_url="/storage/listening_placeholder.mp3",
            options={
              "choices": q.get("choices", []),
              "correct_answer": q.get("correct_answer", ""),
            },
            order_number=idx + 1,
          )
      elif sec_name == "WRITING":
        writing_info = data.get("writing", {})
        await TestQuestions.create(
          section=section,
          question_type="ESSAY",
          question_text=writing_info.get("question_text", "Describe the essay prompt."),
          sample_answer=writing_info.get("sample_answer", ""),
          order_number=1,
        )
      elif sec_name == "SPEAKING":
        speaking_info = data.get("speaking", {})
        await TestQuestions.create(
          section=section,
          question_type="SPEAKING",
          question_text=speaking_info.get(
            "question_text", "Describe the cue card topic."
          ),
          order_number=1,
        )

    return mock_test

  except APIStatusError as exc:
    raise_deepseek_http_exception(exc)

from app.prompts.visual_guide import VISUAL_SPEC_JSON_GUIDE


def build_single_reading_passage_prompt(
  test_type: str,
  difficulty: str,
  passage_number: int,
  question_count: int,
  start_question_number: int,
  topic: str | None = None,
  excluded_subtopics: list[str] | None = None,
) -> str:
  topic_line = f"Broad topic area: {topic}." if topic else "Choose a realistic academic journal/science/history topic."
  avoid_line = (
    f"Avoid repeating these subtopics already used in earlier passages: {', '.join(excluded_subtopics)}."
    if excluded_subtopics
    else ""
  )
  end_q = start_question_number + question_count - 1
  return f"""
Generate Passage {passage_number} for a {test_type} Academic Reading mock test.
Difficulty: {difficulty}.
{topic_line}
{avoid_line}

Return ONLY valid JSON with this exact top-level shape:
{{
  "instructions": "Read Passage {passage_number} carefully and answer Questions {start_question_number}-{end_q}.",
  "passage": {{
    "passage_number": {passage_number},
    "title": "...",
    "topic": "...",
    "passage_text": "700-900 words of academic prose with clear paragraph breaks (Paragraph A, B, C, ...).",
    "questions": [
      {{
        "question_type": "MCQ",
        "question_text": "Question {start_question_number}: ...",
        "choices": ["A. ...", "B. ...", "C. ...", "D. ..."],
        "correct_answer": "A. ...",
        "metadata": {{"question_number": {start_question_number}, "visual_spec": null}}
      }}
    ]
  }}
}}

Rules:
- `passage_text` MUST be between 680 and 920 words (use clear paragraphs labelled A, B, C, D, E, F).
- Create EXACTLY {question_count} questions numbered {start_question_number} through {end_q}.
- Mix at least 3 different IELTS question types in this passage from:
  MCQ, TRUE_FALSE_NOT_GIVEN, MATCHING_HEADINGS, MATCHING_INFORMATION, SENTENCE_COMPLETION, SUMMARY_COMPLETION, SHORT_ANSWER.
- Choice rules by question_type:
  - MCQ: `choices` MUST have exactly 4 strings ("A. ...", "B. ...", "C. ...", "D. ...") and `correct_answer` MUST match one exact choice.
  - TRUE_FALSE_NOT_GIVEN: `choices` MUST be ["TRUE", "FALSE", "NOT GIVEN"] and `correct_answer` MUST be one of them.
  - MATCHING_HEADINGS / MATCHING_INFORMATION: `choices` MUST list the available headings or paragraph labels (e.g. ["Paragraph A", "Paragraph B", "Paragraph C", "Paragraph D"]) and `correct_answer` MUST match one exact choice.
  - SENTENCE_COMPLETION / SUMMARY_COMPLETION / SHORT_ANSWER: `choices` MUST be `null`, and `correct_answer` MUST be a concise word/phrase (1-3 words) taken directly from the passage.
- Optional visual: at most 1 or 2 questions in this passage may include `visual_spec` when a small table/chart clarifies data in the passage.
{VISUAL_SPEC_JSON_GUIDE}
""".strip()


def build_reading_prompt(test_type: str, difficulty: str, topic: str | None = None) -> str:
  topic_line = f"Topic family: {topic}." if topic else "Choose one realistic academic topic family."
  return f"""
Generate the Reading section for a {test_type} Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return only valid JSON with `section_title`, `instructions`, and `passages` (Passage 1 = 13 questions, Passage 2 = 13 questions, Passage 3 = 14 questions; 40 questions total; each passage 700-900 words).
{VISUAL_SPEC_JSON_GUIDE}
""".strip()

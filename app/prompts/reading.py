def build_reading_prompt(test_type: str, difficulty: str, topic: str | None = None) -> str:
  topic_line = f"Topic family: {topic}." if topic else "Choose one realistic academic topic family."
  return f"""
Generate the Reading section for a {test_type} Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return only valid JSON with this exact top-level shape:
{{
  "section_title": "Academic Reading",
  "instructions": "...",
  "passages": [
    {{
      "passage_number": 1,
      "title": "...",
      "topic": "...",
      "passage_text": "700-1000 words. Use paragraph breaks. Do not include questions in the passage.",
      "questions": [
        {{"question_type":"MCQ","question_text":"...","choices":["A. ...","B. ...","C. ...","D. ..."],"correct_answer":"A. ...","metadata":{{}}}}
      ]
    }}
  ]
}}

Rules:
- Create exactly 3 passages: Passage 1, Passage 2, Passage 3.
- Each passage must be 700-1000 words.
- Create at least 7 questions per passage.
- Mix these IELTS question types across the section: MCQ, TRUE_FALSE_NOT_GIVEN, MATCHING_HEADINGS, MATCHING_INFORMATION, SENTENCE_COMPLETION, SUMMARY_COMPLETION, SHORT_ANSWER.
- Every question must be answerable from its own passage only.
- Do not duplicate passage text inside any question.
- For MCQ, choices must contain exactly 4 strings and correct_answer must exactly match one choice.
""".strip()

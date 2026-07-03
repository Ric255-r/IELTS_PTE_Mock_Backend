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
        {{"question_type":"MCQ","question_text":"Questions 1-1: ...","choices":["A. ...","B. ...","C. ...","D. ..."],"correct_answer":"A. ...","metadata":{{"question_number":1,"visual_spec": null}}}}
      ]
    }}
  ]
}}

Rules:
- Create exactly 3 passages: Passage 1, Passage 2, Passage 3.
- Create exactly 40 Reading questions total.
- Passage 1 must contain 13 questions, Passage 2 must contain 13 questions, and Passage 3 must contain 14 questions.
- Number questions sequentially from 1 to 40 in metadata.question_number and in question_text where natural.
- Each passage must be 700-1000 words.
- Mix these IELTS question types across the section: MCQ, TRUE_FALSE_NOT_GIVEN, MATCHING_HEADINGS, MATCHING_INFORMATION, SENTENCE_COMPLETION, SUMMARY_COMPLETION, SHORT_ANSWER.
- Every question must be answerable from its own passage only.
- Do not duplicate passage text inside any question.
- Do not create questions that depend on another passage.
- For MCQ, choices must contain exactly 4 strings and correct_answer must exactly match one choice.
- About 1 in 4 Reading questions may include metadata.visual_spec when a small supporting visual would improve the question.
- Use visual_spec only for factual support, not decoration. Keep most Reading questions text-only.
- visual_spec must be a JSON object with type, title, and structured data/objects. Do not include image URLs or base64.
- Supported visual_spec types: bar_chart, line_chart, pie_chart, table, process_diagram, town_map, floor_plan, before_after_map, timeline, simple_infographic.
""".strip()

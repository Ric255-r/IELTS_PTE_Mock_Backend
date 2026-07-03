def build_speaking_prompt(test_type: str, difficulty: str, topic: str | None = None) -> str:
  topic_line = f"Topic family: {topic}." if topic else "Choose realistic everyday and abstract topics."
  return f"""
Generate the Speaking section for a {test_type} Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return only valid JSON with this exact top-level shape:
{{
  "section_title": "Academic Speaking",
  "instructions": "...",
  "prompts": [
    {{"part_number":1,"prompt_type":"Interview","prompt_text":"...","follow_up_questions":["..."],"preparation_seconds":null,"speaking_seconds":30}},
    {{"part_number":2,"prompt_type":"Cue Card","prompt_text":"Describe ... You should say: ...","follow_up_questions":["..."],"preparation_seconds":60,"speaking_seconds":120}},
    {{"part_number":3,"prompt_type":"Discussion","prompt_text":"...","follow_up_questions":["..."],"preparation_seconds":null,"speaking_seconds":60}}
  ]
}}

Rules:
- Include Part 1, Part 2 Cue Card, and Part 3.
- Part 1 should include several short interview questions.
- Part 2 must be a cue card with bullet-like points in prompt_text.
- Part 3 must contain abstract discussion questions related to Part 2.
""".strip()

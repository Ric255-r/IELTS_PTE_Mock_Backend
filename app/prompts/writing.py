def build_writing_prompt(test_type: str, difficulty: str, topic: str | None = None) -> str:
  topic_line = f"Topic family: {topic}." if topic else "Choose realistic academic and social topics."
  return f"""
Generate the Writing section for a {test_type} Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return only valid JSON with this exact top-level shape:
{{
  "section_title": "Academic Writing",
  "instructions": "...",
  "tasks": [
    {{
      "task_number": 1,
      "task_type": "Chart/Table/Process/Map",
      "prompt_text": "...",
      "visual_description": "Describe the chart/table/process/map data clearly in text for the frontend.",
      "model_answer": "...",
      "word_limit": 150
    }},
    {{
      "task_number": 2,
      "task_type": "Essay",
      "prompt_text": "...",
      "visual_description": null,
      "model_answer": "...",
      "word_limit": 250
    }}
  ]
}}

Rules:
- Create exactly Task 1 and Task 2.
- Task 1 must be one of Chart, Table, Process, or Map.
- Task 2 must be an academic essay prompt.
- Store model answers separately in model_answer, not inside prompt_text.
""".strip()

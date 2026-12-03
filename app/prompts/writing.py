from app.prompts.visual_guide import VISUAL_SPEC_JSON_GUIDE


def build_writing_prompt(test_type: str, difficulty: str, topic: str | None = None) -> str:
  topic_line = f"Topic family: {topic}." if topic else "Choose realistic academic and social topics."
  return f"""
Generate the Writing section for a {test_type} Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return ONLY valid JSON with this exact top-level shape:
{{
  "section_title": "Academic Writing",
  "instructions": "Complete both Writing Task 1 (at least 150 words) and Writing Task 2 (at least 250 words) within 60 minutes.",
  "tasks": [
    {{
      "task_number": 1,
      "task_type": "Bar Chart",
      "prompt_text": "The chart below shows ... Summarise the information by selecting and reporting the main features, and make comparisons where relevant.",
      "visual_description": "Clear textual summary of the exact figures/stages shown in the visual.",
      "visual_spec": {{
        "type": "bar_chart",
        "title": "...",
        "data": {{
          "categories": ["2015", "2020", "2025"],
          "unit": "Percentage (%)",
          "series": [
            {{"name": "Category A", "values": [25, 38, 52]}},
            {{"name": "Category B", "values": [40, 35, 28]}}
          ]
        }}
      }},
      "model_answer": "Full band-8 model response (at least 160 words)...",
      "word_limit": 150
    }},
    {{
      "task_number": 2,
      "task_type": "Essay",
      "prompt_text": "... Give reasons for your answer and include any relevant examples from your own knowledge or experience.",
      "visual_description": null,
      "visual_spec": null,
      "model_answer": "Full band-8 model essay (at least 260 words)...",
      "word_limit": 250
    }}
  ]
}}

Rules:
- Create exactly Task 1 (`word_limit`: 150) and Task 2 (`word_limit`: 250).
- Task 1 MUST include a valid `visual_spec` matching one of the exact schemas below AND a consistent `visual_description`.
- Store `model_answer` separately, never inside `prompt_text`.
{VISUAL_SPEC_JSON_GUIDE}
""".strip()

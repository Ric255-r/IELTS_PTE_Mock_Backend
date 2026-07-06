def build_pte_mock_test_prompt(difficulty: str, topic: str | None, transcript: str) -> str:
  topic_line = f"Topic family: {topic}." if topic else "Choose realistic PTE Academic topics."
  return f"""
Generate a PTE Academic mock test package.
Difficulty: {difficulty}.
{topic_line}

Use this listening transcript for listening-based items and lecture-style prompts. Do not invent audio URLs.
Transcript:
{transcript}

Return only valid JSON with this exact top-level shape:
{{
  "sections": [
    {{
      "section_type": "SPEAKING_WRITING",
      "section_title": "Speaking & Writing",
      "instructions": "...",
      "duration_minutes": 54,
      "questions": []
    }},
    {{
      "section_type": "READING",
      "section_title": "Reading",
      "instructions": "...",
      "duration_minutes": 32,
      "questions": []
    }},
    {{
      "section_type": "LISTENING",
      "section_title": "Listening",
      "instructions": "...",
      "duration_minutes": 45,
      "questions": []
    }}
  ]
}}

Question object shape:
{{
  "question_type": "READ_ALOUD",
  "question_text": "...",
  "response_mode": "audio",
  "choices": null,
  "correct_answer": null,
  "accepted_answers": null,
  "reorder_items": null,
  "correct_order": null,
  "visual_spec": null,
  "model_answer": null,
  "word_limit": null,
  "preparation_seconds": 35,
  "response_seconds": 40,
  "metadata": {{"question_number": 1}}
}}

Rules:
- Create exactly 3 sections in this order: SPEAKING_WRITING, READING, LISTENING.
- Speaking & Writing must include at least: 2 READ_ALOUD, 2 REPEAT_SENTENCE, 1 DESCRIBE_IMAGE, 1 SUMMARIZE_WRITTEN_TEXT, 1 WRITE_ESSAY.
- Reading must include at least: 1 MCQ_SINGLE, 1 MCQ_MULTIPLE, 1 REORDER_PARAGRAPH, 2 READING_FILL_BLANKS, 1 READING_WRITING_FILL_BLANKS.
- Listening must include at least: 1 SUMMARIZE_SPOKEN_TEXT, 1 LISTENING_MCQ_SINGLE, 1 LISTENING_MCQ_MULTIPLE, 1 LISTENING_FILL_BLANKS, 1 HIGHLIGHT_CORRECT_SUMMARY, 1 SELECT_MISSING_WORD, 1 WRITE_FROM_DICTATION.
- Use response_mode audio for READ_ALOUD, REPEAT_SENTENCE, DESCRIBE_IMAGE, RETELL_LECTURE, and ANSWER_SHORT_QUESTION.
- Use response_mode essay for SUMMARIZE_WRITTEN_TEXT, WRITE_ESSAY, and SUMMARIZE_SPOKEN_TEXT.
- Use response_mode single_choice for MCQ_SINGLE, LISTENING_MCQ_SINGLE, HIGHLIGHT_CORRECT_SUMMARY, and SELECT_MISSING_WORD.
- Use response_mode multiple_choice for MCQ_MULTIPLE and LISTENING_MCQ_MULTIPLE.
- Use response_mode text for fill blanks, highlight incorrect words, write from dictation, and answer short question when not audio.
- Use response_mode reorder for REORDER_PARAGRAPH.
- For single_choice, provide choices and correct_answer as one exact choice string.
- For multiple_choice, provide choices and correct_answer as a list of exact choice strings.
- For text items, provide correct_answer and accepted_answers.
- For reorder items, provide reorder_items and correct_order containing the same strings.
- For essay items, provide model_answer and word_limit.
- DESCRIBE_IMAGE must include a structured visual_spec. Prefer bar_chart, line_chart, table, process_diagram, town_map, or timeline.
- visual_spec must be JSON only. Do not include image URLs, base64, or generated image descriptions.
- Number questions sequentially inside each section using metadata.question_number.
""".strip()

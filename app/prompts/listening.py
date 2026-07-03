def build_listening_prompt(
  test_type: str,
  difficulty: str,
  audio_title: str,
  topic: str | None,
  transcript: str,
) -> str:
  return f"""
Generate Listening questions for a {test_type} Academic mock test.
Difficulty: {difficulty}.
Audio title: {audio_title}
Topic: {topic or "general academic English"}
Transcript:
{transcript}

Return only valid JSON with this exact top-level shape:
{{
  "section_title": "Academic Listening",
  "instructions": "...",
  "questions": [
    {{"question_type":"MCQ","question_text":"...","choices":["A. ...","B. ...","C. ...","D. ..."],"correct_answer":"A. ...","metadata":{{"transcript_reference":"..."}}}}
  ]
}}

Rules:
- Create at least 10 questions.
- Questions must be based only on the transcript above.
- Do not create or imply a fake audio URL.
- Mix MCQ, SENTENCE_COMPLETION, SUMMARY_COMPLETION, SHORT_ANSWER, and MATCHING_INFORMATION where appropriate.
- For MCQ, choices must contain exactly 4 strings and correct_answer must exactly match one choice.
""".strip()

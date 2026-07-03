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
  "parts": [
    {{
      "part_number": 1,
      "title": "Part 1 - Social or everyday conversation",
      "context": "Brief context from the transcript used for this part.",
      "questions": [
        {{"question_type":"MCQ","question_text":"Question 1: ...","choices":["A. ...","B. ...","C. ...","D. ..."],"correct_answer":"A. ...","metadata":{{"question_number":1,"part_number":1,"transcript_reference":"..."}}}}
      ]
    }}
  ]
}}

Rules:
- Create exactly 4 Listening parts.
- Create exactly 10 questions per part, exactly 40 Listening questions total.
- Number questions sequentially from 1 to 40 in metadata.question_number and in question_text where natural.
- Part 1 should test everyday/social information, Part 2 should test a public/service monologue, Part 3 should test academic discussion, and Part 4 should test an academic lecture.
- Questions must be based only on the transcript above.
- If the transcript does not explicitly have four labels, divide it logically into four consecutive parts without inventing facts.
- Do not create or imply a fake audio URL.
- Mix MCQ, SENTENCE_COMPLETION, SUMMARY_COMPLETION, SHORT_ANSWER, and MATCHING_INFORMATION where appropriate.
- For MCQ, choices must contain exactly 4 strings and correct_answer must exactly match one choice.
""".strip()

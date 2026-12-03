def build_single_listening_part_prompt(
  test_type: str,
  difficulty: str,
  part_number: int,
  part_title: str,
  part_context: str,
  part_transcript: str,
  start_question_number: int,
) -> str:
  end_q = start_question_number + 9
  part_role = {
    1: "everyday social/transactional conversation",
    2: "public/campus service monologue",
    3: "academic discussion between students/tutor",
    4: "university academic lecture",
  }.get(part_number, "academic listening")
  return f"""
Generate Part {part_number} ({part_role}) questions for a {test_type} Academic Listening mock test.
Difficulty: {difficulty}.
Part Title: {part_title}
Context: {part_context}

Part {part_number} Audio Transcript (questions MUST be answerable ONLY from this transcript):
{part_transcript}

Return ONLY valid JSON with this exact top-level shape:
{{
  "instructions": "Listen to Part {part_number} carefully and answer Questions {start_question_number}-{end_q}.",
  "part": {{
    "part_number": {part_number},
    "title": "{part_title}",
    "context": "{part_context}",
    "questions": [
      {{
        "question_type": "MCQ",
        "question_text": "Question {start_question_number}: ...",
        "choices": ["A. ...", "B. ...", "C. ...", "D. ..."],
        "correct_answer": "A. ...",
        "metadata": {{"question_number": {start_question_number}, "part_number": {part_number}}}
      }}
    ]
  }}
}}

Rules:
- Create EXACTLY 10 questions numbered {start_question_number} to {end_q}.
- Every single question and answer MUST come strictly from the Part {part_number} transcript above (in chronological order of the audio).
- Mix at least 2 question types in this part from: MCQ, SENTENCE_COMPLETION, SUMMARY_COMPLETION, SHORT_ANSWER, MATCHING_INFORMATION.
- For MCQ: `choices` MUST contain exactly 4 strings ("A. ...", "B. ...", "C. ...", "D. ...") and `correct_answer` MUST match one exact choice.
- For MATCHING_INFORMATION: `choices` MUST contain at least 3 options and `correct_answer` MUST match one exact choice.
- For SENTENCE_COMPLETION / SUMMARY_COMPLETION / SHORT_ANSWER: `choices` MUST be `null` and `correct_answer` MUST be 1-3 words/numbers heard directly in the transcript.
""".strip()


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

Return only valid JSON with `section_title`, `instructions`, and 4 `parts` (10 questions each, 40 total).
""".strip()

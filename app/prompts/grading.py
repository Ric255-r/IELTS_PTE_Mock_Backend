def _truncate_reference(text: str | None, max_chars: int = 1200) -> str:
  if not text:
    return ""
  cleaned = text.strip()
  if len(cleaned) <= max_chars:
    return cleaned
  return cleaned[:max_chars].rstrip() + "..."


def build_writing_grading_prompt(
  question_text: str,
  essay_answer: str,
  test_type: str,
  *,
  question_type: str | None = None,
  word_limit: int | None = None,
  visual_description: str | None = None,
  model_answer: str | None = None,
) -> str:
  word_count = len((essay_answer or "").strip().split())
  task_meta_lines = [f"Question Type: {question_type or 'ESSAY'}", f"Actual Word Count: {word_count}"]
  if word_limit:
    task_meta_lines.append(f"Target/Minimum Word Limit: {word_limit}")
  if visual_description:
    task_meta_lines.append(f"Visual Data Context: {_truncate_reference(visual_description, 800)}")
  if model_answer:
    task_meta_lines.append(f"Reference Model Answer (for rubric guidance only): {_truncate_reference(model_answer, 900)}")
  meta_block = "\n".join(task_meta_lines)

  if test_type.upper() == "IELTS":
    return f"""
Evaluate the following IELTS Academic writing response strictly based on official IELTS Writing Band Descriptors.

{meta_block}

Task/Question:
{question_text}

Candidate Response:
{essay_answer}

Evaluation Rules:
- Penalize under-length responses (Task 1 minimum 150 words, Task 2 minimum 250 words) and off-topic or copied prompts under Task Achievement / Task Response.
- Score each criterion between 0.0 and 9.0 in 0.5 increments:
  1. task_response (Task Achievement / Task Response)
  2. coherence_cohesion (Coherence and Cohesion)
  3. lexical_resource (Lexical Resource)
  4. grammatical_accuracy (Grammatical Range and Accuracy)
- Calculate overall_score as the average of the four sub-scores rounded to the nearest half-band (0.0 to 9.0).
- Write all feedback in clear, constructive Indonesian.

Return ONLY a valid JSON object matching this schema:
{{
  "overall_score": 6.5,
  "feedback": "...",
  "breakdown": {{
    "task_response": {{ "score": 6.5, "feedback": "..." }},
    "coherence_cohesion": {{ "score": 6.5, "feedback": "..." }},
    "lexical_resource": {{ "score": 6.5, "feedback": "..." }},
    "grammatical_accuracy": {{ "score": 6.5, "feedback": "..." }}
  }}
}}
""".strip()

  q_upper = (question_type or "").upper()
  pte_specific_rule = ""
  if q_upper == "SUMMARIZE_WRITTEN_TEXT":
    pte_specific_rule = (
      "- IMPORTANT (Summarize Written Text): The response MUST be a SINGLE sentence between 5 and 75 words. "
      "Penalize Form heavily if multiple sentences or outside word bounds.\n"
    )
  elif q_upper == "SUMMARIZE_SPOKEN_TEXT":
    pte_specific_rule = (
      "- IMPORTANT (Summarize Spoken Text): Target length is 50-70 words summarizing the main points.\n"
    )
  else:
    pte_specific_rule = (
      "- IMPORTANT (Write Essay): Standard target length is 200-300 words addressing the prompt.\n"
    )

  return f"""
Evaluate the following PTE Academic writing response strictly based on official PTE Academic scoring guidelines.

{meta_block}

Task/Question:
{question_text}

Candidate Response:
{essay_answer}

Evaluation Rules:
{pte_specific_rule}- Provide sub-scores within these exact maximums:
  1. content (0.0 - 3.0)
  2. form (0.0 - 2.0)
  3. grammar (0.0 - 2.0)
  4. vocabulary (0.0 - 2.0)
  5. spelling (0.0 - 2.0)
  6. written_discourse (0.0 - 2.0)
- Scale overall_score proportionally onto the PTE Academic scale (10 to 90).
- Write all feedback in clear, constructive Indonesian.

Return ONLY a valid JSON object matching this schema:
{{
  "overall_score": 65.0,
  "feedback": "...",
  "breakdown": {{
    "content": {{ "score": 2.5, "feedback": "..." }},
    "form": {{ "score": 2.0, "feedback": "..." }},
    "grammar": {{ "score": 1.5, "feedback": "..." }},
    "vocabulary": {{ "score": 2.0, "feedback": "..." }},
    "spelling": {{ "score": 2.0, "feedback": "..." }},
    "written_discourse": {{ "score": 1.5, "feedback": "..." }}
  }}
}}
""".strip()


def build_speaking_grading_prompt(
  question_text: str,
  transcription: str,
  test_type: str,
  *,
  question_type: str | None = None,
  reference_text: str | None = None,
) -> str:
  ref_block = (
    f"\nReference Audio/Expected Content:\n{_truncate_reference(reference_text, 800)}\n"
    if reference_text
    else ""
  )

  if test_type.upper() == "IELTS":
    return f"""
Evaluate the following IELTS Speaking response transcript based on official IELTS Speaking Band Descriptors.
Note: The response was transcribed via Speech-to-Text; treat minor STT punctuation omissions fairly while assessing spoken fluency, vocabulary, and grammar accurately.

Prompt Type: {question_type or "SPEAKING"}
Task/Question:
{question_text}
{ref_block}
Transcribed Candidate Speech:
{transcription}

Score each criterion from 0.0 to 9.0 (in 0.5 increments):
1. fluency_coherence (Fluency and Coherence)
2. lexical_resource (Lexical Resource)
3. grammatical_accuracy (Grammatical Range and Accuracy)
4. pronunciation (Pronunciation - estimated from intelligibility and STT clarity)

Calculate overall_score as the average of the four sub-scores rounded to the nearest half-band (0.0 to 9.0).
Write all feedback in clear, constructive Indonesian.

Return ONLY a valid JSON object matching this schema:
{{
  "overall_score": 6.5,
  "feedback": "...",
  "breakdown": {{
    "fluency_coherence": {{ "score": 6.5, "feedback": "..." }},
    "lexical_resource": {{ "score": 6.0, "feedback": "..." }},
    "grammatical_accuracy": {{ "score": 7.0, "feedback": "..." }},
    "pronunciation": {{ "score": 6.5, "feedback": "..." }}
  }}
}}
""".strip()

  return f"""
Evaluate the following PTE Academic speaking response transcript based on official PTE Academic speaking guidelines.
Note: The response was transcribed via Speech-to-Text.

Item Type: {question_type or "SPEAKING"}
Task/Question:
{question_text}
{ref_block}
Transcribed Candidate Speech:
{transcription}

Score each criterion from 0.0 to 5.0:
1. oral_fluency (0.0 - 5.0)
2. pronunciation (0.0 - 5.0)
3. content (0.0 - 5.0) - for READ_ALOUD and REPEAT_SENTENCE, compare closely against the prompt/reference text; for DESCRIBE_IMAGE / RETELL_LECTURE, evaluate coverage of key information.

Scale overall_score proportionally onto the PTE Academic scale (10 to 90).
Write all feedback in clear, constructive Indonesian.

Return ONLY a valid JSON object matching this schema:
{{
  "overall_score": 58.0,
  "feedback": "...",
  "breakdown": {{
    "oral_fluency": {{ "score": 4.0, "feedback": "..." }},
    "pronunciation": {{ "score": 3.5, "feedback": "..." }},
    "content": {{ "score": 4.0, "feedback": "..." }}
  }}
}}
""".strip()

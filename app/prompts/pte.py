from app.prompts.visual_guide import VISUAL_SPEC_JSON_GUIDE

JSON_SAFETY_RULE = (
  "\nJSON safety rules:\n"
  "- Escape all line breaks inside strings as \\n.\n"
  "- NEVER use unescaped double quotes (\") inside `question_text`, `audio_script`, or `model_answer`; use single quotes (') instead if quoting speech or terms.\n"
  "- Ensure the JSON object is complete and properly closed."
)


def build_pte_section_prompt(
  section_type: str,
  difficulty: str,
  topic: str | None = None,
) -> str:
  topic_line = (
    f"Academic topic theme: {topic}."
    if topic
    else "Use varied, realistic PTE Academic university/science/society topics."
  )

  if section_type == "SPEAKING_WRITING":
    return f"""
Generate ONLY the `SPEAKING_WRITING` section for a PTE Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return ONLY valid JSON with this exact top-level shape:
{{
  "section_type": "SPEAKING_WRITING",
  "section_title": "Speaking & Writing",
  "instructions": "Complete all Speaking and Writing tasks within the allotted section time.",
  "duration_minutes": 54,
  "questions": [
    {{
      "question_type": "READ_ALOUD",
      "question_text": "Read the text aloud as naturally and clearly as possible:\\n\\n...",
      "response_mode": "audio",
      "audio_script": null,
      "choices": null,
      "correct_answer": null,
      "accepted_answers": null,
      "reorder_items": null,
      "correct_order": null,
      "visual_spec": null,
      "model_answer": "Exact reading passage text...",
      "word_limit": null,
      "preparation_seconds": 35,
      "response_seconds": 40,
      "metadata": {{"question_number": 1}}
    }}
  ]
}}

Rules for `SPEAKING_WRITING` (create 7 items in this order):
1. 2 items of `READ_ALOUD` (`response_mode`: `"audio"`, `preparation_seconds`: 35, `response_seconds`: 40): `question_text` contains a 45-65 word academic paragraph to read aloud; `model_answer` contains that exact paragraph.
2. 2 items of `REPEAT_SENTENCE` (`response_mode`: `"audio"`, `preparation_seconds`: 3, `response_seconds`: 15):
   - `audio_script` MUST contain the exact spoken sentence (9-15 words) that TTS will play!
   - `question_text` MUST ONLY be `"Listen to the recording and repeat the sentence exactly as you hear it."` (DO NOT reveal `audio_script` inside `question_text`!).
   - `model_answer` MUST equal `audio_script`.
3. 1 item of `DESCRIBE_IMAGE` (`response_mode`: `"audio"`, `preparation_seconds`: 25, `response_seconds`: 40):
   - MUST include a valid structured `visual_spec` (prefer `bar_chart`, `line_chart`, `pie_chart`, `table`, or `process_diagram`).
   - `question_text`: `"Look at the chart/diagram below. In 25 seconds, please speak into the microphone and describe in detail what the image is showing."`
   - `model_answer`: key points describing the visual data.
4. 1 item of `SUMMARIZE_WRITTEN_TEXT` (`response_mode`: `"essay"`, `word_limit`: 75):
   - `question_text` contains a 180-250 word academic passage followed by instructions to summarize it in ONE single sentence (5-75 words).
   - `model_answer` contains a single-sentence summary (25-50 words).
5. 1 item of `WRITE_ESSAY` (`response_mode`: `"essay"`, `word_limit`: 250):
   - `question_text` contains an argumentative PTE essay prompt (200-300 words).
   - `model_answer` contains a high-scoring 220-260 word essay.

{VISUAL_SPEC_JSON_GUIDE}
{JSON_SAFETY_RULE}
""".strip()

  if section_type == "READING":
    return f"""
Generate ONLY the `READING` section for a PTE Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return ONLY valid JSON with this exact top-level shape:
{{
  "section_type": "READING",
  "section_title": "Reading",
  "instructions": "Read each text carefully and answer all Reading items within 32 minutes.",
  "duration_minutes": 32,
  "questions": [
    {{
      "question_type": "MCQ_SINGLE",
      "question_text": "Passage (90-140 words)...\\n\\nQuestion: ...",
      "response_mode": "single_choice",
      "audio_script": null,
      "choices": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "correct_answer": "A. ...",
      "accepted_answers": null,
      "reorder_items": null,
      "correct_order": null,
      "visual_spec": null,
      "model_answer": null,
      "word_limit": null,
      "preparation_seconds": null,
      "response_seconds": null,
      "metadata": {{"question_number": 1}}
    }}
  ]
}}

Rules for `READING` (create 6 items):
1. 1 `MCQ_SINGLE` (`response_mode`: `"single_choice"`): 90-140 word passage + question in `question_text`, 4 `choices`, `correct_answer` matching one exact choice.
2. 1 `MCQ_MULTIPLE` (`response_mode`: `"multiple_choice"`): 100-150 word passage + question in `question_text`, 5 `choices`, `correct_answer` as a list of 2 or 3 exact choices.
3. 1 `REORDER_PARAGRAPH` (`response_mode`: `"reorder"`): `question_text`: `"Restore the original order of the paragraph sentences below."`, `reorder_items` containing 4 or 5 shuffled sentences, and `correct_order` containing the exact same strings in logical order.
4. 2 `READING_FILL_BLANKS` (`response_mode`: `"text"`): 80-120 word passage in `question_text` with 3 numbered blanks `(1) ____`, `(2) ____`, `(3) ____` and a word bank in the text; set `correct_answer` as a list of the exact missing words in order, e.g. `["word1", "word2", "word3"]` (and instruct user to separate answers with ` | ` or `, `).
5. 1 `READING_WRITING_FILL_BLANKS` (`response_mode`: `"single_choice"` or `"text"`): short academic text with missing collocation/grammar words.
{JSON_SAFETY_RULE}
""".strip()

  return f"""
Generate ONLY the `LISTENING` section for a PTE Academic mock test.
Difficulty: {difficulty}.
{topic_line}

Return ONLY valid JSON with this exact top-level shape:
{{
  "section_type": "LISTENING",
  "section_title": "Listening",
  "instructions": "Listen carefully to each audio recording (plays once) and answer each item.",
  "duration_minutes": 45,
  "questions": [
    {{
      "question_type": "SUMMARIZE_SPOKEN_TEXT",
      "question_text": "You will hear a short lecture. Write a summary for a fellow student who was not present (50-70 words).",
      "response_mode": "essay",
      "audio_script": "60-100 word spoken academic mini-lecture transcript that TTS will synthesize...",
      "choices": null,
      "correct_answer": null,
      "accepted_answers": null,
      "reorder_items": null,
      "correct_order": null,
      "visual_spec": null,
      "model_answer": "55-word model summary of the lecture...",
      "word_limit": 70,
      "preparation_seconds": null,
      "response_seconds": null,
      "metadata": {{"question_number": 1}}
    }}
  ]
}}

Rules for `LISTENING` (create 7 items — EVERY item MUST have its own original `audio_script` for TTS!):
1. 1 `SUMMARIZE_SPOKEN_TEXT` (`response_mode`: `"essay"`, `word_limit`: 70): `audio_script` = 70-110 word academic lecture; `model_answer` = 50-70 word summary; DO NOT put `audio_script` inside `question_text`.
2. 1 `LISTENING_MCQ_MULTIPLE` (`response_mode`: `"multiple_choice"`): `audio_script` = 60-90 word talk; `question_text` = question only; 5 `choices`, `correct_answer` = list of 2 exact choices.
3. 1 `LISTENING_FILL_BLANKS` (`response_mode`: `"text"`): `audio_script` = complete 50-80 word spoken paragraph WITH all words present; `question_text` = the same paragraph with 2 or 3 words replaced by `(1) ____`, `(2) ____` (instruct candidate to separate multiple blanks with `, `); `correct_answer` = list of the missing words in order.
4. 1 `HIGHLIGHT_CORRECT_SUMMARY` (`response_mode`: `"single_choice"`): `audio_script` = 60-90 word lecture; 4 summary paragraphs in `choices`; `correct_answer` = exact matching summary choice.
5. 1 `LISTENING_MCQ_SINGLE` (`response_mode`: `"single_choice"`): `audio_script` = 50-80 word talk; `question_text` = question only; 4 `choices`; `correct_answer` = exact matching choice.
6. 1 `SELECT_MISSING_WORD` (`response_mode`: `"single_choice"`): `audio_script` = 40-60 word spoken passage ending right before the final word/phrase (e.g. ending with `"...which ultimately led to"` without saying the final word); `question_text` = `"Listen to the recording. At the end of the recording the last word or group of words has been omitted. Select the most appropriate option to complete the recording."`; 4 `choices`; `correct_answer` = exact matching choice.
7. 1 `WRITE_FROM_DICTATION` (`response_mode`: `"text"`):
   - `audio_script` MUST be ONE clear academic sentence of 9 to 15 words (e.g. `"Undergraduate students must submit their laboratory reports before Friday afternoon."`).
   - `correct_answer` MUST be the EXACT same sentence as `audio_script`!
   - `question_text` MUST ONLY be `"Listen to the recording and type the sentence exactly as you hear it."` (NEVER include the dictation sentence in `question_text`!).
{JSON_SAFETY_RULE}
""".strip()


def build_pte_mock_test_prompt(
  difficulty: str, topic: str | None, transcript: str
) -> str:
  topic_line = (
    f"Topic family: {topic}." if topic else "Choose realistic PTE Academic topics."
  )
  return f"""
Generate a PTE Academic mock test package ({difficulty}). {topic_line}
Reference transcript:
{transcript}
Return valid JSON with `sections`: SPEAKING_WRITING, READING, LISTENING.
{VISUAL_SPEC_JSON_GUIDE}
{JSON_SAFETY_RULE}
""".strip()

from app.prompts.visual_guide import VISUAL_SPEC_JSON_GUIDE

PTE_SECTION_BATCH_COUNTS: dict[str, int] = {
  "SPEAKING_WRITING": 3,
  "READING": 3,
  "LISTENING": 3,
}

_COMPACT_JSON_RULE = (
  "Keep JSON compact: OMIT any optional keys whose value would be null "
  "(do NOT include null fields like reorder_items: null, visual_spec: null, etc.). "
  'Every item in `questions` MUST use exact keys `"question_type"` (NOT `"type"`), '
  '`"question_text"`, and `"response_mode"`. '
  'Return ONLY valid JSON with shape {"questions": [...]}'
)


def build_pte_batch_prompt(
  section_type: str,
  batch_index: int,
  difficulty: str,
  topic: str | None = None,
) -> str:
  topic_line = (
    f"Academic topic theme: {topic}."
    if topic
    else "Use varied, realistic PTE Academic university/science/society topics."
  )

  if section_type == "SPEAKING_WRITING":
    if batch_index == 1:
      return f"""
Generate PTE Academic SPEAKING_WRITING batch 1 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 `READ_ALOUD` items:
- Each item: {{"question_type":"READ_ALOUD","question_text":"Read the text aloud clearly:\\n\\n<45-60 word academic paragraph>","response_mode":"audio","model_answer":"<same paragraph>","preparation_seconds":35,"response_seconds":40}}
""".strip()

    if batch_index == 2:
      return f"""
Generate PTE Academic SPEAKING_WRITING batch 2 (3 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 3 items:
1-2. 2 items of `REPEAT_SENTENCE`:
   - `response_mode`: "audio", `preparation_seconds`: 3, `response_seconds`: 15
   - `audio_script`: exact spoken sentence (9-14 words)
   - `question_text`: "Listen to the recording and repeat the sentence exactly as you hear it." (NEVER include audio_script here)
   - `model_answer`: same as `audio_script`
3. 1 item of `DESCRIBE_IMAGE`:
   - `response_mode`: "audio", `preparation_seconds`: 25, `response_seconds`: 40
   - `question_text`: "Look at the chart below and describe its key features in detail."
   - `visual_spec`: valid structured JSON matching one of the schemas below (prefer bar_chart, line_chart, pie_chart, or table)
   - `model_answer`: 2-3 concise sentences describing the data.

{VISUAL_SPEC_JSON_GUIDE}
""".strip()

    return f"""
Generate PTE Academic SPEAKING_WRITING batch 3 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 writing items:
1. `SUMMARIZE_WRITTEN_TEXT`:
   - `response_mode`: "essay", `word_limit`: 75
   - `question_text`: 130-180 word academic passage + instruction to summarize in ONE single sentence (5-75 words)
   - `model_answer`: one single sentence (25-45 words)
2. `WRITE_ESSAY`:
   - `response_mode`: "essay", `word_limit`: 250
   - `question_text`: argumentative PTE essay prompt (200-300 words)
   - `model_answer`: concise band-high model essay (150-200 words)
""".strip()

  if section_type == "READING":
    if batch_index == 1:
      return f"""
Generate PTE Academic READING batch 1 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 items:
1. `MCQ_SINGLE`:
   - `response_mode`: "single_choice"
   - `question_text`: 80-110 word passage + single-choice question
   - `choices`: 4 concise options ("A. ...", "B. ...", "C. ...", "D. ...")
   - `correct_answer`: exact matching choice string
2. `MCQ_MULTIPLE`:
   - `response_mode`: "multiple_choice"
   - `question_text`: 80-110 word passage + multiple-choice question
   - `choices`: 4 or 5 concise options
   - `correct_answer`: list of 2 exact matching choices
""".strip()

    if batch_index == 2:
      return f"""
Generate PTE Academic READING batch 2 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 items:
1. `REORDER_PARAGRAPH`:
   - `response_mode`: "reorder"
   - `question_text`: "Restore the original order of the paragraph sentences below."
   - `reorder_items`: 4 shuffled coherent academic sentences
   - `correct_order`: the exact same 4 strings in logical order
2. `READING_FILL_BLANKS`:
   - `response_mode`: "text"
   - `question_text`: 65-95 word passage with 3 blanks `(1) ____`, `(2) ____`, `(3) ____` + a 5-word bank (instruct user to separate answers with `, `)
   - `correct_answer`: list of the 3 exact missing words in order
""".strip()

    return f"""
Generate PTE Academic READING batch 3 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 items:
1. `READING_FILL_BLANKS`:
   - `response_mode`: "text"
   - `question_text`: 65-95 word passage on a new topic with 2 or 3 blanks `(1) ____`, `(2) ____` + word bank
   - `correct_answer`: list of the exact missing words in order
2. `READING_WRITING_FILL_BLANKS`:
   - `response_mode`: "single_choice"
   - `question_text`: 55-80 word academic paragraph with one key collocation blank `____`
   - `choices`: 4 word options
   - `correct_answer`: exact matching choice string
""".strip()

  # LISTENING
  if batch_index == 1:
    return f"""
Generate PTE Academic LISTENING batch 1 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 items (each MUST have its own `audio_script`):
1. `SUMMARIZE_SPOKEN_TEXT`:
   - `response_mode`: "essay", `word_limit`: 70
   - `audio_script`: 65-95 word spoken academic mini-lecture
   - `question_text`: "Listen to the lecture and write a summary in 50-70 words."
   - `model_answer`: 50-65 word summary
2. `LISTENING_MCQ_MULTIPLE`:
   - `response_mode`: "multiple_choice"
   - `audio_script`: 55-80 word spoken talk
   - `question_text`: question only (do not reveal audio_script)
   - `choices`: 4 or 5 concise options
   - `correct_answer`: list of 2 exact matching choices
""".strip()

  if batch_index == 2:
    return f"""
Generate PTE Academic LISTENING batch 2 (3 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 3 items (each MUST have its own `audio_script`):
1. `LISTENING_FILL_BLANKS`:
   - `response_mode`: "text"
   - `audio_script`: complete 45-65 word spoken paragraph WITH all words present
   - `question_text`: same paragraph with 2 words replaced by `(1) ____` and `(2) ____` (separate answers with `, `)
   - `correct_answer`: list of the 2 exact missing words in order
2. `HIGHLIGHT_CORRECT_SUMMARY`:
   - `response_mode`: "single_choice"
   - `audio_script`: 55-75 word spoken lecture
   - `question_text`: "Listen to the recording and select the paragraph that best summarizes it."
   - `choices`: 4 concise summary sentences
   - `correct_answer`: exact matching choice string
3. `LISTENING_MCQ_SINGLE`:
   - `response_mode`: "single_choice"
   - `audio_script`: 45-65 word spoken talk
   - `question_text`: question only
   - `choices`: 4 concise options
   - `correct_answer`: exact matching choice string
""".strip()

  return f"""
Generate PTE Academic LISTENING batch 3 (2 items). Difficulty: {difficulty}. {topic_line}
{_COMPACT_JSON_RULE}.

Create EXACTLY 2 items (each MUST have its own `audio_script`):
1. `SELECT_MISSING_WORD`:
   - `response_mode`: "single_choice"
   - `audio_script`: 35-55 word spoken passage stopping right before the final word
   - `question_text`: "Select the most appropriate option to complete the omitted final word of the recording."
   - `choices`: 4 single-word or short-phrase options
   - `correct_answer`: exact matching choice string
2. `WRITE_FROM_DICTATION`:
   - `response_mode`: "text"
   - `audio_script`: ONE clear academic sentence of 9-14 words
   - `correct_answer`: exact same sentence as `audio_script`
   - `question_text`: "Listen to the recording and type the sentence exactly as you hear it."
""".strip()


def build_pte_section_prompt(
  section_type: str,
  difficulty: str,
  topic: str | None = None,
) -> str:
  return build_pte_batch_prompt(section_type, 1, difficulty, topic)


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
""".strip()

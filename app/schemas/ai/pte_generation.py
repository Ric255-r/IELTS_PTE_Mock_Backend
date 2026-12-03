from enum import Enum
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.ai.visual import VisualSpec, VisualSpecDict

_CHOICE_PREFIX_RE = re.compile(r"^\s*([a-zA-Z])\s*[\.\)\-:]\s*(.+)$")


def _match_pte_choice(answer: str, choices: list[str]) -> str | None:
  cleaned = " ".join(str(answer or "").strip().split())
  if cleaned in choices:
    return cleaned
  lower_cleaned = cleaned.lower()
  for choice in choices:
    if " ".join(choice.strip().split()).lower() == lower_cleaned:
      return choice
    match = _CHOICE_PREFIX_RE.match(choice)
    if match:
      letter, body = match.group(1).lower(), " ".join(match.group(2).strip().split()).lower()
      if lower_cleaned == letter or lower_cleaned == body:
        return choice
  return None


class PTEQuestionType(str, Enum):
  READ_ALOUD = "READ_ALOUD"
  REPEAT_SENTENCE = "REPEAT_SENTENCE"
  DESCRIBE_IMAGE = "DESCRIBE_IMAGE"
  RETELL_LECTURE = "RETELL_LECTURE"
  ANSWER_SHORT_QUESTION = "ANSWER_SHORT_QUESTION"
  SUMMARIZE_WRITTEN_TEXT = "SUMMARIZE_WRITTEN_TEXT"
  WRITE_ESSAY = "WRITE_ESSAY"
  MCQ_SINGLE = "MCQ_SINGLE"
  MCQ_MULTIPLE = "MCQ_MULTIPLE"
  REORDER_PARAGRAPH = "REORDER_PARAGRAPH"
  READING_FILL_BLANKS = "READING_FILL_BLANKS"
  READING_WRITING_FILL_BLANKS = "READING_WRITING_FILL_BLANKS"
  SUMMARIZE_SPOKEN_TEXT = "SUMMARIZE_SPOKEN_TEXT"
  LISTENING_MCQ_SINGLE = "LISTENING_MCQ_SINGLE"
  LISTENING_MCQ_MULTIPLE = "LISTENING_MCQ_MULTIPLE"
  LISTENING_FILL_BLANKS = "LISTENING_FILL_BLANKS"
  HIGHLIGHT_CORRECT_SUMMARY = "HIGHLIGHT_CORRECT_SUMMARY"
  SELECT_MISSING_WORD = "SELECT_MISSING_WORD"
  HIGHLIGHT_INCORRECT_WORDS = "HIGHLIGHT_INCORRECT_WORDS"
  WRITE_FROM_DICTATION = "WRITE_FROM_DICTATION"


PTE_LISTENING_QUESTION_TYPES = {
  PTEQuestionType.SUMMARIZE_SPOKEN_TEXT,
  PTEQuestionType.LISTENING_MCQ_SINGLE,
  PTEQuestionType.LISTENING_MCQ_MULTIPLE,
  PTEQuestionType.LISTENING_FILL_BLANKS,
  PTEQuestionType.HIGHLIGHT_CORRECT_SUMMARY,
  PTEQuestionType.SELECT_MISSING_WORD,
  PTEQuestionType.HIGHLIGHT_INCORRECT_WORDS,
  PTEQuestionType.WRITE_FROM_DICTATION,
}

PTE_AUDIO_PROMPT_SPEAKING_TYPES = {
  PTEQuestionType.REPEAT_SENTENCE,
  PTEQuestionType.RETELL_LECTURE,
  PTEQuestionType.ANSWER_SHORT_QUESTION,
}

ResponseMode = Literal["text", "single_choice", "multiple_choice", "reorder", "audio", "essay"]
SectionType = Literal["SPEAKING_WRITING", "READING", "LISTENING"]


class PTEQuestionPayload(BaseModel):
  question_type: PTEQuestionType
  question_text: str = Field(min_length=8)
  response_mode: ResponseMode
  audio_script: str | None = None
  choices: list[str] | None = None
  correct_answer: str | list[str] | None = None
  accepted_answers: list[str] | None = None
  reorder_items: list[str] | None = None
  correct_order: list[str] | None = None
  visual_spec: VisualSpecDict | None = None
  model_answer: str | None = None
  word_limit: int | None = Field(default=None, ge=1, le=600)
  preparation_seconds: int | None = Field(default=None, ge=0, le=120)
  response_seconds: int | None = Field(default=None, ge=5, le=600)
  metadata: dict[str, Any] = Field(default_factory=dict)

  @model_validator(mode="before")
  @classmethod
  def normalize_llm_field_aliases(cls, data: Any) -> Any:
    if not isinstance(data, dict):
      return data
    normalized = dict(data)
    if "question_type" not in normalized:
      for alias in ("type", "item_type", "task_type"):
        if normalized.get(alias):
          normalized["question_type"] = normalized[alias]
          break
    if "question_text" not in normalized:
      for alias in ("question", "prompt", "prompt_text", "text"):
        if normalized.get(alias):
          normalized["question_text"] = normalized[alias]
          break
    if "choices" not in normalized and isinstance(normalized.get("options"), list):
      normalized["choices"] = normalized["options"]
    if "correct_answer" not in normalized:
      for alias in ("answer", "correct_answers", "answer_key"):
        if normalized.get(alias) is not None:
          normalized["correct_answer"] = normalized[alias]
          break
    if "audio_script" not in normalized:
      for alias in ("transcript", "script", "spoken_text", "audio_transcript"):
        if normalized.get(alias):
          normalized["audio_script"] = normalized[alias]
          break
    if "response_mode" not in normalized and normalized.get("question_type"):
      qt = str(normalized["question_type"]).upper()
      if qt in {"READ_ALOUD", "REPEAT_SENTENCE", "DESCRIBE_IMAGE", "RETELL_LECTURE", "ANSWER_SHORT_QUESTION"}:
        normalized["response_mode"] = "audio"
      elif qt in {"SUMMARIZE_WRITTEN_TEXT", "WRITE_ESSAY", "SUMMARIZE_SPOKEN_TEXT"}:
        normalized["response_mode"] = "essay"
      elif qt in {"MCQ_MULTIPLE", "LISTENING_MCQ_MULTIPLE"}:
        normalized["response_mode"] = "multiple_choice"
      elif qt == "REORDER_PARAGRAPH":
        normalized["response_mode"] = "reorder"
      elif qt in {"MCQ_SINGLE", "LISTENING_MCQ_SINGLE", "HIGHLIGHT_CORRECT_SUMMARY", "SELECT_MISSING_WORD"}:
        normalized["response_mode"] = "single_choice"
      else:
        normalized["response_mode"] = "single_choice" if normalized.get("choices") else "text"
    return normalized

  @model_validator(mode="after")
  def validate_response_contract(self):
    # 1. Dictation synchronization: audio_script and correct_answer MUST be identical
    if self.question_type == PTEQuestionType.WRITE_FROM_DICTATION:
      script = (self.audio_script or "").strip()
      ans_str = self.correct_answer.strip() if isinstance(self.correct_answer, str) else ""
      resolved_sentence = script or ans_str
      if not resolved_sentence or len(resolved_sentence.split()) < 4:
        raise ValueError("WRITE_FROM_DICTATION requires a valid dictation sentence in audio_script/correct_answer")
      self.audio_script = resolved_sentence
      self.correct_answer = resolved_sentence
      # Prevent leaking the dictation sentence directly inside question_text
      if resolved_sentence.lower() in self.question_text.lower():
        self.question_text = "Listen to the recording and type the sentence exactly as you hear it."

    # 2. Repeat Sentence / Retell Lecture / Answer Short Question audio prompt normalization
    if self.question_type == PTEQuestionType.REPEAT_SENTENCE:
      script = (self.audio_script or "").strip()
      if not script and len(self.question_text.split()) >= 5 and "repeat" not in self.question_text.lower():
        script = self.question_text.strip()
        self.question_text = "Listen to the recording and repeat the sentence exactly as you hear it."
      if not script or len(script.split()) < 4:
        raise ValueError("REPEAT_SENTENCE requires audio_script containing the spoken sentence")
      self.audio_script = script
      if script.lower() in self.question_text.lower():
        self.question_text = "Listen to the recording and repeat the sentence exactly as you hear it."
      if not self.model_answer:
        self.model_answer = script

    if self.question_type == PTEQuestionType.RETELL_LECTURE:
      script = (self.audio_script or "").strip()
      if not script or len(script.split()) < 25:
        raise ValueError("RETELL_LECTURE requires audio_script lecture transcript (at least 25 words)")
      self.audio_script = script

    if self.question_type in PTE_LISTENING_QUESTION_TYPES:
      if not (self.audio_script or "").strip():
        raise ValueError(f"{self.question_type.value} requires a non-empty audio_script")
      self.audio_script = self.audio_script.strip()

    # 3. Choice & response mode contracts
    if self.response_mode == "single_choice":
      if not self.choices or len(self.choices) < 2:
        raise ValueError("single_choice questions require at least 2 choices")
      ans_str = (
        self.correct_answer[0]
        if isinstance(self.correct_answer, list) and len(self.correct_answer) == 1
        else self.correct_answer
      )
      if not isinstance(ans_str, str):
        raise ValueError("single_choice correct_answer must be a string")
      matched = _match_pte_choice(ans_str, self.choices)
      if not matched:
        raise ValueError("single_choice correct_answer must match one choice")
      self.correct_answer = matched

    if self.response_mode == "multiple_choice":
      if not self.choices or len(self.choices) < 3:
        raise ValueError("multiple_choice questions require at least 3 choices")
      if not isinstance(self.correct_answer, list) or not self.correct_answer:
        raise ValueError("multiple_choice correct_answer must be a non-empty list")
      matched_list: list[str] = []
      for item in self.correct_answer:
        matched = _match_pte_choice(str(item), self.choices)
        if not matched:
          raise ValueError("multiple_choice correct_answer items must match choices")
        if matched not in matched_list:
          matched_list.append(matched)
      self.correct_answer = matched_list

    if self.response_mode == "reorder":
      if not self.reorder_items or len(self.reorder_items) < 3:
        raise ValueError("reorder questions require at least 3 reorder_items")
      if not self.correct_order or sorted(self.correct_order) != sorted(self.reorder_items):
        raise ValueError("correct_order must contain the same items as reorder_items")

    if self.response_mode in {"text", "essay"}:
      answer_values: list[str] = []
      if isinstance(self.correct_answer, str):
        answer_values.append(self.correct_answer)
      elif isinstance(self.correct_answer, list):
        answer_values.extend(str(v) for v in self.correct_answer)
      if self.accepted_answers:
        answer_values.extend(self.accepted_answers)
      if self.response_mode == "text" and not any(value.strip() for value in answer_values):
        raise ValueError("text objective questions require correct_answer or accepted_answers")
      if self.response_mode == "essay" and not self.model_answer:
        raise ValueError("essay questions require model_answer")

    if self.response_mode == "audio":
      if not self.response_seconds:
        self.response_seconds = 40

    # 4. VisualSpec enforcement (mandatory for DESCRIBE_IMAGE, optional otherwise)
    if self.question_type == PTEQuestionType.DESCRIBE_IMAGE:
      if not isinstance(self.visual_spec, dict):
        raise ValueError("DESCRIBE_IMAGE must include a structured visual_spec")
      self.visual_spec = VisualSpec.model_validate(self.visual_spec).model_dump()
    elif isinstance(self.visual_spec, dict):
      try:
        self.visual_spec = VisualSpec.model_validate(self.visual_spec).model_dump()
      except Exception:
        self.visual_spec = None

    return self


class PTEQuestionBatchAIResponse(BaseModel):
  instructions: str | None = None
  questions: list[PTEQuestionPayload] = Field(min_length=1)


class PTESectionPayload(BaseModel):
  section_type: SectionType
  section_title: str = Field(min_length=4)
  instructions: str = Field(min_length=10)
  duration_minutes: int = Field(ge=1, le=90)
  questions: list[PTEQuestionPayload] = Field(min_length=1)

  @model_validator(mode="after")
  def validate_section_minimum_items(self):
    count = len(self.questions)
    if self.section_type == "SPEAKING_WRITING" and count < 7:
      raise ValueError(f"PTE Speaking & Writing must contain at least 7 items, got {count}")
    if self.section_type == "READING" and count < 6:
      raise ValueError(f"PTE Reading must contain at least 6 items, got {count}")
    if self.section_type == "LISTENING" and count < 7:
      raise ValueError(f"PTE Listening must contain at least 7 items, got {count}")
    return self


class PTEMockTestAIResponse(BaseModel):
  sections: list[PTESectionPayload] = Field(min_length=3, max_length=3)

  @model_validator(mode="after")
  def validate_pte_sections(self):
    section_types = [section.section_type for section in self.sections]
    if section_types != ["SPEAKING_WRITING", "READING", "LISTENING"]:
      raise ValueError("PTE response must contain SPEAKING_WRITING, READING, and LISTENING in order")
    return self

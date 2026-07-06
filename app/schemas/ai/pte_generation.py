from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.ai.visual import VisualSpecDict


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


ResponseMode = Literal["text", "single_choice", "multiple_choice", "reorder", "audio", "essay"]
SectionType = Literal["SPEAKING_WRITING", "READING", "LISTENING"]


class PTEQuestionPayload(BaseModel):
  question_type: PTEQuestionType
  question_text: str = Field(min_length=8)
  response_mode: ResponseMode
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

  @model_validator(mode="after")
  def validate_response_contract(self):
    if self.response_mode == "single_choice":
      if not self.choices or len(self.choices) < 2:
        raise ValueError("single_choice questions require at least 2 choices")
      if not isinstance(self.correct_answer, str) or self.correct_answer not in self.choices:
        raise ValueError("single_choice correct_answer must match one choice")

    if self.response_mode == "multiple_choice":
      if not self.choices or len(self.choices) < 3:
        raise ValueError("multiple_choice questions require at least 3 choices")
      if not isinstance(self.correct_answer, list) or not self.correct_answer:
        raise ValueError("multiple_choice correct_answer must be a non-empty list")
      invalid = [answer for answer in self.correct_answer if answer not in self.choices]
      if invalid:
        raise ValueError("multiple_choice correct_answer items must match choices")

    if self.response_mode == "reorder":
      if not self.reorder_items or len(self.reorder_items) < 3:
        raise ValueError("reorder questions require at least 3 reorder_items")
      if not self.correct_order or sorted(self.correct_order) != sorted(self.reorder_items):
        raise ValueError("correct_order must contain the same items as reorder_items")

    if self.response_mode in {"text", "essay"}:
      answer_values = []
      if isinstance(self.correct_answer, str):
        answer_values.append(self.correct_answer)
      if self.accepted_answers:
        answer_values.extend(self.accepted_answers)
      if self.response_mode == "text" and not any(value.strip() for value in answer_values):
        raise ValueError("text objective questions require correct_answer or accepted_answers")
      if self.response_mode == "essay" and not self.model_answer:
        raise ValueError("essay questions require model_answer")

    if self.response_mode == "audio" and not self.response_seconds:
      raise ValueError("audio questions require response_seconds")

    return self


class PTESectionPayload(BaseModel):
  section_type: SectionType
  section_title: str = Field(min_length=4)
  instructions: str = Field(min_length=10)
  duration_minutes: int = Field(ge=1, le=90)
  questions: list[PTEQuestionPayload] = Field(min_length=1)


class PTEMockTestAIResponse(BaseModel):
  sections: list[PTESectionPayload] = Field(min_length=3, max_length=3)

  @model_validator(mode="after")
  def validate_pte_sections(self):
    section_types = [section.section_type for section in self.sections]
    if section_types != ["SPEAKING_WRITING", "READING", "LISTENING"]:
      raise ValueError("PTE response must contain SPEAKING_WRITING, READING, and LISTENING in order")

    counts = {section.section_type: len(section.questions) for section in self.sections}
    if counts["SPEAKING_WRITING"] < 7:
      raise ValueError("PTE Speaking & Writing must contain at least 7 items")
    if counts["READING"] < 6:
      raise ValueError("PTE Reading must contain at least 6 items")
    if counts["LISTENING"] < 7:
      raise ValueError("PTE Listening must contain at least 7 items")
    return self

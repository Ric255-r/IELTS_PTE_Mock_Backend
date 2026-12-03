from enum import Enum
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.ai.visual import VisualSpec, VisualSpecDict

_CHOICE_PREFIX_RE = re.compile(r"^\s*([a-zA-Z])\s*[\.\)\-:]\s*(.+)$")


def _resolve_choice_match(answer: str, choices: list[str]) -> str | None:
  cleaned = " ".join(answer.strip().split())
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


class QuestionType(str, Enum):
  MCQ = "MCQ"
  TRUE_FALSE_NOT_GIVEN = "TRUE_FALSE_NOT_GIVEN"
  MATCHING_HEADINGS = "MATCHING_HEADINGS"
  MATCHING_INFORMATION = "MATCHING_INFORMATION"
  SENTENCE_COMPLETION = "SENTENCE_COMPLETION"
  SUMMARY_COMPLETION = "SUMMARY_COMPLETION"
  SHORT_ANSWER = "SHORT_ANSWER"


class AIQuestion(BaseModel):
  question_type: QuestionType
  question_text: str = Field(min_length=8)
  choices: list[str] | None = None
  correct_answer: str = Field(min_length=1)
  metadata: dict[str, Any] = Field(default_factory=dict)
  visual_spec: VisualSpecDict | None = None

  @model_validator(mode="before")
  @classmethod
  def normalize_llm_field_aliases(cls, data: Any) -> Any:
    if not isinstance(data, dict):
      return data
    normalized = dict(data)
    if "question_type" not in normalized:
      for alias in ("type", "item_type"):
        if normalized.get(alias):
          normalized["question_type"] = normalized[alias]
          break
    if "question_text" not in normalized:
      for alias in ("question", "prompt", "text"):
        if normalized.get(alias):
          normalized["question_text"] = normalized[alias]
          break
    if "choices" not in normalized and isinstance(normalized.get("options"), list):
      normalized["choices"] = normalized["options"]
    if "correct_answer" not in normalized:
      for alias in ("answer", "answer_key"):
        if normalized.get(alias) is not None:
          normalized["correct_answer"] = normalized[alias]
          break
    return normalized

  @model_validator(mode="after")
  def validate_choices_and_visual(self):
    if self.question_type == QuestionType.MCQ:
      if not self.choices or len(self.choices) != 4:
        raise ValueError("MCQ questions must have exactly 4 choices")
      resolved = _resolve_choice_match(self.correct_answer, self.choices)
      if not resolved:
        raise ValueError("MCQ correct_answer must match one of the choices")
      self.correct_answer = resolved

    elif self.question_type == QuestionType.TRUE_FALSE_NOT_GIVEN:
      self.choices = ["TRUE", "FALSE", "NOT GIVEN"]
      norm = " ".join(self.correct_answer.strip().upper().replace("_", " ").split())
      alias_map = {
        "T": "TRUE",
        "TRUE": "TRUE",
        "YES": "TRUE",
        "F": "FALSE",
        "FALSE": "FALSE",
        "NO": "FALSE",
        "NG": "NOT GIVEN",
        "NOT GIVEN": "NOT GIVEN",
        "NOTGIVEN": "NOT GIVEN",
      }
      mapped = alias_map.get(norm)
      if not mapped:
        raise ValueError("TRUE_FALSE_NOT_GIVEN correct_answer must be TRUE, FALSE, or NOT GIVEN")
      self.correct_answer = mapped

    elif self.question_type in {QuestionType.MATCHING_HEADINGS, QuestionType.MATCHING_INFORMATION}:
      if not self.choices or len(self.choices) < 3:
        raise ValueError(f"{self.question_type.value} questions must include at least 3 choices")
      resolved = _resolve_choice_match(self.correct_answer, self.choices)
      if not resolved:
        raise ValueError(f"{self.question_type.value} correct_answer must match one of choices")
      self.correct_answer = resolved

    # Validate optional visual_spec; drop malformed optional visuals rather than failing whole passage
    raw_visual = self.visual_spec or (
      self.metadata.get("visual_spec") if isinstance(self.metadata, dict) else None
    )
    if isinstance(raw_visual, dict):
      try:
        validated = VisualSpec.model_validate(raw_visual).model_dump()
        self.visual_spec = validated
        if isinstance(self.metadata, dict) and "visual_spec" in self.metadata:
          self.metadata["visual_spec"] = validated
      except Exception:
        self.visual_spec = None
        if isinstance(self.metadata, dict):
          self.metadata.pop("visual_spec", None)
    else:
      self.visual_spec = None

    return self


class ReadingPassagePayload(BaseModel):
  passage_number: int = Field(ge=1, le=3)
  title: str = Field(min_length=4)
  topic: str = Field(min_length=3)
  passage_text: str = Field(min_length=2000)
  questions: list[AIQuestion] = Field(min_length=12, max_length=15)

  @field_validator("passage_text")
  @classmethod
  def validate_word_count(cls, value: str) -> str:
    words = value.split()
    if len(words) < 520 or len(words) > 1250:
      raise ValueError(
        f"IELTS Academic Reading passage must be 520-1250 words, got {len(words)}"
      )
    return value


class SingleReadingPassageAIResponse(BaseModel):
  instructions: str = Field(default="Read the passage carefully and answer the questions below.")
  passage: ReadingPassagePayload


class ReadingAIResponse(BaseModel):
  section_title: str = Field(min_length=4)
  instructions: str = Field(min_length=10)
  passages: list[ReadingPassagePayload] = Field(min_length=3, max_length=3)

  @model_validator(mode="after")
  def validate_ielts_reading_structure(self):
    numbers = sorted(p.passage_number for p in self.passages)
    if numbers != [1, 2, 3]:
      raise ValueError("Reading response must contain Passage 1, Passage 2, and Passage 3")

    question_count = sum(len(p.questions) for p in self.passages)
    if question_count != 40:
      raise ValueError("IELTS Academic Reading response must contain exactly 40 questions")
    return self


class ListeningPartPayload(BaseModel):
  part_number: int = Field(ge=1, le=4)
  title: str = Field(min_length=4)
  context: str = Field(min_length=6)
  questions: list[AIQuestion] = Field(min_length=10, max_length=10)


class SingleListeningPartAIResponse(BaseModel):
  instructions: str = Field(
    default="Listen to the audio recording once and answer the questions carefully."
  )
  part: ListeningPartPayload


class ListeningAIResponse(BaseModel):
  section_title: str = Field(min_length=4)
  instructions: str = Field(min_length=10)
  parts: list[ListeningPartPayload] = Field(min_length=4, max_length=4)

  @model_validator(mode="after")
  def validate_ielts_listening_structure(self):
    numbers = sorted(part.part_number for part in self.parts)
    if numbers != [1, 2, 3, 4]:
      raise ValueError("Listening response must contain Part 1, Part 2, Part 3, and Part 4")

    question_count = sum(len(part.questions) for part in self.parts)
    if question_count != 40:
      raise ValueError("IELTS Listening response must contain exactly 40 questions")
    return self


class WritingTaskPayload(BaseModel):
  task_number: int = Field(ge=1, le=2)
  task_type: str = Field(min_length=3)
  prompt_text: str = Field(min_length=20)
  visual_description: str | None = None
  visual_spec: VisualSpecDict | None = None
  model_answer: str = Field(min_length=80)
  word_limit: int = Field(ge=150, le=300)

  @model_validator(mode="after")
  def validate_writing_visual(self):
    if isinstance(self.visual_spec, dict):
      try:
        self.visual_spec = VisualSpec.model_validate(self.visual_spec).model_dump()
      except Exception:
        # Task 1 visual is optional when visual_description is available
        if self.visual_description:
          self.visual_spec = None
        else:
          raise
    return self


class WritingAIResponse(BaseModel):
  section_title: str = Field(min_length=4)
  instructions: str = Field(min_length=10)
  tasks: list[WritingTaskPayload] = Field(min_length=2, max_length=2)

  @model_validator(mode="after")
  def validate_task_numbers(self):
    numbers = sorted(t.task_number for t in self.tasks)
    if numbers != [1, 2]:
      raise ValueError("Writing response must contain Task 1 and Task 2")
    return self


class SpeakingPromptPayload(BaseModel):
  part_number: int = Field(ge=1, le=3)
  prompt_type: str = Field(min_length=3)
  prompt_text: str = Field(min_length=15)
  follow_up_questions: list[str] = Field(default_factory=list)
  preparation_seconds: int | None = Field(default=None, ge=0, le=120)
  speaking_seconds: int | None = Field(default=None, ge=15, le=180)


class SpeakingAIResponse(BaseModel):
  section_title: str = Field(min_length=4)
  instructions: str = Field(min_length=10)
  prompts: list[SpeakingPromptPayload] = Field(min_length=3)

  @model_validator(mode="after")
  def validate_parts(self):
    parts = sorted(set(p.part_number for p in self.prompts))
    if parts != [1, 2, 3]:
      raise ValueError("Speaking response must contain Part 1, Part 2, and Part 3")
    return self

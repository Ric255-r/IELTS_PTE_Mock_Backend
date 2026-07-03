from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.ai.visual import VisualSpecDict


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

  @model_validator(mode="after")
  def validate_choices(self):
    if self.question_type == QuestionType.MCQ:
      if not self.choices or len(self.choices) != 4:
        raise ValueError("MCQ questions must have exactly 4 choices")
      if self.correct_answer not in self.choices:
        raise ValueError("MCQ correct_answer must match one of the choices")
    return self


class ReadingPassagePayload(BaseModel):
  passage_number: int = Field(ge=1, le=3)
  title: str = Field(min_length=4)
  topic: str = Field(min_length=3)
  passage_text: str = Field(min_length=3000)
  questions: list[AIQuestion] = Field(min_length=12, max_length=14)

  @field_validator("passage_text")
  @classmethod
  def validate_word_count(cls, value: str) -> str:
    words = value.split()
    if len(words) < 700 or len(words) > 1000:
      raise ValueError("Each IELTS Academic Reading passage must be 700-1000 words")
    return value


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
  context: str = Field(min_length=10)
  questions: list[AIQuestion] = Field(min_length=10, max_length=10)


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
  model_answer: str = Field(min_length=100)
  word_limit: int = Field(ge=150, le=300)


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
  prompt_text: str = Field(min_length=20)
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

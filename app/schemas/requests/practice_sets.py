from pydantic import BaseModel, Field, field_validator


class GeneratePracticeSetRequest(BaseModel):
  question_count: int = Field(default=10, ge=1, le=50)
  question_types: list[str] = Field(default_factory=lambda: ["MULTIPLE_CHOICE", "ESSAY"])
  difficulty: str = "MIXED"

  @field_validator("question_types")
  @classmethod
  def validate_question_types(cls, value: list[str]) -> list[str]:
    allowed_types = {"MULTIPLE_CHOICE", "ESSAY"}
    cleaned_types = [item.strip().upper() for item in value if item.strip()]
    if not cleaned_types:
      raise ValueError("At least one question type is required")

    invalid_types = [item for item in cleaned_types if item not in allowed_types]
    if invalid_types:
      raise ValueError("Question type must be MULTIPLE_CHOICE or ESSAY")

    return cleaned_types

  @field_validator("difficulty")
  @classmethod
  def validate_difficulty(cls, value: str) -> str:
    cleaned_value = value.strip().upper()
    allowed_difficulties = {"EASY", "MEDIUM", "HARD", "MIXED"}
    if cleaned_value not in allowed_difficulties:
      raise ValueError("Difficulty must be EASY, MEDIUM, HARD, or MIXED")
    return cleaned_value

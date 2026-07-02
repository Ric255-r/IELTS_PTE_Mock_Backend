from pydantic import BaseModel, Field, field_validator


class SubmitPracticeAnswerRequest(BaseModel):
  question_id: int = Field(gt=0)
  selected_option_id: int | None = Field(default=None, gt=0)
  essay_answer: str | None = Field(default=None, max_length=10000)

  @field_validator("essay_answer")
  @classmethod
  def clean_essay_answer(cls, value: str | None) -> str | None:
    if value is None:
      return None

    cleaned_value = value.strip()
    if not cleaned_value:
      return None

    return cleaned_value

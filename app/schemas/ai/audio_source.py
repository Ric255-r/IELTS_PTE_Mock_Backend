from pydantic import BaseModel, Field, field_validator


class GeneratedListeningScript(BaseModel):
  title: str = Field(min_length=8, max_length=180)
  topic: str = Field(min_length=3, max_length=180)
  transcript: str = Field(min_length=3500)
  accent: str = Field(min_length=2, max_length=80)
  cefr_level: str = Field(min_length=2, max_length=20)
  ielts_band: float = Field(ge=4.0, le=9.0)
  language: str = Field(default="en", min_length=2, max_length=20)
  speaker_notes: str | None = None

  @field_validator("transcript")
  @classmethod
  def validate_transcript_word_count(cls, value: str) -> str:
    word_count = len(value.split())
    if word_count < 650 or word_count > 1800:
      raise ValueError("Generated listening transcript must be 650-1800 words")
    return value

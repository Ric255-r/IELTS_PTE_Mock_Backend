from pydantic import BaseModel, Field, field_validator, model_validator


class ListeningScriptPart(BaseModel):
  part_number: int = Field(ge=1, le=4)
  title: str = Field(min_length=4, max_length=180)
  context: str = Field(min_length=6, max_length=350)
  transcript: str = Field(min_length=350)

  @field_validator("transcript")
  @classmethod
  def validate_part_word_count(cls, value: str) -> str:
    words = value.split()
    if len(words) < 90 or len(words) > 750:
      raise ValueError("Each listening part transcript must be between 90 and 750 words")
    return value.strip()


class GeneratedListeningScript(BaseModel):
  title: str = Field(min_length=6, max_length=180)
  topic: str = Field(min_length=3, max_length=180)
  parts: list[ListeningScriptPart] = Field(default_factory=list)
  transcript: str = Field(default="")
  accent: str = Field(default="International English", min_length=2, max_length=80)
  cefr_level: str = Field(default="B2", min_length=2, max_length=20)
  ielts_band: float = Field(default=6.5, ge=4.0, le=9.0)
  language: str = Field(default="en", min_length=2, max_length=20)
  speaker_notes: str | None = None

  @model_validator(mode="after")
  def normalize_parts_and_transcript(self):
    if self.parts:
      sorted_parts = sorted(self.parts, key=lambda item: item.part_number)
      numbers = [item.part_number for item in sorted_parts]
      if numbers != [1, 2, 3, 4]:
        raise ValueError("Listening script parts must contain Part 1, Part 2, Part 3, and Part 4")
      self.parts = sorted_parts
      if not self.transcript.strip():
        self.transcript = "\n\n".join(
          f"Part {part.part_number}: {part.title}\n{part.transcript}" for part in sorted_parts
        )

    word_count = len(self.transcript.split())
    if word_count < 400 or word_count > 3000:
      raise ValueError(
        f"Generated listening transcript must be 400-3000 words, got {word_count}"
      )
    return self

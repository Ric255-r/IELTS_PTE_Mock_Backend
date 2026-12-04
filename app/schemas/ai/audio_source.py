import re

from pydantic import BaseModel, Field, field_validator, model_validator


class SpeakerProfile(BaseModel):
  name: str = Field(min_length=1, max_length=60)
  gender: str = Field(default="female")
  accent: str | None = Field(default=None, max_length=40)

  @field_validator("name")
  @classmethod
  def clean_name(cls, value: str) -> str:
    return " ".join(value.split()).strip()

  @field_validator("gender", mode="before")
  @classmethod
  def normalize_gender(cls, value: object) -> str:
    raw = str(value or "").strip().lower()
    if raw in {"m", "man", "male", "boy", "pria", "laki-laki"}:
      return "male"
    return "female"


class DialogueTurn(BaseModel):
  speaker: str = Field(min_length=1, max_length=60)
  text: str = Field(min_length=1)

  @field_validator("speaker", "text")
  @classmethod
  def clean_text(cls, value: str) -> str:
    return " ".join(value.split()).strip()


class ListeningScriptPart(BaseModel):
  part_number: int = Field(ge=1, le=4)
  title: str = Field(min_length=4, max_length=180)
  context: str = Field(min_length=6, max_length=350)
  speakers: list[SpeakerProfile] = Field(default_factory=list)
  turns: list[DialogueTurn] = Field(default_factory=list)
  transcript: str = Field(default="")

  @model_validator(mode="after")
  def normalize_part_dialogue(self):
    if self.turns:
      cleaned_turns: list[DialogueTurn] = []
      for turn in self.turns:
        prefix_re = re.compile(
          rf"^{re.escape(turn.speaker)}\s*:\s*", flags=re.IGNORECASE
        )
        cleaned_spoken = prefix_re.sub("", turn.text).strip()
        if cleaned_spoken:
          cleaned_turns.append(DialogueTurn(speaker=turn.speaker, text=cleaned_spoken))
      self.turns = cleaned_turns

      if not self.speakers:
        seen_names: list[str] = []
        for turn in self.turns:
          if turn.speaker not in seen_names:
            seen_names.append(turn.speaker)
        self.speakers = [
          SpeakerProfile(
            name=name,
            gender="female" if idx % 2 == 0 else "male",
          )
          for idx, name in enumerate(seen_names)
        ]

      if not self.transcript.strip():
        self.transcript = "\n".join(
          f"{turn.speaker}: {turn.text}" for turn in self.turns
        )

    self.transcript = self.transcript.strip()
    spoken_word_count = (
      sum(len(turn.text.split()) for turn in self.turns)
      if self.turns
      else len(self.transcript.split())
    )
    if spoken_word_count < 90 or spoken_word_count > 750:
      raise ValueError(
        "Each listening part transcript must be between 90 and 750 words"
      )
    return self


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

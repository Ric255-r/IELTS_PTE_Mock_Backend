from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.services.mock_tests.scoring import round_ielts_band, round_pte_score

_PTE_WRITING_MAX: dict[str, Decimal] = {
  "content": Decimal("3"),
  "form": Decimal("2"),
  "grammar": Decimal("2"),
  "vocabulary": Decimal("2"),
  "spelling": Decimal("2"),
  "written_discourse": Decimal("2"),
}

_PTE_SPEAKING_MAX: dict[str, Decimal] = {
  "oral_fluency": Decimal("5"),
  "pronunciation": Decimal("5"),
  "content": Decimal("5"),
}


class GradingCriterionFeedback(BaseModel):
  score: float = Field(ge=0)
  feedback: str = Field(min_length=1)


class AIGradingResponse(BaseModel):
  overall_score: float = Field(ge=0)
  feedback: str = Field(min_length=1)
  breakdown: dict[str, GradingCriterionFeedback] = Field(default_factory=dict)

  @field_validator("overall_score")
  @classmethod
  def validate_reasonable_score(cls, value: float) -> float:
    if value > 90:
      raise ValueError("overall_score must not exceed PTE maximum score 90")
    return value

  def resolved_overall_score(self, test_type: str) -> Decimal:
    upper_type = test_type.upper()
    if upper_type == "IELTS":
      if self.breakdown:
        clamped_values = [
          max(Decimal("0.0"), min(Decimal("9.0"), Decimal(str(item.score))))
          for item in self.breakdown.values()
        ]
        avg = sum(clamped_values, Decimal("0.0")) / Decimal(len(clamped_values))
        return round_ielts_band(avg)
      return round_ielts_band(Decimal(str(self.overall_score)))

    # PTE deterministic scaling from breakdown when criteria match known rubrics
    lower_keys = {k.lower(): item for k, item in self.breakdown.items()}
    for rubric in (_PTE_WRITING_MAX, _PTE_SPEAKING_MAX):
      matched_keys = [k for k in rubric if k in lower_keys]
      if len(matched_keys) >= max(2, len(rubric) - 1):
        earned = sum(
          (
            max(Decimal("0"), min(rubric[k], Decimal(str(lower_keys[k].score))))
            for k in matched_keys
          ),
          Decimal("0"),
        )
        max_total = sum((rubric[k] for k in matched_keys), Decimal("0"))
        if max_total > 0:
          scaled = Decimal("10") + (earned / max_total) * Decimal("80")
          return round_pte_score(scaled)

    return round_pte_score(Decimal(str(self.overall_score)))

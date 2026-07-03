from typing import Any

from pydantic import BaseModel, Field, model_validator


class VisualSpec(BaseModel):
  type: str = Field(min_length=3)
  title: str | None = None
  data: dict[str, Any] | None = None
  canvas: dict[str, int] | None = None
  panels: list[dict[str, Any]] | None = None
  objects: list[dict[str, Any]] | None = None
  headers: list[str] | None = None
  rows: list[list[Any]] | None = None
  metadata: dict[str, Any] = Field(default_factory=dict)

  @model_validator(mode="after")
  def validate_supported_payload(self):
    visual_type = self.type.lower()
    if visual_type in {"bar_chart", "line_chart", "pie_chart"} and not self.data:
      raise ValueError("Chart visual_spec requires data")
    if visual_type == "table" and (not self.headers or not self.rows):
      raise ValueError("Table visual_spec requires headers and rows")
    if visual_type in {"town_map", "floor_plan", "before_after_map", "process_diagram"}:
      if not self.objects and not self.panels:
        raise ValueError("Diagram visual_spec requires objects or panels")
    return self


VisualSpecDict = dict[str, Any]

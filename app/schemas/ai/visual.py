from typing import Any

from pydantic import BaseModel, Field, model_validator

SUPPORTED_VISUAL_TYPES = {
  "bar_chart",
  "line_chart",
  "pie_chart",
  "table",
  "timeline",
  "process_diagram",
  "town_map",
  "floor_plan",
  "before_after_map",
  "simple_infographic",
}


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
    visual_type = self.type.strip().lower().replace(" ", "_").replace("-", "_")
    self.type = visual_type
    if visual_type not in SUPPORTED_VISUAL_TYPES:
      raise ValueError(f"Unsupported visual_spec type: {self.type}")

    data = dict(self.data or {})

    # Hoist common nested keys if LLM placed table/diagram fields inside `data`
    if visual_type == "table":
      if not self.headers and isinstance(data.get("headers"), list):
        self.headers = [str(h) for h in data["headers"]]
      if not self.rows and isinstance(data.get("rows"), list):
        self.rows = data["rows"]
      if not self.headers or not self.rows:
        raise ValueError("Table visual_spec requires non-empty headers and rows")

    if visual_type in {"bar_chart", "line_chart"}:
      categories = data.get("categories") or data.get("labels") or data.get("x")
      series = data.get("series")
      values = data.get("values") or data.get("y")
      if not categories or (not series and values is None):
        raise ValueError(f"{visual_type} requires data.categories and data.series/values")
      data["categories"] = [str(c) for c in categories]
      if not series and values is not None:
        data["series"] = [{"name": str(data.get("label") or self.title or "Value"), "values": values}]
      self.data = data

    if visual_type == "pie_chart":
      labels = data.get("labels") or data.get("categories")
      values = data.get("values")
      if not labels or not values:
        raise ValueError("pie_chart requires data.labels and data.values")
      self.data = data

    if visual_type == "timeline":
      events = data.get("events")
      if not isinstance(events, list) or not events:
        raise ValueError("timeline requires non-empty data.events list")
      self.data = data

    if visual_type in {
      "town_map",
      "floor_plan",
      "before_after_map",
      "process_diagram",
      "simple_infographic",
    }:
      if not self.objects and isinstance(data.get("objects"), list):
        self.objects = data["objects"]
      if not self.panels and isinstance(data.get("panels"), list):
        self.panels = data["panels"]
      if not self.objects and not self.panels:
        # Rescue simple steps list for process_diagram / simple_infographic
        steps = data.get("steps") or data.get("items")
        if isinstance(steps, list) and steps:
          auto_objects: list[dict[str, Any]] = []
          for idx, step in enumerate(steps[:6]):
            label = step.get("label") or step.get("title") if isinstance(step, dict) else str(step)
            x = 40 + (idx % 3) * 270
            y = 110 + (idx // 3) * 180
            auto_objects.append({"kind": "rect", "x": x, "y": y, "w": 210, "h": 80, "label": str(label)})
          self.objects = auto_objects
        else:
          raise ValueError(f"{visual_type} requires non-empty objects or panels")

    return self


VisualSpecDict = dict[str, Any]

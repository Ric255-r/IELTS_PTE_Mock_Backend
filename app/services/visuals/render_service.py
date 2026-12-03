from pathlib import Path
from uuid import uuid4
import math
import textwrap
from typing import Any

from app.core.config import BASE_DIR
from app.schemas.ai.visual import VisualSpec


class VisualRenderError(Exception):
  pass


class VisualRenderService:
  PALETTE = ["#2563eb", "#16a34a", "#f97316", "#dc2626", "#7c3aed", "#0891b2"]
  INK = "#0f172a"
  MUTED = "#64748b"
  GRID = "#e2e8f0"
  PANEL_BG = "#f8fafc"
  BORDER = "#334155"

  def __init__(self, storage_dir: Path | None = None) -> None:
    self.storage_dir = storage_dir or BASE_DIR / "storage" / "mock_visuals"

  def render_to_url(self, visual_spec: dict[str, Any] | None) -> str | None:
    if not visual_spec:
      return None

    spec = VisualSpec.model_validate(visual_spec)
    self.storage_dir.mkdir(parents=True, exist_ok=True)
    output_path = self.storage_dir / f"visual_{uuid4().hex}.png"
    visual_type = spec.type.lower()

    if visual_type in {"bar_chart", "line_chart", "pie_chart", "table", "timeline"}:
      self._render_matplotlib(spec, output_path)
    elif visual_type in {"process_diagram", "town_map", "floor_plan", "before_after_map", "simple_infographic"}:
      self._render_pillow(spec, output_path)
    else:
      raise VisualRenderError(f"Unsupported visual type: {spec.type}")

    return f"/storage/mock_visuals/{output_path.name}"

  def _render_matplotlib(self, spec: VisualSpec, output_path: Path) -> None:
    try:
      import matplotlib

      matplotlib.use("Agg")
      import matplotlib.pyplot as plt
    except Exception as exc:
      raise VisualRenderError("matplotlib is not installed or cannot be loaded") from exc

    visual_type = spec.type.lower()
    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=130)
    title = spec.title or "Visual Data"
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    if visual_type in {"bar_chart", "line_chart"}:
      self._render_chart_axes(ax, spec, visual_type)
    elif visual_type == "pie_chart":
      self._render_pie(ax, spec)
    elif visual_type == "table":
      self._render_table(ax, spec)
    elif visual_type == "timeline":
      self._render_timeline(ax, spec)

    fig.suptitle(title, fontsize=15, weight="bold", color=self.INK, y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(output_path, bbox_inches="tight", facecolor="white", pad_inches=0.18)
    plt.close(fig)

  def _render_chart_axes(self, ax, spec: VisualSpec, visual_type: str) -> None:
    data = spec.data or {}
    categories = [str(item) for item in (data.get("categories") or data.get("labels") or [])]
    series = data.get("series") or []
    if isinstance(series, dict):
      series = [series]
    if not series and data.get("values") is not None:
      series = [{"name": data.get("label") or spec.title or "Series", "values": data.get("values")}]
    if not categories or not series:
      raise VisualRenderError("Chart requires categories and series/values")

    x_positions = list(range(len(categories)))
    if visual_type == "bar_chart":
      width = min(0.72 / max(1, len(series)), 0.28)
      offset_start = -((len(series) - 1) * width) / 2
      for index, item in enumerate(series):
        raw_vals = self._numeric_values(item.get("values", [])) if isinstance(item, dict) else []
        values = (raw_vals + [0.0] * len(categories))[: len(categories)]
        name = str(item.get("name", "Series")) if isinstance(item, dict) else "Series"
        positions = [x + offset_start + (index * width) for x in x_positions]
        bars = ax.bar(positions, values, width=width, label=name, color=self.PALETTE[index % len(self.PALETTE)])
        ax.bar_label(bars, padding=3, fontsize=8, color=self.MUTED)
      ax.set_xticks(x_positions, categories)
    else:
      for index, item in enumerate(series):
        raw_vals = self._numeric_values(item.get("values", [])) if isinstance(item, dict) else []
        values = (raw_vals + [0.0] * len(categories))[: len(categories)]
        name = str(item.get("name", "Series")) if isinstance(item, dict) else "Series"
        ax.plot(
          x_positions,
          values,
          marker="o",
          linewidth=2.4,
          markersize=5,
          label=name,
          color=self.PALETTE[index % len(self.PALETTE)],
        )
      ax.set_xticks(x_positions, categories)

    ax.set_ylabel(str(data.get("unit", "Value")), color=self.INK)
    ax.tick_params(axis="x", rotation=20, labelsize=9, colors=self.INK)
    ax.tick_params(axis="y", labelsize=9, colors=self.INK)
    ax.grid(axis="y", color=self.GRID, linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(self.GRID)
    ax.spines["bottom"].set_color(self.GRID)
    if len(series) > 1:
      ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=min(3, len(series)))

  def _render_pie(self, ax, spec: VisualSpec) -> None:
    data = spec.data or {}
    labels = [str(item) for item in (data.get("labels") or data.get("categories") or [])]
    values = [max(0.0, v) for v in self._numeric_values(data.get("values") or [])]
    pair_count = min(len(labels), len(values))
    labels = labels[:pair_count]
    values = values[:pair_count]
    if not labels or not values or sum(values) <= 0:
      raise VisualRenderError("Pie chart requires positive labels and values")
    ax.pie(
      values,
      labels=labels,
      autopct="%1.1f%%",
      startangle=90,
      colors=self.PALETTE[: len(labels)],
      wedgeprops={"linewidth": 1, "edgecolor": "white"},
      textprops={"fontsize": 9, "color": self.INK},
    )
    ax.axis("equal")

  def _render_table(self, ax, spec: VisualSpec) -> None:
    ax.axis("off")
    headers = [str(h) for h in (spec.headers or [])]
    col_count = len(headers)
    if col_count == 0 or not spec.rows:
      raise VisualRenderError("Table requires non-empty headers and rows")
    normalized_rows = [
      ([str(cell) for cell in row] + [""] * col_count)[:col_count]
      for row in spec.rows
      if isinstance(row, list)
    ]
    if not normalized_rows:
      raise VisualRenderError("Table requires at least one valid row")
    table = ax.table(
      cellText=normalized_rows,
      colLabels=headers,
      cellLoc="center",
      loc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.65)
    for (row, _col), cell in table.get_celld().items():
      cell.set_edgecolor(self.GRID)
      if row == 0:
        cell.set_facecolor("#dbeafe")
        cell.set_text_props(weight="bold", color=self.INK)
      else:
        cell.set_facecolor("#ffffff" if row % 2 else self.PANEL_BG)
        cell.set_text_props(color=self.INK)

  def _render_timeline(self, ax, spec: VisualSpec) -> None:
    events = (spec.data or {}).get("events", [])
    if not events:
      raise VisualRenderError("Timeline requires data.events")
    ax.axis("off")
    y = 1
    ax.hlines(y, 0, max(1, len(events) - 1), color=self.BORDER, linewidth=2)
    for index, event in enumerate(events):
      label = str(event.get("label", "Event"))
      date = str(event.get("date", event.get("year", "")))
      ax.plot(index, y, "o", color=self.PALETTE[index % len(self.PALETTE)], markersize=9)
      ax.text(index, y + 0.11, date, ha="center", fontsize=9, weight="bold", color=self.INK)
      ax.text(index, y - 0.18, "\n".join(textwrap.wrap(label, 18)), ha="center", fontsize=8, color=self.INK)
    ax.set_xlim(-0.5, len(events) - 0.5)
    ax.set_ylim(0.55, 1.32)

  def _render_pillow(self, spec: VisualSpec, output_path: Path) -> None:
    try:
      from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:
      raise VisualRenderError("Pillow is not installed or cannot be loaded") from exc

    canvas = spec.canvas or {}
    width = max(640, int(canvas.get("width", 900)))
    height = max(420, int(canvas.get("height", 540)))
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font_regular, font_bold = self._load_fonts(ImageFont)

    title = spec.title or "Visual Diagram"
    draw.rectangle((0, 0, width, 62), fill="#f8fafc")
    draw.line((0, 62, width, 62), fill=self.GRID, width=1)
    draw.text((24, 20), title, fill=self.INK, font=font_bold)

    panels = spec.panels or [{"label": None, "objects": spec.objects or []}]
    if not panels:
      raise VisualRenderError("Diagram requires objects or panels")

    for panel in panels:
      self._draw_panel(draw, panel, font_regular, font_bold)

    image.save(output_path, format="PNG")

  def _draw_panel(self, draw, panel: dict[str, Any], font_regular, font_bold) -> None:
    objects = panel.get("objects") or []
    label = panel.get("label")
    bounds = self._panel_bounds(panel, objects)
    x1, y1, x2, y2 = bounds
    draw.rounded_rectangle(bounds, radius=10, fill=self.PANEL_BG, outline=self.GRID, width=1)
    if label:
      draw.rounded_rectangle((x1 + 12, y1 + 10, x1 + 120, y1 + 36), radius=8, fill="#dbeafe")
      draw.text((x1 + 22, y1 + 16), str(label), fill="#1d4ed8", font=font_bold)

    for obj in objects:
      self._draw_object(draw, obj, font_regular, font_bold)

  def _panel_bounds(self, panel: dict[str, Any], objects: list[dict[str, Any]]) -> tuple[int, int, int, int]:
    if panel.get("x") is not None:
      x = int(panel.get("x", 20))
      y = int(panel.get("y", 78))
      return (x, y, x + int(panel.get("w", 400)), y + int(panel.get("h", 390)))

    xs: list[int] = []
    ys: list[int] = []
    for obj in objects:
      if obj.get("x") is not None:
        xs.extend([int(obj.get("x", 20)), int(obj.get("x", 20)) + int(obj.get("w", 100))])
        ys.extend([int(obj.get("y", 80)), int(obj.get("y", 80)) + int(obj.get("h", 60))])
      if obj.get("x1") is not None:
        xs.extend([int(obj.get("x1", 20)), int(obj.get("x2", obj.get("x1", 120)))])
        ys.extend([int(obj.get("y1", 80)), int(obj.get("y2", obj.get("y1", 80)))])
    if not xs or not ys:
      return (20, 78, 880, 500)
    return (max(12, min(xs) - 18), max(72, min(ys) - 42), max(xs) + 24, max(ys) + 24)

  def _draw_object(self, draw, obj: dict[str, Any], font_regular, font_bold) -> None:
    kind = str(obj.get("kind", "rect")).lower()
    label = str(obj.get("label", ""))
    fill = str(obj.get("fill", "#e0f2fe"))
    outline = str(obj.get("outline", self.BORDER))

    if kind in {"road", "line", "arrow"}:
      x1 = int(obj.get("x1", 0))
      y1 = int(obj.get("y1", 0))
      x2 = int(obj.get("x2", x1 + 100))
      y2 = int(obj.get("y2", y1))
      width = int(obj.get("width", 7 if kind == "road" else 3))
      color = str(obj.get("color", "#475569"))
      draw.line((x1, y1, x2, y2), fill=color, width=width)
      if kind == "arrow":
        self._draw_arrow_head(draw, x1, y1, x2, y2, color)
      if label:
        self._draw_centered_label(draw, label, (x1 + x2) // 2, (y1 + y2) // 2 - 18, font_regular)
      return

    if kind in {"circle", "oval"}:
      x, y, w, h = self._rect_geometry(obj, 80, 80)
      draw.ellipse((x, y, x + w, y + h), outline=outline, fill=str(obj.get("fill", "#dcfce7")), width=2)
      if label:
        self._draw_centered_label(draw, label, x + w // 2, y + h // 2, font_regular, max_chars=max(10, w // 9))
      return

    if kind == "text":
      x = int(obj.get("x", 20))
      y = int(obj.get("y", 80))
      draw.text((x, y), "\n".join(textwrap.wrap(label, int(obj.get("wrap", 36)))), fill=self.INK, font=font_regular)
      return

    x, y, w, h = self._rect_geometry(obj, 110, 64)
    radius = 4 if kind in {"building", "room"} else 8
    draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, outline=outline, fill=fill, width=2)
    if label:
      self._draw_centered_label(draw, label, x + w // 2, y + h // 2, font_regular, max_chars=max(10, w // 9))

  def _rect_geometry(self, obj: dict[str, Any], default_w: int, default_h: int) -> tuple[int, int, int, int]:
    return (
      int(obj.get("x", 0)),
      int(obj.get("y", 0)),
      int(obj.get("w", default_w)),
      int(obj.get("h", default_h)),
    )

  def _draw_centered_label(self, draw, label: str, center_x: int, center_y: int, font, max_chars: int = 14) -> None:
    lines = textwrap.wrap(label, max_chars) or [label]
    line_height = 14
    top = center_y - (len(lines) * line_height) // 2
    for index, line in enumerate(lines):
      bbox = draw.textbbox((0, 0), line, font=font)
      text_width = bbox[2] - bbox[0]
      draw.text((center_x - text_width // 2, top + index * line_height), line, fill=self.INK, font=font)

  def _draw_arrow_head(self, draw, x1: int, y1: int, x2: int, y2: int, color: str) -> None:
    angle = math.atan2(y2 - y1, x2 - x1)
    size = 12
    points = [
      (x2, y2),
      (x2 - size * math.cos(angle - math.pi / 6), y2 - size * math.sin(angle - math.pi / 6)),
      (x2 - size * math.cos(angle + math.pi / 6), y2 - size * math.sin(angle + math.pi / 6)),
    ]
    draw.polygon(points, fill=color)

  def _load_fonts(self, image_font_module):
    try:
      regular = image_font_module.truetype("arial.ttf", 14)
      bold = image_font_module.truetype("arialbd.ttf", 16)
      return regular, bold
    except Exception:
      font = image_font_module.load_default()
      return font, font

  def _numeric_values(self, values: list[Any]) -> list[float]:
    try:
      return [float(value) for value in values]
    except (TypeError, ValueError) as exc:
      raise VisualRenderError("Chart values must be numeric") from exc

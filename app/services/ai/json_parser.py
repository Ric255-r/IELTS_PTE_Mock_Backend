import json

from fastapi import HTTPException

from app.core.serializer import escape_raw_latex_json


def remove_markdown_json_fence(content: str) -> str:
  cleaned = content.strip()
  if not cleaned.startswith("```"):
    return cleaned
  lines = cleaned.splitlines()
  if lines and lines[0].strip().startswith("```"):
    lines = lines[1:]
  if lines and lines[-1].strip() == "```":
    lines = lines[:-1]
  return "\n".join(lines).strip()


def parse_json_object(content: str) -> dict:
  cleaned_content = remove_markdown_json_fence(content)
  fixed_content = escape_raw_latex_json(cleaned_content)
  try:
    data = json.loads(fixed_content)
  except json.JSONDecodeError as exc:
    raise HTTPException(
      status_code=502,
      detail="Format data generator AI tidak valid (JSON Decode Error).",
    ) from exc
  if not isinstance(data, dict):
    raise HTTPException(status_code=502, detail="AI response must be a JSON object")
  return data

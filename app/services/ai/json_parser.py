import json
import logging

from fastapi import HTTPException

from app.core.serializer import escape_raw_latex_json

logger = logging.getLogger(__name__)


def remove_markdown_json_fence(content: str) -> str:
  cleaned = content.strip()
  if "```" in cleaned:
    start_fence = cleaned.find("```")
    end_fence = cleaned.rfind("```")
    if end_fence > start_fence:
      inner = cleaned[start_fence + 3 : end_fence].strip()
      if inner.lower().startswith("json"):
        inner = inner[4:].strip()
      cleaned = inner

  first_brace = cleaned.find("{")
  last_brace = cleaned.rfind("}")
  if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
    return cleaned[first_brace : last_brace + 1].strip()
  return cleaned


def parse_json_object(content: str) -> dict:
  cleaned_content = remove_markdown_json_fence(content)
  try:
    data = json.loads(cleaned_content, strict=False)
  except json.JSONDecodeError:
    fixed_content = escape_raw_latex_json(cleaned_content)
    try:
      data = json.loads(fixed_content, strict=False)
    except json.JSONDecodeError as exc:
      logger.error(
        "AI JSONDecodeError: %s | length=%d | tail=%r",
        exc,
        len(cleaned_content),
        cleaned_content[-250:],
      )
      raise HTTPException(
        status_code=502,
        detail="Format data generator AI tidak valid (JSON Decode Error).",
      ) from exc
  if not isinstance(data, dict):
    raise HTTPException(status_code=502, detail="AI response must be a JSON object")
  return data

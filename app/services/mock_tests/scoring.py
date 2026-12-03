from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
import re
from typing import Any


_CHOICE_PREFIX_RE = re.compile(r"^\s*([a-zA-Z])\s*[\.\)\-:]\s*(.+)$")
_OUTER_PUNCT_RE = re.compile(r"^[\s\.,;:!\?\"'`“”‘’\(\)\[\]]+|[\s\.,;:!\?\"'`“”‘’\(\)\[\]]+$")

_TFNG_ALIASES: dict[str, str] = {
  "t": "true",
  "true": "true",
  "f": "false",
  "false": "false",
  "ng": "not given",
  "not given": "not given",
  "not_given": "not given",
  "notgiven": "not given",
  "y": "yes",
  "yes": "yes",
  "n": "no",
  "no": "no",
}


@dataclass(frozen=True)
class ObjectiveEvaluation:
  is_correct: bool | None
  credit: Decimal | None


def question_response_mode(question: Any) -> str:
  options = getattr(question, "options", None) or {}
  mode = options.get("response_mode")
  if mode:
    return str(mode)
  metadata = options.get("metadata")
  if isinstance(metadata, dict) and metadata.get("response_mode"):
    return str(metadata["response_mode"])
  if getattr(question, "speaking_prompt_id", None):
    return "audio"
  q_type = str(getattr(question, "question_type", "") or "")
  if getattr(question, "writing_task_id", None) or q_type in {
    "ESSAY",
    "SUMMARIZE_WRITTEN_TEXT",
    "WRITE_ESSAY",
    "SUMMARIZE_SPOKEN_TEXT",
  }:
    return "essay"
  if options.get("choices"):
    return "single_choice"
  return "text"


def normalize_answer_value(value: object, *, collapse_hyphens: bool = False) -> str:
  raw = str(value or "").strip()
  if not raw:
    return ""
  cleaned = _OUTER_PUNCT_RE.sub("", raw).lower()
  if collapse_hyphens:
    cleaned = cleaned.replace("-", " ")
  normalized = " ".join(cleaned.split())
  return _TFNG_ALIASES.get(normalized, normalized)


def parse_answer_list(value: object) -> list[str]:
  if value is None:
    return []
  if isinstance(value, list):
    return [normalize_answer_value(item) for item in value if normalize_answer_value(item)]
  raw_value = str(value).strip()
  if not raw_value:
    return []
  try:
    decoded = json.loads(raw_value)
  except json.JSONDecodeError:
    decoded = None
  if isinstance(decoded, list):
    return [normalize_answer_value(item) for item in decoded if normalize_answer_value(item)]
  if "|" in raw_value:
    return [normalize_answer_value(item) for item in raw_value.split("|") if normalize_answer_value(item)]
  if ";" in raw_value:
    return [normalize_answer_value(item) for item in raw_value.split(";") if normalize_answer_value(item)]
  return [normalize_answer_value(raw_value)]


def _expand_choice_variants(choice_text: str) -> set[str]:
  variants: set[str] = set()
  norm_full = normalize_answer_value(choice_text)
  if norm_full:
    variants.add(norm_full)
    variants.add(normalize_answer_value(choice_text, collapse_hyphens=True))
  match = _CHOICE_PREFIX_RE.match(str(choice_text or ""))
  if match:
    letter, body = match.group(1).lower(), match.group(2)
    variants.add(letter)
    norm_body = normalize_answer_value(body)
    if norm_body:
      variants.add(norm_body)
      variants.add(normalize_answer_value(body, collapse_hyphens=True))
  return {v for v in variants if v}


def _canonicalize_choice_selection(raw_item: str, choices: list[Any] | None) -> str:
  norm_item = normalize_answer_value(raw_item)
  if not norm_item or not choices:
    return norm_item
  for choice in choices:
    choice_str = str(choice)
    if norm_item in _expand_choice_variants(choice_str):
      return normalize_answer_value(choice_str)
  return norm_item


def _extract_multi_blank_expected(options: dict[str, Any], sample_answer: str | None) -> list[str] | None:
  correct_answer = options.get("correct_answer")
  if isinstance(correct_answer, list) and len(correct_answer) > 1:
    parsed = parse_answer_list(correct_answer)
    return parsed if len(parsed) > 1 else None
  if isinstance(correct_answer, str) and "|" in correct_answer:
    parsed = parse_answer_list(correct_answer)
    return parsed if len(parsed) > 1 else None
  if sample_answer and "|" in sample_answer:
    parsed = parse_answer_list(sample_answer)
    return parsed if len(parsed) > 1 else None
  return None


def _single_value_answer_keys(options: dict[str, Any], sample_answer: str | None) -> set[str]:
  answer_keys: set[str] = set()
  choices = options.get("choices") if isinstance(options.get("choices"), list) else None

  def _add_candidate(candidate: object) -> None:
    if candidate is None or isinstance(candidate, (list, dict)):
      return
    text = str(candidate).strip()
    if not text:
      return
    for variant in _expand_choice_variants(text):
      answer_keys.add(variant)
    if choices:
      norm_candidate = normalize_answer_value(text)
      for choice in choices:
        choice_str = str(choice)
        if norm_candidate in _expand_choice_variants(choice_str):
          answer_keys.update(_expand_choice_variants(choice_str))

  for key in ("correct_answer", "answer", "answer_key"):
    _add_candidate(options.get(key))

  correct_answer = options.get("correct_answer")
  if isinstance(correct_answer, list) and len(correct_answer) == 1:
    _add_candidate(correct_answer[0])

  for key in ("accepted_answers", "answer_keys"):
    values = options.get(key)
    if isinstance(values, list):
      for item in values:
        _add_candidate(item)

  if sample_answer and "|" not in sample_answer:
    _add_candidate(sample_answer)

  return {k for k in answer_keys if k}


def evaluate_objective_answer(
  *,
  response_mode: str,
  options: dict[str, Any] | None,
  sample_answer: str | None,
  user_answer_text: str | None,
) -> ObjectiveEvaluation:
  opts = options or {}
  choices = opts.get("choices") if isinstance(opts.get("choices"), list) else None

  if response_mode == "multiple_choice":
    expected_source = opts.get("correct_answer")
    if expected_source is None:
      expected_source = opts.get("correct_answers")
    raw_expected = parse_answer_list(expected_source)
    if not raw_expected:
      return ObjectiveEvaluation(is_correct=None, credit=None)
    expected_canonical = list(
      dict.fromkeys(_canonicalize_choice_selection(item, choices) for item in raw_expected)
    )
    expected_set = set(expected_canonical)

    raw_submitted = parse_answer_list(user_answer_text)
    if not raw_submitted:
      return ObjectiveEvaluation(is_correct=False, credit=Decimal("0"))
    submitted_canonical = list(
      dict.fromkeys(_canonicalize_choice_selection(item, choices) for item in raw_submitted)
    )

    correct_selected = sum(1 for item in submitted_canonical if item in expected_set)
    wrong_selected = sum(1 for item in submitted_canonical if item not in expected_set)
    raw_points = max(0, correct_selected - wrong_selected)
    credit = Decimal(raw_points) / Decimal(len(expected_set))
    is_exact = wrong_selected == 0 and correct_selected == len(expected_set)
    return ObjectiveEvaluation(is_correct=is_exact, credit=credit)

  if response_mode == "reorder":
    expected_source = opts.get("correct_order")
    if expected_source is None:
      expected_source = opts.get("correct_answer") or opts.get("correct_answers")
    expected = parse_answer_list(expected_source)
    if not expected:
      return ObjectiveEvaluation(is_correct=None, credit=None)

    submitted = parse_answer_list(user_answer_text)
    if not submitted:
      return ObjectiveEvaluation(is_correct=False, credit=Decimal("0"))

    is_exact = submitted == expected
    if len(expected) <= 1:
      return ObjectiveEvaluation(
        is_correct=is_exact,
        credit=Decimal("1") if is_exact else Decimal("0"),
      )

    expected_pairs = {(expected[i], expected[i + 1]) for i in range(len(expected) - 1)}
    submitted_pairs = {(submitted[i], submitted[i + 1]) for i in range(len(submitted) - 1)}
    matched_pairs = len(expected_pairs & submitted_pairs)
    credit = Decimal(matched_pairs) / Decimal(len(expected_pairs))
    return ObjectiveEvaluation(is_correct=is_exact, credit=credit)

  multi_blank_expected = _extract_multi_blank_expected(opts, sample_answer)
  if multi_blank_expected:
    if not user_answer_text or not str(user_answer_text).strip():
      return ObjectiveEvaluation(is_correct=False, credit=Decimal("0"))
    raw_text = str(user_answer_text).strip()
    if "," in raw_text and "|" not in raw_text and not raw_text.startswith("["):
      submitted = [normalize_answer_value(part) for part in raw_text.split(",") if normalize_answer_value(part)]
    else:
      submitted = parse_answer_list(raw_text)
    if not submitted:
      return ObjectiveEvaluation(is_correct=False, credit=Decimal("0"))

    matched = sum(
      1
      for idx, exp in enumerate(multi_blank_expected)
      if idx < len(submitted)
      and (
        submitted[idx] == exp
        or normalize_answer_value(submitted[idx], collapse_hyphens=True)
        == normalize_answer_value(exp, collapse_hyphens=True)
      )
    )
    is_exact = len(submitted) == len(multi_blank_expected) and matched == len(multi_blank_expected)
    credit = Decimal(matched) / Decimal(len(multi_blank_expected))
    return ObjectiveEvaluation(is_correct=is_exact, credit=credit)

  answer_keys = _single_value_answer_keys(opts, sample_answer)
  if not answer_keys:
    return ObjectiveEvaluation(is_correct=None, credit=None)

  norm_user = normalize_answer_value(user_answer_text)
  norm_user_no_hyphen = normalize_answer_value(user_answer_text, collapse_hyphens=True)
  if not norm_user:
    return ObjectiveEvaluation(is_correct=False, credit=Decimal("0"))

  matched = norm_user in answer_keys or norm_user_no_hyphen in answer_keys
  return ObjectiveEvaluation(
    is_correct=matched,
    credit=Decimal("1") if matched else Decimal("0"),
  )


def round_ielts_band(score: Decimal | float) -> Decimal:
  dec = Decimal(str(score))
  clamped = max(Decimal("0.0"), min(Decimal("9.0"), dec))
  doubled = (clamped * Decimal("2")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
  return (doubled / Decimal("2")).quantize(Decimal("0.5"))


def round_pte_score(score: Decimal | float) -> Decimal:
  dec = Decimal(str(score))
  clamped = max(Decimal("10"), min(Decimal("90"), dec))
  return clamped.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def normalize_exam_score(score: Decimal | float, test_type: str) -> Decimal:
  if test_type.upper() == "IELTS":
    return round_ielts_band(score)
  return round_pte_score(score)


def compute_ielts_writing_score(task_scores: list[tuple[int | None, Decimal]]) -> Decimal:
  if not task_scores:
    return Decimal("0.0")
  by_order = {order: score for order, score in task_scores if order is not None}
  if 1 in by_order and 2 in by_order and len(task_scores) == 2:
    weighted = (by_order[1] * Decimal("1") + by_order[2] * Decimal("2")) / Decimal("3")
    return round_ielts_band(weighted)
  avg = sum((score for _, score in task_scores), Decimal("0")) / Decimal(len(task_scores))
  return round_ielts_band(avg)


def pte_item_score_from_credit(credit: Decimal) -> Decimal:
  clamped = max(Decimal("0"), min(Decimal("1"), credit))
  return Decimal("10") + (clamped * Decimal("80"))

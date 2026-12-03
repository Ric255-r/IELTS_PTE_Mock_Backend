from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import re

from app.models import MockTests, TestQuestions, TestSections
from app.services.ai.providers import get_default_ai_provider
from app.services.ai.retry import RetryService
from app.services.ai.service import AIService
from app.services.audio import get_default_audio_recommendation_service
from app.services.mock_tests.generators import (
  GenerationContext,
  ListeningGenerator,
  PTEListeningGenerator,
  PTEReadingGenerator,
  PTESpeakingWritingGenerator,
  ReadingGenerator,
  SectionGenerationError,
  SpeakingGenerator,
  WritingGenerator,
)

IELTS_REQUIRED_SECTION_TYPES = ["LISTENING", "READING", "WRITING", "SPEAKING"]
PTE_REQUIRED_SECTION_TYPES = ["SPEAKING_WRITING", "READING", "LISTENING"]
ProgressCallback = Callable[[str, int], Awaitable[None]]

_CLEAN_WORDS_RE = re.compile(r"[^\w\s]")


@dataclass
class MockTestGenerationResult:
  mock_test: MockTests
  generated_sections: list[str] = field(default_factory=list)
  failed_sections: dict[str, str] = field(default_factory=dict)
  quality_errors: list[str] = field(default_factory=list)


class MockTestService:
  def __init__(self, ai_service: AIService | None = None) -> None:
    self.ai_service = ai_service or AIService(
      get_default_ai_provider(), RetryService(max_attempts=3, base_delay_seconds=1.0)
    )
    self.audio_service = get_default_audio_recommendation_service(self.ai_service)

  def _build_generators(self, test_type: str):
    if test_type == "PTE":
      return [
        PTESpeakingWritingGenerator(self.ai_service),
        PTEReadingGenerator(self.ai_service),
        PTEListeningGenerator(self.ai_service),
      ]
    return [
      ListeningGenerator(self.ai_service, self.audio_service),
      ReadingGenerator(self.ai_service),
      WritingGenerator(self.ai_service),
      SpeakingGenerator(self.ai_service),
    ]

  async def generate_mock_test(
    self,
    test_type: str = "IELTS",
    difficulty: str = "MEDIUM",
    topic: str | None = None,
    owner_user_id: int | None = None,
    progress_callback: ProgressCallback | None = None,
  ) -> MockTestGenerationResult:
    test_type = test_type.upper()
    difficulty = difficulty.upper()
    await self._emit_progress(progress_callback, "Creating mock test package", 3)
    mock_test = await MockTests.create(
      title=self._build_title(test_type, difficulty, topic),
      owner_user_id=owner_user_id,
      test_type=test_type,
      total_duration_minutes=165 if test_type == "IELTS" else 131,
      is_active=False,
      generation_status="GENERATING",
      generation_error=None,
    )
    context = GenerationContext(
      mock_test=mock_test, test_type=test_type, difficulty=difficulty, topic=topic
    )
    result = MockTestGenerationResult(mock_test=mock_test)
    generators = self._build_generators(test_type)

    for index, generator in enumerate(generators, start=1):
      section_label = generator.section_type.replace("_", " ").title()
      start_progress = 5 + round(((index - 1) / max(len(generators), 1)) * 75)
      await self._emit_progress(progress_callback, f"Generating {section_label}", start_progress)
      try:
        await generator.generate(context)
        result.generated_sections.append(generator.section_type)
      except Exception as exc:
        result.failed_sections[generator.section_type] = str(exc)
        await self._record_failed_section(
          context=context,
          section_type=generator.section_type,
          duration_minutes=generator.duration_minutes,
          order_number=generator.order_number,
          exc=exc,
        )
      end_progress = 5 + round((index / max(len(generators), 1)) * 75)
      await self._emit_progress(progress_callback, f"Completed {section_label}", end_progress)

    await self._emit_progress(progress_callback, "Validating generated package", 88)
    result.quality_errors = await self._validate_generated_package(mock_test, test_type)
    await self._finalize_generation_status(mock_test, result)
    result.mock_test = await MockTests.get(id=mock_test.id)
    await self._emit_progress(
      progress_callback,
      "Mock test is ready" if result.mock_test.generation_status == "READY" else "Mock test validation failed",
      100,
    )
    return result

  async def _emit_progress(self, callback: ProgressCallback | None, step: str, percent: int) -> None:
    if callback:
      await callback(step, max(0, min(100, percent)))

  async def _record_failed_section(
    self,
    *,
    context: GenerationContext,
    section_type: str,
    duration_minutes: int,
    order_number: int,
    exc: Exception,
  ) -> None:
    message = str(exc) if isinstance(exc, SectionGenerationError) else str(exc)
    await TestSections.create(
      mock_test=context.mock_test,
      section_type=section_type,
      instructions=f"GENERATION_FAILED: {message}",
      duration_minutes=duration_minutes,
      order_number=order_number,
    )

  async def _validate_generated_package(self, mock_test: MockTests, test_type: str) -> list[str]:
    errors: list[str] = []
    sections = await TestSections.filter(mock_test_id=mock_test.id).order_by("order_number")
    section_by_type = {section.section_type: section for section in sections}
    required_sections = PTE_REQUIRED_SECTION_TYPES if test_type == "PTE" else IELTS_REQUIRED_SECTION_TYPES

    for section_type in required_sections:
      section = section_by_type.get(section_type)
      if not section:
        errors.append(f"Missing {section_type} section")
        continue
      if section.instructions and section.instructions.startswith("GENERATION_FAILED:"):
        errors.append(f"{section_type} generation failed")

    if test_type == "PTE":
      await self._validate_pte_package(section_by_type, errors)
    else:
      await self._validate_ielts_package(section_by_type, errors)

    await self._validate_semantic_quality(mock_test, test_type, errors)
    return errors

  async def _validate_ielts_package(self, section_by_type: dict[str, TestSections], errors: list[str]) -> None:
    listening = section_by_type.get("LISTENING")
    if listening and not (listening.instructions or "").startswith("GENERATION_FAILED:"):
      listening_questions = await TestQuestions.filter(section_id=listening.id).exclude(audio_source_id=None).count()
      if listening_questions != 40:
        errors.append(f"Listening must contain 40 audio-linked questions, got {listening_questions}")

    reading = section_by_type.get("READING")
    if reading and not (reading.instructions or "").startswith("GENERATION_FAILED:"):
      reading_questions = await TestQuestions.filter(section_id=reading.id).exclude(reading_passage_id=None).count()
      if reading_questions != 40:
        errors.append(f"Reading must contain 40 passage-linked questions, got {reading_questions}")

    writing = section_by_type.get("WRITING")
    if writing and not (writing.instructions or "").startswith("GENERATION_FAILED:"):
      writing_questions = await TestQuestions.filter(section_id=writing.id).exclude(writing_task_id=None).count()
      if writing_questions < 2:
        errors.append(f"Writing must contain Task 1 and Task 2, got {writing_questions}")

    speaking = section_by_type.get("SPEAKING")
    if speaking and not (speaking.instructions or "").startswith("GENERATION_FAILED:"):
      speaking_questions = await TestQuestions.filter(section_id=speaking.id).exclude(speaking_prompt_id=None).count()
      if speaking_questions < 3:
        errors.append(f"Speaking must contain Parts 1, 2, and 3, got {speaking_questions}")

  async def _validate_pte_package(self, section_by_type: dict[str, TestSections], errors: list[str]) -> None:
    speaking_writing = section_by_type.get("SPEAKING_WRITING")
    if speaking_writing and not (speaking_writing.instructions or "").startswith("GENERATION_FAILED:"):
      count = await TestQuestions.filter(section_id=speaking_writing.id).count()
      if count < 7:
        errors.append(f"PTE Speaking & Writing must contain at least 7 items, got {count}")
      audio_count = await TestQuestions.filter(section_id=speaking_writing.id).exclude(speaking_prompt_id=None).count()
      writing_count = await TestQuestions.filter(section_id=speaking_writing.id).exclude(writing_task_id=None).count()
      if audio_count < 5:
        errors.append(f"PTE Speaking & Writing must contain at least 5 speaking/audio items, got {audio_count}")
      if writing_count < 2:
        errors.append(f"PTE Speaking & Writing must contain at least 2 writing items, got {writing_count}")

      repeat_items = await TestQuestions.filter(
        section_id=speaking_writing.id, question_type="REPEAT_SENTENCE"
      )
      for item in repeat_items:
        if not item.audio_source_id:
          errors.append(f"PTE REPEAT_SENTENCE question {item.id} must be linked to generated audio")

    reading = section_by_type.get("READING")
    if reading and not (reading.instructions or "").startswith("GENERATION_FAILED:"):
      count = await TestQuestions.filter(section_id=reading.id).count()
      if count < 6:
        errors.append(f"PTE Reading must contain at least 6 items, got {count}")

    listening = section_by_type.get("LISTENING")
    if listening and not (listening.instructions or "").startswith("GENERATION_FAILED:"):
      count = await TestQuestions.filter(section_id=listening.id).count()
      audio_count = await TestQuestions.filter(section_id=listening.id).exclude(audio_source_id=None).count()
      if count < 7:
        errors.append(f"PTE Listening must contain at least 7 items, got {count}")
      if audio_count != count:
        errors.append("PTE Listening items must be linked to generated audio")

  async def _validate_semantic_quality(self, mock_test: MockTests, test_type: str, errors: list[str]) -> None:
    questions = await TestQuestions.filter(section__mock_test_id=mock_test.id).prefetch_related(
      "section", "reading_passage", "audio_source"
    )
    seen_pairs: set[tuple[str, str]] = set()
    unsupported_reading_count = 0
    unsupported_listening_count = 0

    for question in questions:
      normalized_text = " ".join(question.question_text.lower().split())
      # Prompt-only generic instructions like REPEAT_SENTENCE / WRITE_FROM_DICTATION legitimately share prompt text
      if question.question_type not in {
        "REPEAT_SENTENCE",
        "WRITE_FROM_DICTATION",
        "DESCRIBE_IMAGE",
        "REORDER_PARAGRAPH",
        "SELECT_MISSING_WORD",
      }:
        pair_key = (question.section.section_type, normalized_text)
        if pair_key in seen_pairs:
          errors.append(f"Duplicate question text detected in {question.section.section_type}")
        seen_pairs.add(pair_key)

      options = question.options or {}
      response_mode = str(options.get("response_mode") or options.get("metadata", {}).get("response_mode") or "")
      if options.get("choices"):
        choices = options.get("choices") or []
        normalized_choices = [" ".join(str(choice).lower().split()) for choice in choices]
        if len(normalized_choices) != len(set(normalized_choices)):
          errors.append(f"Duplicate choices detected for question {question.id}")

      if question.reading_passage_id and question.sample_answer and response_mode == "text":
        answer_tokens = self._important_tokens(question.sample_answer)
        passage_text = self._clean_text(
          question.reading_passage.passage_text if question.reading_passage else ""
        )
        if answer_tokens and not self._tokens_supported_by_text(answer_tokens, passage_text):
          unsupported_reading_count += 1

      if (
        question.audio_source_id
        and question.sample_answer
        and response_mode == "text"
        and question.question_type != "SELECT_MISSING_WORD"
      ):
        answer_tokens = self._important_tokens(question.sample_answer)
        transcript = self._clean_text(question.audio_source.transcript if question.audio_source else "")
        if answer_tokens and not self._tokens_supported_by_text(answer_tokens, transcript):
          unsupported_listening_count += 1

      if question.question_type == "DESCRIBE_IMAGE":
        if not options.get("visual_image_url"):
          errors.append(f"Describe Image question {question.id} has no rendered visual_image_url")

    if unsupported_reading_count > 3:
      errors.append(
        f"{unsupported_reading_count} Reading short/completion answers do not appear grounded in their passage"
      )
    if unsupported_listening_count > 3:
      errors.append(
        f"{unsupported_listening_count} Listening short/completion answers do not appear grounded in their transcript"
      )

    if test_type == "IELTS":
      await self._validate_ielts_semantic_distribution(mock_test, errors)

  async def _validate_ielts_semantic_distribution(self, mock_test: MockTests, errors: list[str]) -> None:
    reading_questions = await TestQuestions.filter(
      section__mock_test_id=mock_test.id, section__section_type="READING"
    )
    if reading_questions:
      question_types = {question.question_type for question in reading_questions}
      if len(question_types) < 3:
        errors.append("IELTS Reading must contain at least 3 different question types")

    listening_questions = await TestQuestions.filter(
      section__mock_test_id=mock_test.id, section__section_type="LISTENING"
    )
    if listening_questions:
      listening_types = {question.question_type for question in listening_questions}
      if len(listening_types) < 2:
        errors.append("IELTS Listening must contain at least 2 different question types")

  def _clean_text(self, value: str) -> str:
    return " ".join(_CLEAN_WORDS_RE.sub(" ", (value or "").lower()).split())

  def _important_tokens(self, value: str) -> list[str]:
    cleaned = self._clean_text(value.replace("|", " "))
    return [
      token
      for token in cleaned.split()
      if len(token) >= 4 and token not in {"true", "false", "given", "not", "none"}
    ][:5]

  def _tokens_supported_by_text(self, tokens: list[str], cleaned_source: str) -> bool:
    for token in tokens:
      stem = token[:5] if len(token) >= 6 else token
      if token in cleaned_source or stem in cleaned_source:
        return True
    return False

  async def _finalize_generation_status(
    self, mock_test: MockTests, result: MockTestGenerationResult
  ) -> None:
    problems = list(result.quality_errors)
    problems.extend(f"{section}: {reason}" for section, reason in result.failed_sections.items())

    sections = await TestSections.filter(mock_test_id=mock_test.id)
    valid_durations = [
      sec.duration_minutes
      for sec in sections
      if not (sec.instructions or "").startswith("GENERATION_FAILED:")
    ]
    if valid_durations:
      mock_test.total_duration_minutes = sum(valid_durations)

    if not problems:
      mock_test.generation_status = "READY"
      mock_test.generation_error = None
      mock_test.is_active = True
    elif result.generated_sections:
      mock_test.generation_status = "PARTIAL_FAILED"
      mock_test.generation_error = "\n".join(problems)
      mock_test.is_active = False
    else:
      mock_test.generation_status = "FAILED"
      mock_test.generation_error = "\n".join(problems)
      mock_test.is_active = False
    await mock_test.save()

  def _build_title(self, test_type: str, difficulty: str, topic: str | None) -> str:
    topic_part = topic.strip().title() if topic else "Academic Skills"
    return f"{test_type} {difficulty.title()} Mock Test - {topic_part}"

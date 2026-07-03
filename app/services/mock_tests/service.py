from dataclasses import dataclass, field

from app.models import MockTests, TestSections
from app.services.ai.providers import get_default_ai_provider
from app.services.ai.retry import RetryService
from app.services.ai.service import AIService
from app.services.audio import get_default_audio_recommendation_service
from app.services.mock_tests.generators import (
  GenerationContext,
  ListeningGenerator,
  ReadingGenerator,
  SectionGenerationError,
  SpeakingGenerator,
  WritingGenerator,
)


@dataclass
class MockTestGenerationResult:
  mock_test: MockTests
  generated_sections: list[str] = field(default_factory=list)
  failed_sections: dict[str, str] = field(default_factory=dict)


class MockTestService:
  def __init__(self, ai_service: AIService | None = None) -> None:
    self.ai_service = ai_service or AIService(
      get_default_ai_provider(), RetryService(max_attempts=3, base_delay_seconds=1.0)
    )
    audio_service = get_default_audio_recommendation_service(self.ai_service)
    self.generators = [
      ListeningGenerator(self.ai_service, audio_service),
      ReadingGenerator(self.ai_service),
      WritingGenerator(self.ai_service),
      SpeakingGenerator(self.ai_service),
    ]

  async def generate_mock_test(
    self, test_type: str = "IELTS", difficulty: str = "MEDIUM", topic: str | None = None
  ) -> MockTestGenerationResult:
    test_type = test_type.upper()
    difficulty = difficulty.upper()
    mock_test = await MockTests.create(
      title=self._build_title(test_type, difficulty, topic),
      test_type=test_type,
      total_duration_minutes=120 if test_type == "IELTS" else 180,
      is_active=True,
    )
    context = GenerationContext(
      mock_test=mock_test, test_type=test_type, difficulty=difficulty, topic=topic
    )
    result = MockTestGenerationResult(mock_test=mock_test)

    for generator in self.generators:
      try:
        await generator.generate(context)
        result.generated_sections.append(generator.section_type)
      except Exception as exc:
        result.failed_sections[generator.section_type] = str(exc)
        await self._record_failed_section(context, generator.section_type, str(exc))

    return result

  async def _record_failed_section(
    self, context: GenerationContext, section_type: str, reason: str
  ) -> None:
    if section_type == "LISTENING" and isinstance(reason, SectionGenerationError):
      message = str(reason)
    else:
      message = reason
    await TestSections.create(
      mock_test=context.mock_test,
      section_type=section_type,
      instructions=f"GENERATION_FAILED: {message}",
      duration_minutes={
        "LISTENING": 30,
        "READING": 60,
        "WRITING": 60,
        "SPEAKING": 15,
      }.get(section_type, 30),
      order_number={
        "LISTENING": 1,
        "READING": 2,
        "WRITING": 3,
        "SPEAKING": 4,
      }.get(section_type, 99),
    )

  def _build_title(self, test_type: str, difficulty: str, topic: str | None) -> str:
    topic_part = topic.strip().title() if topic else "Academic Skills"
    return f"{test_type} {difficulty.title()} Mock Test - {topic_part}"


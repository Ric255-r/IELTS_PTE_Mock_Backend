from dataclasses import dataclass
from typing import Any

from app.models import (
  MockTests,
  ReadingPassages,
  SpeakingPrompts,
  TestQuestions,
  TestSections,
  WritingTasks,
)
from app.prompts.listening import build_listening_prompt
from app.prompts.reading import build_reading_prompt
from app.prompts.speaking import build_speaking_prompt
from app.prompts.writing import build_writing_prompt
from app.schemas.ai.mock_test_generation import (
  AIQuestion,
  ListeningAIResponse,
  ReadingAIResponse,
  SpeakingAIResponse,
  WritingAIResponse,
)
from app.services.ai.service import AIService
from app.services.audio import AudioRecommendationRequest, AudioRecommendationService
from app.services.visuals import VisualRenderService

SYSTEM_PROMPT = (
  "You are a senior IELTS and PTE Academic test designer. "
  "Return only valid JSON matching the requested schema."
)


@dataclass(frozen=True)
class GenerationContext:
  mock_test: MockTests
  test_type: str
  difficulty: str
  topic: str | None = None


class SectionGenerationError(Exception):
  pass


class BaseSectionGenerator:
  section_type: str
  duration_minutes: int
  order_number: int

  def __init__(self, ai_service: AIService, visual_service: VisualRenderService | None = None) -> None:
    self.ai_service = ai_service
    self.visual_service = visual_service or VisualRenderService()

  async def create_section(self, context: GenerationContext, instructions: str | None) -> TestSections:
    return await TestSections.create(
      mock_test=context.mock_test,
      section_type=self.section_type,
      instructions=instructions,
      duration_minutes=self.duration_minutes,
      order_number=self.order_number,
    )

  def _question_options(self, question: AIQuestion) -> dict[str, Any] | None:
    if question.choices:
      return {
        "choices": question.choices,
        "correct_answer": question.correct_answer,
        "metadata": question.metadata,
      }
    return {"correct_answer": question.correct_answer, "metadata": question.metadata}

  def _visual_spec_from_question(self, question: AIQuestion) -> dict[str, Any] | None:
    if question.visual_spec:
      return question.visual_spec
    metadata_visual = question.metadata.get("visual_spec") if question.metadata else None
    return metadata_visual if isinstance(metadata_visual, dict) else None

  def _attach_visual_options(
    self, options: dict[str, Any] | None, visual_spec: dict[str, Any] | None
  ) -> dict[str, Any] | None:
    if not visual_spec:
      return options

    merged_options = dict(options or {})
    merged_options["visual_spec"] = visual_spec
    try:
      visual_url = self.visual_service.render_to_url(visual_spec)
      if visual_url:
        merged_options["visual_image_url"] = visual_url
    except Exception as exc:
      merged_options["visual_render_error"] = str(exc)
    return merged_options


class ReadingGenerator(BaseSectionGenerator):
  section_type = "READING"
  duration_minutes = 60
  order_number = 2

  async def generate(self, context: GenerationContext) -> TestSections:
    prompt = build_reading_prompt(context.test_type, context.difficulty, context.topic)
    payload: ReadingAIResponse = await self.ai_service.generate_schema(
      prompt,
      ReadingAIResponse,
      system_prompt=SYSTEM_PROMPT,
      temperature=0.45,
    )
    section = await self.create_section(context, payload.instructions)
    total_questions = sum(len(passage.questions) for passage in payload.passages)
    max_visual_questions = total_questions // 4
    rendered_visual_count = 0
    order_number = 1
    for passage in sorted(payload.passages, key=lambda item: item.passage_number):
      stored_passage = await ReadingPassages.create(
        mock_test=context.mock_test,
        title=passage.title,
        passage_text=passage.passage_text,
        passage_number=passage.passage_number,
        topic=passage.topic,
        word_count=len(passage.passage_text.split()),
      )
      for question in passage.questions:
        options = self._question_options(question)
        visual_spec = self._visual_spec_from_question(question)
        if visual_spec and rendered_visual_count < max_visual_questions:
          options = self._attach_visual_options(options, visual_spec)
          if options and options.get("visual_image_url"):
            rendered_visual_count += 1
        await TestQuestions.create(
          section=section,
          reading_passage=stored_passage,
          question_type=question.question_type.value,
          question_text=question.question_text,
          sample_answer=None if question.choices else question.correct_answer,
          options=options,
          order_number=order_number,
        )
        order_number += 1
    return section


class ListeningGenerator(BaseSectionGenerator):
  section_type = "LISTENING"
  duration_minutes = 30
  order_number = 1

  def __init__(self, ai_service: AIService, audio_service: AudioRecommendationService) -> None:
    super().__init__(ai_service)
    self.audio_service = audio_service

  async def generate(self, context: GenerationContext) -> TestSections:
    audio_source = await self.audio_service.recommend(
      AudioRecommendationRequest(
        topic=context.topic,
        duration_seconds=900,
        difficulty=context.difficulty,
        language="en",
      )
    )
    if not audio_source or not audio_source.transcript:
      raise SectionGenerationError(
        "No suitable AudioSource with transcript is available for Listening generation"
      )
    prompt = build_listening_prompt(
      context.test_type,
      context.difficulty,
      audio_source.title,
      audio_source.topic,
      audio_source.transcript,
    )
    payload: ListeningAIResponse = await self.ai_service.generate_schema(
      prompt,
      ListeningAIResponse,
      system_prompt=SYSTEM_PROMPT,
      temperature=0.35,
    )
    section = await self.create_section(context, payload.instructions)
    order_number = 1
    for listening_part in sorted(payload.parts, key=lambda item: item.part_number):
      for question in listening_part.questions:
        options = self._question_options(question) or {}
        metadata = dict(options.get("metadata") or {})
        metadata.update(
          {
            "part_number": listening_part.part_number,
            "part_title": listening_part.title,
            "part_context": listening_part.context,
            "question_number": order_number,
          }
        )
        options["metadata"] = metadata
        await TestQuestions.create(
          section=section,
          audio_source=audio_source,
          question_type=question.question_type.value,
          question_text=question.question_text,
          media_url=audio_source.audio_url,
          sample_answer=None if question.choices else question.correct_answer,
          options=options,
          order_number=order_number,
        )
        order_number += 1
    return section


class WritingGenerator(BaseSectionGenerator):
  section_type = "WRITING"
  duration_minutes = 60
  order_number = 3

  async def generate(self, context: GenerationContext) -> TestSections:
    prompt = build_writing_prompt(context.test_type, context.difficulty, context.topic)
    payload: WritingAIResponse = await self.ai_service.generate_schema(
      prompt,
      WritingAIResponse,
      system_prompt=SYSTEM_PROMPT,
      temperature=0.45,
    )
    section = await self.create_section(context, payload.instructions)
    for task in sorted(payload.tasks, key=lambda item: item.task_number):
      stored_task = await WritingTasks.create(
        mock_test=context.mock_test,
        task_number=task.task_number,
        task_type=task.task_type,
        prompt_text=task.prompt_text,
        visual_description=task.visual_description,
        model_answer=task.model_answer,
        word_limit=task.word_limit,
      )
      question_text = task.prompt_text
      if task.visual_description:
        question_text = f"{task.prompt_text}\n\nVisual data: {task.visual_description}"
      await TestQuestions.create(
        section=section,
        writing_task=stored_task,
        question_type="ESSAY",
        question_text=question_text,
        sample_answer=task.model_answer,
        options=self._attach_visual_options(
          {"task_type": task.task_type, "word_limit": task.word_limit}, task.visual_spec
        ),
        order_number=task.task_number,
      )
    return section


class SpeakingGenerator(BaseSectionGenerator):
  section_type = "SPEAKING"
  duration_minutes = 15
  order_number = 4

  async def generate(self, context: GenerationContext) -> TestSections:
    prompt = build_speaking_prompt(context.test_type, context.difficulty, context.topic)
    payload: SpeakingAIResponse = await self.ai_service.generate_schema(
      prompt,
      SpeakingAIResponse,
      system_prompt=SYSTEM_PROMPT,
      temperature=0.45,
    )
    section = await self.create_section(context, payload.instructions)
    for index, speaking_prompt in enumerate(payload.prompts, start=1):
      stored_prompt = await SpeakingPrompts.create(
        mock_test=context.mock_test,
        part_number=speaking_prompt.part_number,
        prompt_type=speaking_prompt.prompt_type,
        prompt_text=speaking_prompt.prompt_text,
        follow_up_questions=speaking_prompt.follow_up_questions,
        preparation_seconds=speaking_prompt.preparation_seconds,
        speaking_seconds=speaking_prompt.speaking_seconds,
      )
      follow_ups = "\n".join(f"- {item}" for item in speaking_prompt.follow_up_questions)
      question_text = speaking_prompt.prompt_text
      if follow_ups:
        question_text = f"{question_text}\n\nFollow-up questions:\n{follow_ups}"
      await TestQuestions.create(
        section=section,
        speaking_prompt=stored_prompt,
        question_type="SPEAKING",
        question_text=question_text,
        options={
          "part_number": speaking_prompt.part_number,
          "prompt_type": speaking_prompt.prompt_type,
          "preparation_seconds": speaking_prompt.preparation_seconds,
          "speaking_seconds": speaking_prompt.speaking_seconds,
        },
        order_number=index,
      )
    return section







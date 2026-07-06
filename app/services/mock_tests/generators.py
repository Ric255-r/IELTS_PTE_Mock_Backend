from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import uuid4

from app.core.config import BASE_DIR
from app.models import (
  AudioSources,
  MockTests,
  ReadingPassages,
  SpeakingPrompts,
  TestQuestions,
  TestSections,
  WritingTasks,
)
from app.prompts.listening import build_listening_prompt
from app.prompts.pte import build_pte_mock_test_prompt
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
from app.schemas.ai.pte_generation import PTEMockTestAIResponse, PTEQuestionPayload
from app.services.ai.service import AIService
from app.services.audio import AudioRecommendationRequest, AudioRecommendationService
from app.services.visuals import VisualRenderService

try:
  import edge_tts
except ImportError:  # pragma: no cover
  edge_tts = None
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



def _split_text_evenly(text: str, parts: int) -> list[str]:
  words = text.split()
  if not words:
    return [""] * parts
  chunk_size = max(1, len(words) // parts)
  chunks = []
  for index in range(parts):
    start = index * chunk_size
    end = None if index == parts - 1 else (index + 1) * chunk_size
    chunks.append(" ".join(words[start:end]).strip())
  return chunks


async def _create_tts_audio_source(
  base_source: AudioSources,
  *,
  title: str,
  transcript: str,
  metadata: dict[str, Any],
) -> AudioSources:
  if edge_tts is None:
    return base_source

  storage_dir = BASE_DIR / "storage" / "listening_generated"
  storage_dir.mkdir(parents=True, exist_ok=True)
  filename = f"listening_part_{uuid4().hex}.mp3"
  output_path = storage_dir / filename
  voice = str((base_source.metadata or {}).get("voice") or "en-US-JennyNeural")
  communicate = edge_tts.Communicate(transcript or base_source.transcript or title, voice=voice)
  await communicate.save(str(output_path))

  duration_seconds = max(10, int((len((transcript or "").split()) / 135) * 60))
  return await AudioSources.create(
    title=title,
    topic=base_source.topic,
    source="TTS_GENERATED_SEGMENT",
    source_url=base_source.source_url,
    audio_url=f"/storage/listening_generated/{filename}",
    transcript=transcript,
    transcript_source=base_source.transcript_source,
    duration_seconds=duration_seconds,
    accent=base_source.accent,
    cefr_level=base_source.cefr_level,
    ielts_band=base_source.ielts_band or Decimal("6.5"),
    language=base_source.language,
    license=base_source.license,
    metadata={**(base_source.metadata or {}), **metadata, "parent_audio_source_id": base_source.id},
    is_active=True,
  )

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
    sorted_parts = sorted(payload.parts, key=lambda item: item.part_number)
    transcript_chunks = _split_text_evenly(audio_source.transcript, len(sorted_parts))
    part_audio_sources: dict[int, AudioSources] = {}
    for index, listening_part in enumerate(sorted_parts):
      part_audio_sources[listening_part.part_number] = await _create_tts_audio_source(
        audio_source,
        title=f"{audio_source.title} - {listening_part.title}",
        transcript=transcript_chunks[index] if index < len(transcript_chunks) else audio_source.transcript,
        metadata={"segment_type": "IELTS_LISTENING_PART", "part_number": listening_part.part_number},
      )

    order_number = 1
    for listening_part in sorted_parts:
      part_audio_source = part_audio_sources.get(listening_part.part_number, audio_source)
      for question in listening_part.questions:
        options = self._question_options(question) or {}
        metadata = dict(options.get("metadata") or {})
        metadata.update(
          {
            "part_number": listening_part.part_number,
            "part_title": listening_part.title,
            "part_context": listening_part.context,
            "question_number": order_number,
            "response_mode": "single_choice" if question.choices else "text",
          }
        )
        options["metadata"] = metadata
        if question.choices:
          options["response_mode"] = "single_choice"
        else:
          options["response_mode"] = "text"
        await TestQuestions.create(
          section=section,
          audio_source=part_audio_source,
          question_type=question.question_type.value,
          question_text=question.question_text,
          media_url=part_audio_source.audio_url,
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
          {"task_type": task.task_type, "word_limit": task.word_limit, "response_mode": "essay"},
          task.visual_spec,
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
          "response_mode": "audio",
        },
        order_number=index,
      )
    return section


class PTEMockTestGenerator(BaseSectionGenerator):
  section_type = "PTE"
  duration_minutes = 131
  order_number = 1

  def __init__(self, ai_service: AIService, audio_service: AudioRecommendationService) -> None:
    super().__init__(ai_service)
    self.audio_service = audio_service

  async def generate(self, context: GenerationContext) -> list[TestSections]:
    audio_source = await self.audio_service.recommend(
      AudioRecommendationRequest(
        topic=context.topic,
        duration_seconds=1200,
        difficulty=context.difficulty,
        language="en",
      )
    )
    if not audio_source or not audio_source.transcript:
      raise SectionGenerationError(
        "No suitable AudioSource with transcript is available for PTE Listening generation"
      )

    prompt = build_pte_mock_test_prompt(context.difficulty, context.topic, audio_source.transcript)
    payload: PTEMockTestAIResponse = await self.ai_service.generate_schema(
      prompt,
      PTEMockTestAIResponse,
      system_prompt=SYSTEM_PROMPT,
      temperature=0.4,
    )

    sections: list[TestSections] = []
    for section_index, pte_section in enumerate(payload.sections, start=1):
      section = await TestSections.create(
        mock_test=context.mock_test,
        section_type=pte_section.section_type,
        instructions=pte_section.instructions,
        duration_minutes=pte_section.duration_minutes,
        order_number=section_index,
      )
      sections.append(section)
      for question_index, question in enumerate(pte_section.questions, start=1):
        await self._create_pte_question(
          context=context,
          section=section,
          question=question,
          audio_source=audio_source if pte_section.section_type == "LISTENING" else None,
          order_number=question_index,
        )
    return sections

  async def _create_pte_question(
    self,
    context: GenerationContext,
    section: TestSections,
    question: PTEQuestionPayload,
    audio_source,
    order_number: int,
  ) -> None:
    options = self._pte_question_options(question)
    writing_task = None
    speaking_prompt = None

    if question.response_mode == "essay":
      writing_task = await WritingTasks.create(
        mock_test=context.mock_test,
        task_number=order_number,
        task_type=question.question_type.value,
        prompt_text=question.question_text,
        visual_description=None,
        model_answer=question.model_answer or "",
        word_limit=question.word_limit or 200,
      )

    if question.response_mode == "audio":
      speaking_prompt = await SpeakingPrompts.create(
        mock_test=context.mock_test,
        part_number=order_number,
        prompt_type=question.question_type.value,
        prompt_text=question.question_text,
        follow_up_questions=[],
        preparation_seconds=question.preparation_seconds,
        speaking_seconds=question.response_seconds,
      )
    item_audio_source = audio_source
    if audio_source and section.section_type == "LISTENING":
      chunks = _split_text_evenly(audio_source.transcript or "", 12)
      transcript = chunks[(order_number - 1) % len(chunks)] if chunks else audio_source.transcript
      item_audio_source = await _create_tts_audio_source(
        audio_source,
        title=f"{audio_source.title} - PTE Listening Item {order_number}",
        transcript=transcript,
        metadata={
          "segment_type": "PTE_LISTENING_ITEM",
          "question_type": question.question_type.value,
          "question_number": order_number,
        },
      )

    await TestQuestions.create(
      section=section,
      audio_source=item_audio_source,
      writing_task=writing_task,
      speaking_prompt=speaking_prompt,
      question_type=question.question_type.value,
      question_text=question.question_text,
      media_url=item_audio_source.audio_url if item_audio_source else None,
      sample_answer=self._sample_answer(question),
      options=options,
      order_number=order_number,
    )

  def _pte_question_options(self, question: PTEQuestionPayload) -> dict[str, Any]:
    metadata = dict(question.metadata or {})
    metadata.update(
      {
        "question_type": question.question_type.value,
        "response_mode": question.response_mode,
        "preparation_seconds": question.preparation_seconds,
        "response_seconds": question.response_seconds,
      }
    )
    options: dict[str, Any] = {
      "response_mode": question.response_mode,
      "metadata": metadata,
    }
    if question.choices:
      options["choices"] = question.choices
    if question.correct_answer is not None:
      options["correct_answer"] = question.correct_answer
      if isinstance(question.correct_answer, list):
        options["correct_answers"] = question.correct_answer
    if question.accepted_answers:
      options["accepted_answers"] = question.accepted_answers
    if question.reorder_items:
      options["reorder_items"] = question.reorder_items
    if question.correct_order:
      options["correct_order"] = question.correct_order
    if question.word_limit:
      options["word_limit"] = question.word_limit
    if question.model_answer:
      options["model_answer"] = question.model_answer

    return self._attach_visual_options(options, question.visual_spec) or options

  def _sample_answer(self, question: PTEQuestionPayload) -> str | None:
    if isinstance(question.correct_answer, str):
      return question.correct_answer
    if isinstance(question.correct_answer, list):
      return " | ".join(question.correct_answer)
    if question.correct_order:
      return " | ".join(question.correct_order)
    return question.model_answer



import asyncio
from dataclasses import dataclass
from decimal import Decimal
import logging
import re
from typing import Any
from uuid import uuid4

import requests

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
from app.prompts.listening import build_single_listening_part_prompt
from app.prompts.pte import PTE_SECTION_BATCH_COUNTS, build_pte_batch_prompt
from app.prompts.reading import build_single_reading_passage_prompt
from app.prompts.speaking import build_speaking_prompt
from app.prompts.writing import build_writing_prompt
from app.schemas.ai.mock_test_generation import (
  AIQuestion,
  SingleListeningPartAIResponse,
  SingleReadingPassageAIResponse,
  SpeakingAIResponse,
  WritingAIResponse,
)
from app.schemas.ai.pte_generation import (
  PTEQuestionBatchAIResponse,
  PTEQuestionPayload,
  PTEQuestionType,
)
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

logger = logging.getLogger(__name__)
_PART_SPLIT_RE = re.compile(r"(?im)^\s*(?:part|section)\s*([1-4])\b[^\n]*$")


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

  def __init__(
    self, ai_service: AIService, visual_service: VisualRenderService | None = None
  ) -> None:
    self.ai_service = ai_service
    self.visual_service = visual_service or VisualRenderService()

  async def create_section(
    self, context: GenerationContext, instructions: str | None
  ) -> TestSections:
    return await TestSections.create(
      mock_test=context.mock_test,
      section_type=self.section_type,
      instructions=instructions,
      duration_minutes=self.duration_minutes,
      order_number=self.order_number,
    )

  def _question_options(self, question: AIQuestion) -> dict[str, Any]:
    mode = "single_choice" if question.choices else "text"
    if question.choices:
      return {
        "choices": question.choices,
        "correct_answer": question.correct_answer,
        "response_mode": mode,
        "metadata": dict(question.metadata or {}),
      }
    return {
      "correct_answer": question.correct_answer,
      "response_mode": mode,
      "metadata": dict(question.metadata or {}),
    }

  def _visual_spec_from_question(self, question: AIQuestion) -> dict[str, Any] | None:
    if question.visual_spec:
      return question.visual_spec
    metadata_visual = (
      question.metadata.get("visual_spec") if question.metadata else None
    )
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


def _extract_listening_parts(audio_source: AudioSources) -> list[dict[str, Any]]:
  meta = audio_source.metadata if isinstance(audio_source.metadata, dict) else {}
  raw_parts = meta.get("parts")
  if isinstance(raw_parts, list) and len(raw_parts) == 4:
    valid_parts = []
    for idx, item in enumerate(raw_parts, start=1):
      if isinstance(item, dict) and str(item.get("transcript") or "").strip():
        valid_parts.append(
          {
            "part_number": int(item.get("part_number") or idx),
            "title": str(item.get("title") or f"Part {idx}"),
            "context": str(item.get("context") or f"Listening Part {idx}"),
            "transcript": str(item["transcript"]).strip(),
          }
        )
    if len(valid_parts) == 4:
      return sorted(valid_parts, key=lambda p: p["part_number"])

  full_text = (audio_source.transcript or "").strip()
  matches = list(_PART_SPLIT_RE.finditer(full_text))
  if len(matches) >= 4:
    extracted: list[dict[str, Any]] = []
    for idx in range(4):
      start = matches[idx].end()
      end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
      segment = full_text[start:end].strip()
      if segment:
        extracted.append(
          {
            "part_number": idx + 1,
            "title": matches[idx].group(0).strip() or f"Part {idx + 1}",
            "context": f"Section {idx + 1} of {audio_source.title}",
            "transcript": segment,
          }
        )
    if len(extracted) == 4:
      return extracted

  chunks = _split_text_evenly(full_text, 4)
  return [
    {
      "part_number": idx + 1,
      "title": f"Part {idx + 1}",
      "context": f"Part {idx + 1} - {audio_source.topic or 'Academic English'}",
      "transcript": chunks[idx],
    }
    for idx in range(4)
  ]


def _chunk_tts_text(text: str, max_chars: int = 180) -> list[str]:
  cleaned = " ".join((text or "").split())
  if not cleaned:
    return []
  chunks: list[str] = []
  current: list[str] = []
  current_len = 0
  for word in cleaned.split(" "):
    add_len = len(word) + (1 if current else 0)
    if current and current_len + add_len > max_chars:
      chunks.append(" ".join(current))
      current = [word]
      current_len = len(word)
    else:
      current.append(word)
      current_len += add_len
  if current:
    chunks.append(" ".join(current))
  return chunks


def _google_tts_save_sync(transcript: str, output_path: Any, voice: str) -> bool:
  tld = "com"
  voice_lower = (voice or "").lower()
  if "en-gb" in voice_lower:
    tld = "co.uk"
  elif "en-au" in voice_lower:
    tld = "com.au"
  elif "en-ca" in voice_lower:
    tld = "ca"

  chunks = _chunk_tts_text(transcript, max_chars=180)
  if not chunks:
    return False

  url = f"https://translate.google.{tld}/translate_tts"
  audio_bytes = bytearray()
  headers = {"User-Agent": "Mozilla/5.0"}
  for chunk in chunks:
    resp = requests.get(
      url,
      params={"ie": "UTF-8", "client": "tw-ob", "tl": "en", "q": chunk},
      headers=headers,
      timeout=15,
    )
    if resp.status_code != 200 or not resp.content:
      return False
    audio_bytes.extend(resp.content)

  if not audio_bytes:
    return False
  with open(output_path, "wb") as f:
    f.write(audio_bytes)
  return True


async def _synthesize_tts_mp3(
  transcript: str, voice: str = "en-US-JennyNeural"
) -> str | None:
  storage_dir = BASE_DIR / "storage" / "listening_generated"
  storage_dir.mkdir(parents=True, exist_ok=True)
  filename = f"listening_seg_{uuid4().hex}.mp3"
  output_path = storage_dir / filename

  if edge_tts is not None:
    try:
      communicate = edge_tts.Communicate(transcript, voice=voice)
      await communicate.save(str(output_path))
      if output_path.exists() and output_path.stat().st_size > 0:
        return f"/storage/listening_generated/{filename}"
    except Exception as exc:
      logger.warning("edge-tts failed (%s); falling back to HTTP TTS.", exc)

  try:
    ok = await asyncio.to_thread(_google_tts_save_sync, transcript, output_path, voice)
    if ok:
      return f"/storage/listening_generated/{filename}"
  except Exception as exc:
    logger.error("Fallback HTTP TTS also failed: %s", exc)
  return None


async def _create_tts_audio_source(
  base_source: AudioSources,
  *,
  title: str,
  transcript: str,
  metadata: dict[str, Any],
) -> AudioSources:
  voice = str((base_source.metadata or {}).get("voice") or "en-US-JennyNeural")
  spoken_text = (transcript or base_source.transcript or title).strip()
  audio_url = (
    await _synthesize_tts_mp3(spoken_text, voice=voice) or base_source.audio_url
  )

  duration_seconds = max(8, int((len(spoken_text.split()) / 135) * 60))
  return await AudioSources.create(
    title=title[:255],
    topic=base_source.topic,
    source="TTS_GENERATED_SEGMENT",
    source_url=base_source.source_url,
    audio_url=audio_url,
    transcript=spoken_text,
    transcript_source=base_source.transcript_source,
    duration_seconds=duration_seconds,
    accent=base_source.accent,
    cefr_level=base_source.cefr_level,
    ielts_band=base_source.ielts_band or Decimal("6.5"),
    language=base_source.language,
    license=base_source.license,
    metadata={
      **(base_source.metadata or {}),
      **metadata,
      "parent_audio_source_id": base_source.id,
    },
    is_active=True,
  )


async def _create_standalone_pte_audio_source(
  *,
  title: str,
  topic: str | None,
  transcript: str,
  difficulty: str,
  metadata: dict[str, Any],
  voice: str = "en-US-JennyNeural",
) -> AudioSources:
  spoken_text = transcript.strip()
  audio_url = await _synthesize_tts_mp3(spoken_text, voice=voice)
  if edge_tts is not None and not audio_url:
    raise SectionGenerationError(f"Failed to synthesize TTS audio for {title}")

  duration_seconds = max(5, int((len(spoken_text.split()) / 135) * 60))
  return await AudioSources.create(
    title=title[:255],
    topic=(topic or "PTE Academic")[:255],
    source="TTS_GENERATED_PTE_ITEM",
    source_url=None,
    audio_url=audio_url,
    transcript=spoken_text,
    transcript_source="AI_GENERATED_DEEPSEEK",
    duration_seconds=duration_seconds,
    accent="International English",
    cefr_level="B2",
    ielts_band=Decimal("6.5"),
    language="en",
    license="Generated original content for this application",
    metadata={
      "voice": voice,
      "generation_difficulty": difficulty,
      **metadata,
    },
    is_active=True,
  )


class ReadingGenerator(BaseSectionGenerator):
  section_type = "READING"
  duration_minutes = 60
  order_number = 2

  async def generate(self, context: GenerationContext) -> TestSections:
    passage_plan = [
      (1, 13, 1),
      (2, 13, 14),
      (3, 14, 27),
    ]
    generated_passages = []
    used_subtopics: list[str] = []

    for passage_num, q_count, start_q in passage_plan:
      prompt = build_single_reading_passage_prompt(
        test_type=context.test_type,
        difficulty=context.difficulty,
        passage_number=passage_num,
        question_count=q_count,
        start_question_number=start_q,
        topic=context.topic,
        excluded_subtopics=used_subtopics,
      )
      resp: SingleReadingPassageAIResponse = await self.ai_service.generate_schema(
        prompt,
        SingleReadingPassageAIResponse,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.45,
      )
      passage = resp.passage
      if len(passage.questions) != q_count:
        # Trim if slightly over, or raise to retry if fewer than requested
        if len(passage.questions) > q_count:
          passage.questions = passage.questions[:q_count]
        else:
          raise SectionGenerationError(
            f"Reading Passage {passage_num} returned {len(passage.questions)} questions, expected {q_count}"
          )
      passage.passage_number = passage_num
      generated_passages.append(passage)
      used_subtopics.append(passage.title)

    section = await self.create_section(
      context,
      "Read the three academic passages carefully and answer Questions 1-40 within 60 minutes.",
    )
    max_visual_questions = 6
    rendered_visual_count = 0
    order_number = 1

    for passage in generated_passages:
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
        options["metadata"].update(
          {
            "passage_number": passage.passage_number,
            "question_number": order_number,
            "response_mode": options["response_mode"],
          }
        )
        visual_spec = self._visual_spec_from_question(question)
        if visual_spec and rendered_visual_count < max_visual_questions:
          options = self._attach_visual_options(options, visual_spec) or options
          if options.get("visual_image_url"):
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

  def __init__(
    self, ai_service: AIService, audio_service: AudioRecommendationService
  ) -> None:
    super().__init__(ai_service)
    self.audio_service = audio_service

  async def generate(self, context: GenerationContext) -> TestSections:
    audio_source = await self.audio_service.recommend(
      AudioRecommendationRequest(
        topic=context.topic,
        duration_seconds=720,
        difficulty=context.difficulty,
        language="en",
        prefer_fresh=True,
        render_full_audio=False,
      )
    )
    if not audio_source or not audio_source.transcript:
      raise SectionGenerationError(
        "No suitable AudioSource with transcript is available for Listening generation"
      )

    structured_parts = _extract_listening_parts(audio_source)
    part_payloads = []
    part_audio_sources: dict[int, AudioSources] = {}

    for part_info in structured_parts:
      p_num = int(part_info["part_number"])
      p_title = str(part_info["title"])
      p_context = str(part_info["context"])
      p_transcript = str(part_info["transcript"])
      start_q = (p_num - 1) * 10 + 1

      part_audio_sources[p_num] = await _create_tts_audio_source(
        audio_source,
        title=f"{audio_source.title} - Part {p_num}",
        transcript=p_transcript,
        metadata={"segment_type": "IELTS_LISTENING_PART", "part_number": p_num},
      )

      part_prompt = build_single_listening_part_prompt(
        test_type=context.test_type,
        difficulty=context.difficulty,
        part_number=p_num,
        part_title=p_title,
        part_context=p_context,
        part_transcript=p_transcript,
        start_question_number=start_q,
      )
      part_resp: SingleListeningPartAIResponse = await self.ai_service.generate_schema(
        part_prompt,
        SingleListeningPartAIResponse,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.35,
      )
      part_data = part_resp.part
      part_data.part_number = p_num
      part_payloads.append(part_data)

    section = await self.create_section(
      context,
      "Listen carefully to each of the four recordings (played once) and answer Questions 1-40.",
    )

    order_number = 1
    for listening_part in sorted(part_payloads, key=lambda item: item.part_number):
      part_audio_source = part_audio_sources.get(
        listening_part.part_number, audio_source
      )
      for question in listening_part.questions:
        options = self._question_options(question)
        metadata = dict(options.get("metadata") or {})
        metadata.update(
          {
            "part_number": listening_part.part_number,
            "part_title": listening_part.title,
            "part_context": listening_part.context,
            "question_number": order_number,
            "response_mode": options["response_mode"],
          }
        )
        options["metadata"] = metadata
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
      options = self._attach_visual_options(
        {
          "task_type": task.task_type,
          "word_limit": task.word_limit,
          "response_mode": "essay",
        },
        task.visual_spec,
      ) or {
        "task_type": task.task_type,
        "word_limit": task.word_limit,
        "response_mode": "essay",
      }

      question_text = task.prompt_text
      if task.visual_description and not options.get("visual_image_url"):
        question_text = f"{task.prompt_text}\n\nVisual data: {task.visual_description}"

      await TestQuestions.create(
        section=section,
        writing_task=stored_task,
        question_type="ESSAY",
        question_text=question_text,
        sample_answer=task.model_answer,
        options=options,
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
      follow_ups = "\n".join(
        f"- {item}" for item in speaking_prompt.follow_up_questions
      )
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


class BasePTESectionGenerator(BaseSectionGenerator):
  VOICES = (
    "en-US-JennyNeural",
    "en-GB-RyanNeural",
    "en-AU-NatashaNeural",
    "en-CA-ClaraNeural",
  )

  SECTION_INSTRUCTIONS = {
    "SPEAKING_WRITING": "Complete all Speaking and Writing tasks within the allotted section time.",
    "READING": "Read each passage carefully and answer all PTE Reading items.",
    "LISTENING": "Listen carefully to each recording (played once) and answer each item.",
  }

  async def generate(self, context: GenerationContext) -> TestSections:
    batch_count = PTE_SECTION_BATCH_COUNTS.get(self.section_type, 3)
    all_questions: list[PTEQuestionPayload] = []
    instructions = self.SECTION_INSTRUCTIONS.get(
      self.section_type, f"Complete all {self.section_type} tasks."
    )

    for batch_idx in range(1, batch_count + 1):
      prompt = build_pte_batch_prompt(
        self.section_type, batch_idx, context.difficulty, context.topic
      )
      batch_resp: PTEQuestionBatchAIResponse = await self.ai_service.generate_schema(
        prompt,
        PTEQuestionBatchAIResponse,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.4,
      )
      if batch_idx == 1 and batch_resp.instructions:
        instructions = batch_resp.instructions
      all_questions.extend(batch_resp.questions)

    section = await TestSections.create(
      mock_test=context.mock_test,
      section_type=self.section_type,
      instructions=instructions,
      duration_minutes=self.duration_minutes,
      order_number=self.order_number,
    )

    for question_index, question in enumerate(all_questions, start=1):
      await self._create_pte_question(
        context=context,
        section=section,
        question=question,
        order_number=question_index,
      )
    return section

  async def _create_pte_question(
    self,
    *,
    context: GenerationContext,
    section: TestSections,
    question: PTEQuestionPayload,
    order_number: int,
  ) -> None:
    options = self._pte_question_options(question, order_number)
    if question.question_type == PTEQuestionType.DESCRIBE_IMAGE and not options.get(
      "visual_image_url"
    ):
      raise SectionGenerationError(
        f"Failed to render visual image for DESCRIBE_IMAGE item {order_number}: "
        f"{options.get('visual_render_error', 'unknown render error')}"
      )

    writing_task = None
    speaking_prompt = None
    item_audio_source = None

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

    if question.audio_script and question.audio_script.strip():
      voice = self.VOICES[(order_number - 1) % len(self.VOICES)]
      item_audio_source = await _create_standalone_pte_audio_source(
        title=f"PTE {section.section_type} - {question.question_type.value} #{order_number}",
        topic=context.topic,
        transcript=question.audio_script,
        difficulty=context.difficulty,
        voice=voice,
        metadata={
          "segment_type": "PTE_ITEM_AUDIO",
          "section_type": section.section_type,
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

  def _pte_question_options(
    self, question: PTEQuestionPayload, order_number: int
  ) -> dict[str, Any]:
    metadata = dict(question.metadata or {})
    metadata.update(
      {
        "question_type": question.question_type.value,
        "question_number": order_number,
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
      return " | ".join(str(v) for v in question.correct_answer)
    if question.correct_order:
      return " | ".join(question.correct_order)
    return question.model_answer


class PTESpeakingWritingGenerator(BasePTESectionGenerator):
  section_type = "SPEAKING_WRITING"
  duration_minutes = 54
  order_number = 1


class PTEReadingGenerator(BasePTESectionGenerator):
  section_type = "READING"
  duration_minutes = 32
  order_number = 2


class PTEListeningGenerator(BasePTESectionGenerator):
  section_type = "LISTENING"
  duration_minutes = 45
  order_number = 3


class PTEMockTestGenerator(BaseSectionGenerator):
  """Compatibility wrapper delegating to the 3 modular PTE section generators."""

  section_type = "PTE"
  duration_minutes = 131
  order_number = 1

  def __init__(
    self,
    ai_service: AIService,
    audio_service: AudioRecommendationService | None = None,
    visual_service: VisualRenderService | None = None,
  ) -> None:
    super().__init__(ai_service, visual_service=visual_service)
    self.audio_service = audio_service

  async def generate(self, context: GenerationContext) -> list[TestSections]:
    generators = [
      PTESpeakingWritingGenerator(self.ai_service, self.visual_service),
      PTEReadingGenerator(self.ai_service, self.visual_service),
      PTEListeningGenerator(self.ai_service, self.visual_service),
    ]
    sections: list[TestSections] = []
    for gen in generators:
      sections.append(await gen.generate(context))
    return sections

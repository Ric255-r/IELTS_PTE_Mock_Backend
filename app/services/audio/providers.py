from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from app.core.config import BASE_DIR
from app.models import AudioSources
from app.prompts.audio_source import build_generated_listening_script_prompt
from app.schemas.ai.audio_source import GeneratedListeningScript
from app.services.ai.service import AIService

try:
  import edge_tts
except ImportError:  # pragma: no cover - handled at runtime with clear error
  edge_tts = None


@dataclass(frozen=True)
class AudioRecommendationRequest:
  topic: str | None = None
  duration_seconds: int | None = None
  difficulty: str | None = None
  accent: str | None = None
  language: str = "en"


class AudioProvider(ABC):
  @abstractmethod
  async def find_best_source(
    self, request: AudioRecommendationRequest
  ) -> AudioSources | None:
    raise NotImplementedError


class GeneratedTTSAudioProvider(AudioProvider):
  """Creates original listening audio from an AI transcript and free TTS."""

  def __init__(self, ai_service: AIService) -> None:
    self.ai_service = ai_service
    self.storage_dir = BASE_DIR / "storage" / "listening_generated"

  async def find_best_source(
    self, request: AudioRecommendationRequest
  ) -> AudioSources | None:
    existing_source = await self._find_existing_generated_source(request)
    if existing_source:
      return existing_source

    if edge_tts is None:
      raise HTTPException(
        status_code=500,
        detail="edge-tts is not installed. Run pip install edge-tts or install requirements.txt.",
      )

    script = await self._generate_script(request)
    filename = f"listening_{uuid4().hex}.mp3"
    output_path = self.storage_dir / filename
    self.storage_dir.mkdir(parents=True, exist_ok=True)

    voice = self._select_voice(script.accent or request.accent)
    communicate = edge_tts.Communicate(script.transcript, voice=voice)
    await communicate.save(str(output_path))

    return await AudioSources.create(
      title=script.title,
      topic=script.topic,
      source="TTS_GENERATED",
      source_url=None,
      audio_url=f"/storage/listening_generated/{filename}",
      transcript=script.transcript,
      transcript_source="AI_GENERATED_DEEPSEEK",
      duration_seconds=self._estimate_duration_seconds(script.transcript),
      accent=script.accent,
      cefr_level=script.cefr_level,
      ielts_band=Decimal(str(script.ielts_band)),
      language=script.language or request.language,
      license="Generated original content for this application",
      metadata={
        "voice": voice,
        "speaker_notes": script.speaker_notes,
        "generation_difficulty": request.difficulty,
        "generated_by": "GeneratedTTSAudioProvider",
      },
      is_active=True,
    )

  async def _find_existing_generated_source(
    self, request: AudioRecommendationRequest
  ) -> AudioSources | None:
    query = AudioSources.filter(
      is_active=True,
      language=request.language,
      source="TTS_GENERATED",
    ).exclude(transcript=None).exclude(audio_url=None)
    if request.topic:
      query = query.filter(topic__icontains=request.topic)
    if request.accent:
      query = query.filter(accent__icontains=request.accent)
    difficulty_band = _difficulty_to_ielts_band(request.difficulty)
    if difficulty_band is not None:
      query = query.filter(ielts_band__lte=difficulty_band + Decimal("1.0"))
    return await query.order_by("-updated_at").first()

  async def _generate_script(
    self, request: AudioRecommendationRequest
  ) -> GeneratedListeningScript:
    target_words = self._target_words(request.duration_seconds)
    prompt = build_generated_listening_script_prompt(
      request.topic,
      request.difficulty,
      request.accent,
      target_words,
    )
    return await self.ai_service.generate_schema(
      prompt,
      GeneratedListeningScript,
      system_prompt=(
        "You are an IELTS and PTE listening-test script writer. "
        "Create original, natural spoken-English scripts and return only valid JSON."
      ),
      temperature=0.45,
    )

  def _target_words(self, duration_seconds: int | None) -> int:
    if not duration_seconds:
      return 750
    estimated = int((duration_seconds / 60) * 135)
    return max(500, min(1200, estimated))

  def _estimate_duration_seconds(self, transcript: str) -> int:
    return max(60, int((len(transcript.split()) / 135) * 60))

  def _select_voice(self, accent: str | None) -> str:
    value = (accent or "").lower()
    if "british" in value or "uk" in value or "england" in value:
      return "en-GB-RyanNeural"
    if "australian" in value or "australia" in value:
      return "en-AU-NatashaNeural"
    if "canadian" in value or "canada" in value:
      return "en-CA-ClaraNeural"
    return "en-US-JennyNeural"


class FutureAudioProvider(AudioProvider):
  async def find_best_source(
    self, request: AudioRecommendationRequest
  ) -> AudioSources | None:
    return None


def _difficulty_to_ielts_band(difficulty: str | None) -> Decimal | None:
  if not difficulty:
    return None
  value = difficulty.upper()
  if value == "EASY":
    return Decimal("5.5")
  if value == "MEDIUM":
    return Decimal("6.5")
  if value == "HARD":
    return Decimal("8.0")
  return None


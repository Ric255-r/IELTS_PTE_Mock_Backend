from app.services.ai.service import AIService
from app.services.audio.providers import (
  AudioRecommendationRequest,
  GeneratedTTSAudioProvider,
)
from app.services.audio.recommendation import AudioRecommendationService


def get_default_audio_recommendation_service(
  ai_service: AIService,
) -> AudioRecommendationService:
  return AudioRecommendationService(providers=[GeneratedTTSAudioProvider(ai_service)])


__all__ = [
  "AudioRecommendationRequest",
  "AudioRecommendationService",
  "GeneratedTTSAudioProvider",
  "get_default_audio_recommendation_service",
]

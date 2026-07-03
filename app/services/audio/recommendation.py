from app.models import AudioSources
from app.services.audio.providers import AudioProvider, AudioRecommendationRequest


class AudioRecommendationService:
  def __init__(self, providers: list[AudioProvider]) -> None:
    self.providers = providers

  async def recommend(self, request: AudioRecommendationRequest) -> AudioSources | None:
    for provider in self.providers:
      source = await provider.find_best_source(request)
      if source and source.transcript:
        return source
    return None

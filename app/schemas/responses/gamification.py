from pydantic import BaseModel


class AchievementResponse(BaseModel):
  id: int
  achievement_key: str
  title: str
  description: str | None = None
  icon: str | None = None
  unlocked_at: str | None = None


class GamificationProfileResponse(BaseModel):
  xp: int
  level: int
  rank_tier: str
  streak: int
  max_streak: int
  total_documents: int
  total_exercises: int
  total_summaries: int
  avg_score: float
  achievements: list[AchievementResponse] = []

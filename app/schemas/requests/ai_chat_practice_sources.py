from pydantic import BaseModel


class AIChatPracticeMessageSourceSaveRequest(BaseModel):
  message_id: int
  chunk_id: int
  similarity_score: float
  rank_order: int

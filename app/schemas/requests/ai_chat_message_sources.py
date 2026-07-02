from pydantic import BaseModel


class AIChatMessageSourceSaveRequest(BaseModel):
  message_id: int
  chunk_id: int
  similarity_score: float
  rank_order: int

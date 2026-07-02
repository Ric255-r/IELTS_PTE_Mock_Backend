from pydantic import BaseModel
from typing import Optional


class AIChatPracticeSessionCreateRequest(BaseModel):
  attempt_id: int
  title: Optional[str] = "Obrolan latihan baru"

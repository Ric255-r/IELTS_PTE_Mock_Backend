from pydantic import BaseModel


class AIChatPracticeMessageSendRequest(BaseModel):
  attempt_id: int
  message: str

from pydantic import BaseModel


class AIChatMessageSendRequest(BaseModel):
  material: int
  message: str

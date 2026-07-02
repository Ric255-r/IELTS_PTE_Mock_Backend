from pydantic import BaseModel
from typing import Optional


class AIChatSessionCreateRequest(BaseModel):
  material_id: int
  title: Optional[str] = "Obrolan baru"

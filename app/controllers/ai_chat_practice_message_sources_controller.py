from app.models import AIChatPracticeMessageSources
from app.schemas.requests.ai_chat_practice_sources import (
  AIChatPracticeMessageSourceSaveRequest,
)


async def send_chat_practice_resources(
  request: AIChatPracticeMessageSourceSaveRequest,
):
  await AIChatPracticeMessageSources.create(
    message_id=request.message_id,
    chunk_id=request.chunk_id,
    similarity_score=request.similarity_score,
    rank_order=request.rank_order,
  )


# FUNGSI INI DIPANGGIL DI ai_chat_messages_controller.py

from app.models import AIChatMessageSources
from app.schemas.requests.ai_chat_message_sources import AIChatMessageSourceSaveRequest


async def send_chat_resources(request: AIChatMessageSourceSaveRequest):
  await AIChatMessageSources.create(
    message_id=request.message_id,
    chunk_id=request.chunk_id,
    similarity_score=request.similarity_score,
    rank_order=request.rank_order,
  )


# FUNGSI INI DIPANGGIL DI ai_chat_messages_controller.py

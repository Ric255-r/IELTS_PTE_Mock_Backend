import inspect
from pydantic import BaseModel

from app.services.ai.json_parser import parse_json_object
from app.services.ai.providers import AIProvider
from app.services.ai.retry import RetryService


class AIService:
  def __init__(self, provider: AIProvider, retry_service: RetryService | None = None) -> None:
    self.provider = provider
    self.retry_service = retry_service or RetryService()

  async def generate_schema(
    self,
    prompt: str,
    schema_type: type[BaseModel],
    *,
    system_prompt: str,
    temperature: float = 0.4,
    max_tokens: int | None = None,
  ):
    supports_max_tokens = "max_tokens" in inspect.signature(self.provider.generate_text).parameters

    async def _request():
      kwargs = {
        "system_prompt": system_prompt,
        "temperature": temperature,
      }
      if supports_max_tokens and max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
      content = await self.provider.generate_text(prompt, **kwargs)
      data = parse_json_object(content)
      return schema_type.model_validate(data)

    return await self.retry_service.run(_request)

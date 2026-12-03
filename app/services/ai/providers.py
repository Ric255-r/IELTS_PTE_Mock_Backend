from abc import ABC, abstractmethod
import asyncio
import logging

from fastapi import HTTPException
from openai import APIStatusError, BadRequestError, OpenAI

from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
)
from app.core.deepseek_errors import raise_deepseek_http_exception

logger = logging.getLogger(__name__)


class AIProvider(ABC):
  @abstractmethod
  async def generate_text(
    self,
    prompt: str,
    *,
    system_prompt: str,
    temperature: float = 0.4,
    max_tokens: int | None = None,
  ) -> str:
    raise NotImplementedError


class DeepSeekProvider(AIProvider):
  def __init__(self) -> None:
    api_key = get_deepseek_api_key()
    if not api_key:
      raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")
    self.client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
    self.model = get_deepseek_chat_model_flash()

  def _uses_reasoning_effort(self) -> bool:
    model_lower = (self.model or "").lower()
    return any(tag in model_lower for tag in ("v4", "flash", "reasoner", "r1", "think"))

  def _create_completion(
    self,
    *,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int | None,
    use_reasoning_effort: bool,
  ):
    kwargs: dict = {
      "model": self.model,
      "messages": messages,
      "stream": False,
      "temperature": temperature,
      "response_format": {"type": "json_object"},
    }
    if max_tokens is not None:
      kwargs["max_tokens"] = max_tokens
    if use_reasoning_effort:
      kwargs["reasoning_effort"] = "low"
    return self.client.chat.completions.create(**kwargs)

  async def generate_text(
    self,
    prompt: str,
    *,
    system_prompt: str,
    temperature: float = 0.4,
    max_tokens: int | None = None,
  ) -> str:
    messages = [
      {"role": "system", "content": system_prompt},
      {"role": "user", "content": prompt},
    ]
    use_reasoning = self._uses_reasoning_effort()
    try:
      response = await asyncio.to_thread(
        self._create_completion,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        use_reasoning_effort=use_reasoning,
      )
    except BadRequestError as exc:
      if use_reasoning and "reasoning_effort" in str(exc).lower():
        response = await asyncio.to_thread(
          self._create_completion,
          messages=messages,
          temperature=temperature,
          max_tokens=max_tokens,
          use_reasoning_effort=False,
        )
      else:
        raise_deepseek_http_exception(exc)
    except APIStatusError as exc:
      raise_deepseek_http_exception(exc)

    choice = response.choices[0]
    content = choice.message.content
    if not content:
      logger.error(
        "AI returned empty content | model=%s | finish_reason=%s | usage=%s",
        self.model,
        getattr(choice, "finish_reason", None),
        getattr(response, "usage", None),
      )
      raise HTTPException(status_code=502, detail="AI returned empty content")
    return content


def get_default_ai_provider() -> AIProvider:
  return DeepSeekProvider()

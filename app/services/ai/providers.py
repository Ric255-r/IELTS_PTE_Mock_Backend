from abc import ABC, abstractmethod
import asyncio

from fastapi import HTTPException
from openai import APIStatusError, OpenAI

from app.core.config import (
  get_deepseek_api_key,
  get_deepseek_base_url,
  get_deepseek_chat_model_flash,
)
from app.core.deepseek_errors import raise_deepseek_http_exception


class AIProvider(ABC):
  @abstractmethod
  async def generate_text(
    self,
    prompt: str,
    *,
    system_prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 8192,
  ) -> str:
    raise NotImplementedError


class DeepSeekProvider(AIProvider):
  def __init__(self) -> None:
    api_key = get_deepseek_api_key()
    if not api_key:
      raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY is not configured")
    self.client = OpenAI(api_key=api_key, base_url=get_deepseek_base_url())
    self.model = get_deepseek_chat_model_flash()

  async def generate_text(
    self,
    prompt: str,
    *,
    system_prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 8192,
  ) -> str:
    safe_max_tokens = max(512, min(8192, max_tokens))
    try:
      response = await asyncio.to_thread(
        self.client.chat.completions.create,
        model=self.model,
        messages=[
          {"role": "system", "content": system_prompt},
          {"role": "user", "content": prompt},
        ],
        stream=False,
        temperature=temperature,
        max_tokens=safe_max_tokens,
        response_format={"type": "json_object"},
      )
    except APIStatusError as exc:
      raise_deepseek_http_exception(exc)

    content = response.choices[0].message.content
    if not content:
      raise HTTPException(status_code=502, detail="AI returned empty content")
    return content


def get_default_ai_provider() -> AIProvider:
  return DeepSeekProvider()

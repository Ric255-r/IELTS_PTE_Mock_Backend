from typing import NoReturn

from fastapi import HTTPException
from openai import APIStatusError


_DEEPSEEK_ERROR_MESSAGES = {
  401: "Authentication Fails",
  402: "Insufficient Balance",
  429: "Rate Limit Reached",
  500: "Server Error",
  503: "Server Overloaded",
}


def raise_deepseek_http_exception(exc: APIStatusError) -> NoReturn:
  message = _DEEPSEEK_ERROR_MESSAGES.get(exc.status_code)
  if message is None:
    raise exc

  raise HTTPException(
    status_code=exc.status_code,
    detail={
      "message": message,
      "data": {
        "provider": "DEEPSEEK",
        "provider_status_code": exc.status_code,
      },
    },
  ) from exc

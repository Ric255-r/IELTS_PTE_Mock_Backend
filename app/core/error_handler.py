from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from utils.logging_config import error_logger

"""
 * Handler error terpusat untuk aplikasi.
 *
 * Format respons error distandarkan agar seluruh endpoint mengembalikan
 * struktur yang konsisten tanpa perlu `try/except` berulang di router.
 """


def build_error_response(
  *,
  message: str,
  status_code: int,
  errors: list[dict] | None = None,
  data: dict | None = None,
) -> JSONResponse:
  """
   * Membangun payload error dengan format standar aplikasi.
   *
   * @param str message Pesan error utama.
   * @param int status_code HTTP status code.
   * @param list[dict]|None errors Detail error tambahan.
   * @return JSONResponse Respons JSON dengan format error baku.
   """
  content = {
    "status": "error",
    "message": message,
    "errors": errors or [],
  }
  if data is not None:
    content["data"] = data

  return JSONResponse(status_code=status_code, content=content)


def register_exception_handlers(app: FastAPI) -> None:
  """
   * Mendaftarkan seluruh exception handler standar ke aplikasi FastAPI.
   *
   * @param FastAPI app Instance aplikasi.
   * @return None
   """

  @app.exception_handler(HTTPException)
  async def http_exception_handler(request: Request, exc: HTTPException):
    """
     * Menangani error HTTP terkontrol seperti 401, 403, 404, dan 409.
     *
     * @param Request request Request aktif.
     * @param HTTPException exc Exception HTTP yang tertangkap.
     * @return JSONResponse Respons error standar.
     """
    error_logger.warning(
      "HTTP exception on %s %s status=%s detail=%s",
      request.method,
      request.url.path,
      exc.status_code,
      exc.detail,
    )
    
    status_code = exc.status_code
    if status_code == 401:
      is_deepseek = False
      if isinstance(exc.detail, dict):
        data = exc.detail.get("data")
        if isinstance(data, dict) and data.get("provider") == "DEEPSEEK":
          is_deepseek = True
      if not is_deepseek:
        status_code = 403

    if isinstance(exc.detail, dict):
      return build_error_response(
        message=str(exc.detail.get("message") or "Request failed"),
        status_code=status_code,
        data=exc.detail.get("data"),
      )

    return build_error_response(
      message=str(exc.detail),
      status_code=status_code,
    )

  @app.exception_handler(RequestValidationError)
  async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
  ):
    """
     * Menangani error validasi request dari FastAPI/Pydantic.
     *
     * @param Request request Request aktif.
     * @param RequestValidationError exc Error validasi request.
     * @return JSONResponse Respons error standar dengan detail field.
     """
    details = [
      {
        "field": ".".join(str(part) for part in error["loc"]),
        "message": error["msg"],
        "type": error["type"],
      }
      for error in exc.errors()
    ]
    error_logger.warning(
      "Validation error on %s %s details=%s",
      request.method,
      request.url.path,
      details,
    )
    return build_error_response(
      message="Validation error",
      status_code=422,
      errors=details,
    )

  @app.exception_handler(Exception)
  async def unhandled_exception_handler(request: Request, exc: Exception):
    """
     * Menangani error tak terduga pada level aplikasi.
     *
     * @param Request request Request yang sedang diproses.
     * @param Exception exc Exception yang tertangkap.
     * @return JSONResponse Respons error generik HTTP 500.
     """
    error_logger.exception(
      "Unhandled exception on %s %s",
      request.method,
      request.url.path,
    )
    return build_error_response(
      message="Internal Server Error",
      status_code=500,
    )

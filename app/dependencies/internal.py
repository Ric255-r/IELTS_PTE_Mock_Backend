from fastapi import Header, HTTPException

from app.core.config import get_internal_job_token

"""
 * Dependency keamanan untuk endpoint job internal.
 """


async def verify_internal_job_token(
  x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
) -> None:
  """
   * Memvalidasi header token untuk endpoint internal.
   *
   * @param str|None x_internal_token Token dari header `X-Internal-Token`.
   * @return None
   * @throws HTTPException Jika token belum dikonfigurasi atau tidak valid.
   """
  expected_token = get_internal_job_token()
  if not expected_token:
    raise HTTPException(status_code=503, detail="INTERNAL_JOB_TOKEN not configured")
  if x_internal_token != expected_token:
    raise HTTPException(status_code=401, detail="Invalid internal token")

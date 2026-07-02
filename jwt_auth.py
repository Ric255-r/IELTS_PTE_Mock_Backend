from datetime import timedelta

from fastapi import HTTPException, Security
from fastapi_jwt import (
  JwtAccessBearerCookie,
  JwtAuthorizationCredentials,
  JwtRefreshBearer,
)

from app.core.config import get_access_secret, get_refresh_secret

"""
 * Konfigurasi JWT aplikasi.
 *
 * File ini menyediakan:
 * - pembuatan access token
 * - pembuatan refresh token
 * - dependency verifikasi user terautentikasi
 """

ACCESS_SECRET = get_access_secret()
REFRESH_SECRET = get_refresh_secret()

access_security = JwtAccessBearerCookie(
  secret_key=ACCESS_SECRET,
  auto_error=True,
  access_expires_delta=timedelta(hours=24 * 7),
)

refresh_security = JwtRefreshBearer(
  secret_key=REFRESH_SECRET,
  auto_error=True,
)


def verify_jwt(credentials: JwtAuthorizationCredentials = Security(access_security)):
  """
  * Memverifikasi access token untuk request user terautentikasi.
  *
  * @param JwtAuthorizationCredentials credentials Payload JWT terverifikasi.
  * @return JwtAuthorizationCredentials Credentials yang valid.
  * @throws HTTPException Jika token tidak valid.
  """
  if not credentials:
    raise HTTPException(status_code=401, detail="Invalid token")
  return credentials

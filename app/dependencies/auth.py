from fastapi import Depends, HTTPException
from fastapi_jwt import JwtAuthorizationCredentials

from app.core.audit import enable_audit, set_audit_actor
from app.models import User
from jwt_auth import verify_jwt

"""
 * Dependency autentikasi dan otorisasi.
 """


async def require_authenticated_user(
  user: JwtAuthorizationCredentials = Depends(verify_jwt),
) -> JwtAuthorizationCredentials:
  """
   * Memastikan request berasal dari user yang sudah terautentikasi.
   *
   * @param JwtAuthorizationCredentials user Payload user hasil verifikasi JWT.
   * @return JwtAuthorizationCredentials User yang valid.
   """
  subject = token_subject(user)
  user_id = subject.get("id")

  if not user_id:
    raise HTTPException(status_code=401, detail="Invalid token payload")

  current_user = await User.get_or_none(id=user_id)
  if not current_user:
    raise HTTPException(status_code=401, detail="User not found")

  if not current_user.is_active:
    raise HTTPException(status_code=403, detail="User is inactive")

  enable_audit(True)
  set_audit_actor(user)
  return user


def token_subject(auth_user: JwtAuthorizationCredentials | dict) -> dict:
  """
   * Mengambil subject/payload dari JWT credentials atau dict payload.
   """
  if hasattr(auth_user, "subject"):
    return auth_user.subject
  return auth_user


async def get_authenticated_user(
  auth_user: JwtAuthorizationCredentials | dict,
) -> User:
  """
   * Mengambil model User aktif dari payload JWT.
   """
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")
  return user


async def require_current_user(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
) -> User:
  """
   * Dependency FastAPI untuk route yang langsung membutuhkan model User.
   """
  return await get_authenticated_user(auth_user)

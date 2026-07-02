from fastapi import HTTPException, BackgroundTasks
from fastapi_jwt import JwtAuthorizationCredentials
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
import random
from datetime import datetime, timedelta
from tortoise import timezone as tortoise_timezone

from app.core.config import get_google_client_id
from app.core.serializer import serialize_data
from app.dependencies.auth import token_subject
from app.models import User
from app.schemas.requests.auth import (
  GoogleLoginRequest,
  LoginRequest,
  OTPVerifyRequest,
  OTPResendRequest,
  ForgotPasswordRequest,
  ForgotPasswordVerifyRequest,
  ResetPasswordRequest,
  ChangePasswordRequest,
)
from jwt_auth import access_security, refresh_security
from utils.email import send_otp_email

"""
 * Controller autentikasi.
 *
 * Menangani login lokal berbasis email, login Google dari Flutter/mobile,
 * pembacaan profil user aktif, dan refresh token.
 """


def _serialize_user(user: User) -> dict:
  return serialize_data(
    {
      "id": user.id,
      "name": user.name,
      "email": user.email,
      "provider": user.provider,
      "avatar_url": user.avatar_url,
      "is_active": user.is_active,
    }
  )


def _build_token_response(user: User) -> dict:
  user_payload = _serialize_user(user)
  return {
    "user": user_payload,
    "access_token": access_security.create_access_token(user_payload),
    "refresh_token": refresh_security.create_refresh_token(user_payload),
  }


def _now_like(value: datetime | None = None) -> datetime:
  now = tortoise_timezone.now()
  if value and value.tzinfo is not None and value.utcoffset() is not None:
    return now
  if value:
    return now.replace(tzinfo=None)
  return now


def _serialize_otp_expired_at(user: User) -> str | None:
  return user.otp_expired_at.isoformat() if user.otp_expired_at else None


def _verify_google_token(id_token_value: str) -> dict:
  google_client_id = get_google_client_id()
  if not google_client_id:
    raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID is not configured")

  try:
    payload = google_id_token.verify_oauth2_token(
      id_token_value,
      google_requests.Request(),
      google_client_id,
    )
  except ValueError as exc:
    raise HTTPException(status_code=401, detail="Invalid Google ID token") from exc

  issuer = payload.get("iss")
  if issuer not in {"accounts.google.com", "https://accounts.google.com"}:
    raise HTTPException(status_code=401, detail="Invalid Google token issuer")

  return payload


async def login_user(payload: LoginRequest) -> dict:
  """
  * Memproses login user lokal berbasis email dan password.
  """
  user = await User.get_or_none(email=payload.email)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  if user.provider != "LOCAL" or not user.password_hash:
    raise HTTPException(
      status_code=400,
      detail="This account uses social login. Please sign in with Google.",
    )

  if payload.password != user.password_hash:
    raise HTTPException(status_code=401, detail="Invalid password")

  if not user.is_active:
    raise HTTPException(
      status_code=403,
      detail={
        "message": "Email is not verified. Please verify your email first.",
        "data": {
          "email": user.email,
          "otp_expired_at": _serialize_otp_expired_at(user),
        },
      },
    )

  return _build_token_response(user)


async def login_user_with_google(payload: GoogleLoginRequest) -> dict:
  """
  * Memverifikasi Google ID token dari Flutter/mobile lalu membuat
  * atau menghubungkan user lokal.
  """
  google_payload = _verify_google_token(payload.id_token)
  provider_id = google_payload.get("sub")
  email = google_payload.get("email")
  name = google_payload.get("name") or email

  if not provider_id:
    raise HTTPException(status_code=400, detail="Google token does not contain sub")

  if not email:
    raise HTTPException(status_code=400, detail="Google token does not contain email")

  user = await User.get_or_none(provider="GOOGLE", provider_id=provider_id)
  if not user:
    user = await User.get_or_none(email=email)

  if user:
    user.name = name
    user.email = email
    user.provider = "GOOGLE"
    user.provider_id = provider_id
    user.avatar_url = google_payload.get("picture")
    user.is_active = True
    await user.save()
  else:
    user = await User.create(
      name=name,
      email=email,
      password_hash=None,
      avatar_url=google_payload.get("picture"),
      provider="GOOGLE",
      provider_id=provider_id,
      is_active=True,
    )

  return _build_token_response(user)


async def get_current_user(auth_user: JwtAuthorizationCredentials) -> dict:
  """
  * Mengambil data user yang sedang login berdasarkan JWT.
  """
  if not auth_user:
    raise HTTPException(status_code=401, detail="Invalid token payload")

  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject["id"])
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  return _serialize_user(user)


async def refresh_user_token(auth_user: JwtAuthorizationCredentials) -> dict:
  """
  * Membuat ulang access token dan refresh token dari subject JWT saat ini.
  """
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=401, detail="User not found")

  if not user.is_active:
    raise HTTPException(status_code=403, detail="User is inactive")

  user_payload = _serialize_user(user)
  return {
    "access_token": access_security.create_access_token(user_payload),
    "refresh_token": refresh_security.create_refresh_token(user_payload),
  }


async def verify_user_otp(payload: OTPVerifyRequest) -> dict:
  """
  * Memvalidasi kode OTP yang diinput pengguna.
  * Jika sukses, mengaktifkan akun dan mengembalikan login token otomatis.
  """
  user = await User.get_or_none(email=payload.email)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  if user.is_active:
    return {
      "status": "success",
      "message": "Email already verified. Logging in...",
      **_build_token_response(user),
    }

  if not user.otp_code or user.otp_code != payload.otp:
    raise HTTPException(status_code=400, detail="Invalid OTP verification code")

  # Bandingkan dengan format timezone yang sama seperti nilai dari ORM.
  now = _now_like(user.otp_expired_at)
  if not user.otp_expired_at or user.otp_expired_at < now:
    raise HTTPException(status_code=400, detail="OTP verification code has expired")

  # Aktifkan user dan bersihkan OTP
  user.is_active = True
  user.otp_code = None
  user.otp_expired_at = None
  await user.save()

  return {
    "status": "success",
    "message": "Email verified successfully.",
    **_build_token_response(user),
  }


async def resend_user_otp(
  payload: OTPResendRequest, background_tasks: BackgroundTasks
) -> dict:
  """
  * Membuat kode OTP baru dan mengirimkannya ulang ke email.
  """
  user = await User.get_or_none(email=payload.email)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  if user.is_active:
    raise HTTPException(status_code=400, detail="Email is already verified")

  # Generate OTP baru
  otp = f"{random.randint(100000, 999999)}"
  user.otp_code = otp
  user.otp_expired_at = _now_like(user.otp_expired_at) + timedelta(minutes=5)
  await user.save()

  # Kirim email via background task
  background_tasks.add_task(send_otp_email, user.email, user.name, otp)

  return {
    "status": "success",
    "message": "OTP verification code has been resent to your email.",
    "data": {
      "email": user.email,
      "otp_expired_at": _serialize_otp_expired_at(user),
    },
  }


async def forgot_password(
  payload: ForgotPasswordRequest,
  background_tasks: BackgroundTasks,
):
  user = await User.get_or_none(
    email=payload.email,
  )

  if not user:
    raise HTTPException(
      status_code=404,
      detail="User not found",
    )

  if user.provider != "LOCAL":
    raise HTTPException(
      status_code=400,
      detail="This account uses Google login",
    )

  otp = f"{random.randint(100000, 999999)}"

  user.otp_code = otp
  user.otp_expired_at = _now_like(user.otp_expired_at) + timedelta(minutes=5)

  await user.save()

  background_tasks.add_task(
    send_otp_email,
    user.email,
    user.name,
    otp,
  )

  return {
    "status": "success",
    "message": "OTP reset password sent",
  }


async def verify_forgot_password_otp(
  payload: ForgotPasswordVerifyRequest,
):
  user = await User.get_or_none(
    email=payload.email,
  )

  if not user:
    raise HTTPException(
      status_code=404,
      detail="User not found",
    )

  if not user.otp_code or user.otp_code != payload.otp:
    raise HTTPException(
      status_code=400,
      detail="Invalid OTP",
    )

  now = _now_like(
    user.otp_expired_at,
  )

  if not user.otp_expired_at or user.otp_expired_at < now:
    raise HTTPException(
      status_code=400,
      detail="OTP expired",
    )

  return {
    "status": "success",
    "message": "OTP valid",
  }


async def reset_password(
  payload: ResetPasswordRequest,
):
  user = await User.get_or_none(
    email=payload.email,
  )

  if not user:
    raise HTTPException(
      status_code=404,
      detail="User not found",
    )

  if not user.otp_code or user.otp_code != payload.otp:
    raise HTTPException(
      status_code=400,
      detail="Invalid OTP",
    )

  now = _now_like(
    user.otp_expired_at,
  )

  if not user.otp_expired_at or user.otp_expired_at < now:
    raise HTTPException(
      status_code=400,
      detail="OTP expired",
    )

  user.password_hash = payload.new_password

  user.otp_code = None
  user.otp_expired_at = None

  await user.save()

  return {
    "status": "success",
    "message": "Password updated successfully",
  }


async def change_password(
  auth_user: JwtAuthorizationCredentials,
  payload: ChangePasswordRequest,
) -> dict:
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  if user.provider != "LOCAL":
    raise HTTPException(
      status_code=400,
      detail="Password change is only available for local accounts.",
    )

  if payload.old_password != user.password_hash:
    raise HTTPException(status_code=400, detail="Password lama tidak sesuai")

  user.password_hash = payload.new_password
  await user.save()

  return {
    "status": "success",
    "message": "Password updated successfully",
  }


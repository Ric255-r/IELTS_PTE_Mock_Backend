from fastapi import HTTPException, BackgroundTasks
from fastapi_jwt import JwtAuthorizationCredentials
import random
from datetime import datetime, timedelta
from tortoise import timezone as tortoise_timezone
from utils.email import send_otp_email

from app.core.audit import audit_action
from app.controllers.notifications_controller import create_notification
from app.dependencies.auth import token_subject
from app.models import User
from app.schemas.requests.auth import (
  CurrentUserSettingsUpdateRequest,
  SupportRequest,
  UserCreateRequest,
  UserUpdateRequest,
)
from utils.logging_config import crud_logger

"""
 * Controller CRUD user.
 """


def _serialize_user(user: User) -> dict:
  return {
    "id": user.id,
    "name": user.name,
    "email": user.email,
    "provider": user.provider,
    "provider_id": user.provider_id,
    "avatar_url": user.avatar_url,
    "is_active": user.is_active,
  }


def _otp_expires_at() -> datetime:
  return tortoise_timezone.now() + timedelta(minutes=5)


def _serialize_otp_expired_at(user: User) -> str | None:
  return user.otp_expired_at.isoformat() if user.otp_expired_at else None

async def list_users() -> dict:
  items = await User.all().values(
    "id",
    "name",
    "email",
    "provider",
    "provider_id",
    "avatar_url",
    "is_active",
  )
  crud_logger.info("Listed users count=%s", len(items))
  return {
    "status": "success",
    "message": "Users fetched",
    "data": items,
  }


async def get_user_detail(user_id: int) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  crud_logger.info("Fetched user detail id=%s email=%s", user.id, user.email)
  return {
    "status": "success",
    "message": "User fetched",
    "data": _serialize_user(user),
  }


async def get_current_user_settings(auth_user: JwtAuthorizationCredentials) -> dict:
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  return {
    "status": "success",
    "message": "Account settings fetched",
    "data": {
      **_serialize_user(user),
      "can_edit_name": True,
      "can_edit_email": user.provider == "LOCAL",
      "provider_note": (
        "Akun Google memakai email dari Google."
        if user.provider == "GOOGLE"
        else "Email akun lokal dapat dikelola oleh sistem."
      ),
    },
  }


async def create_user(payload: UserCreateRequest, background_tasks: BackgroundTasks) -> dict:
  existing_user = await User.get_or_none(email=payload.email)
  if existing_user:
    raise HTTPException(status_code=409, detail="Email already exists")

  # Generate 6-digit OTP
  otp = f"{random.randint(100000, 999999)}"
  otp_expiry = _otp_expires_at()

  with audit_action("create_user", {"module": "users"}):
    user = await User.create(
      name=payload.name,
      email=payload.email,
      password_hash=payload.password,
      provider="LOCAL",
      provider_id=None,
      is_active=False, # Registrasi lokal diset tidak aktif secara default
      otp_code=otp,
      otp_expired_at=otp_expiry,
    )

  # Kirim email via BackgroundTasks agar non-blocking
  background_tasks.add_task(send_otp_email, user.email, user.name, otp)

  crud_logger.info("Created unverified user id=%s email=%s, OTP sent", user.id, user.email)
  return {
    "status": "success",
    "message": "User created. Verification OTP has been sent to your email.",
    "data": {
      **_serialize_user(user),
      "otp_expired_at": _serialize_otp_expired_at(user),
    },
  }


async def update_user(user_id: int, payload: UserUpdateRequest) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  if payload.email and payload.email != user.email:
    existing_user = await User.get_or_none(email=payload.email)
    if existing_user:
      raise HTTPException(status_code=409, detail="Email already exists")
    user.email = payload.email

  if payload.name is not None:
    user.name = payload.name
  if payload.password is not None:
    user.password_hash = payload.password
  if payload.is_active is not None:
    user.is_active = payload.is_active

  with audit_action("update_user", {"module": "users"}):
    await user.save()

  crud_logger.info("Updated user id=%s email=%s", user.id, user.email)
  return {
    "status": "success",
    "message": "User updated",
    "data": _serialize_user(user),
  }


async def update_current_user_settings(
  auth_user: JwtAuthorizationCredentials,
  payload: CurrentUserSettingsUpdateRequest,
) -> dict:
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  user.name = payload.name.strip()

  with audit_action("update_current_user_settings", {"module": "users"}):
    await user.save()

  crud_logger.info("Updated current user settings id=%s email=%s", user.id, user.email)
  return {
    "status": "success",
    "message": "Account settings updated",
    "data": _serialize_user(user),
  }


async def submit_support_request(
  auth_user: JwtAuthorizationCredentials,
  payload: SupportRequest,
) -> dict:
  subject = token_subject(auth_user)
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  with audit_action(
    "submit_support_request",
    {
      "module": "support",
      "subject": payload.subject,
      "message_length": len(payload.message),
    },
  ):
    crud_logger.info(
      "Support request submitted user_id=%s email=%s subject=%s",
      user.id,
      user.email,
      payload.subject,
    )

  await create_notification(
    user_id=user.id,
    notification_type="SUPPORT_SUBMITTED",
    title="Permintaan bantuan terkirim",
    message=f"Permintaan bantuan '{payload.subject}' berhasil dicatat.",
    data={"subject": payload.subject},
  )

  return {
    "status": "success",
    "message": "Support request submitted",
    "data": {
      "user_id": user.id,
      "email": user.email,
      "subject": payload.subject,
    },
  }


async def delete_user(user_id: int) -> dict:
  user = await User.get_or_none(id=user_id)
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  email = user.email
  with audit_action("delete_user", {"module": "users"}):
    await user.delete()

  crud_logger.info("Deleted user id=%s email=%s", user_id, email)
  return {
    "status": "success",
    "message": "User deleted",
    "data": {"id": user_id, "email": email},
  }

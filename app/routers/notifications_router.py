from fastapi import APIRouter, Depends, Body, HTTPException
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.notifications_controller import (
  list_my_notifications,
  mark_all_notifications_read,
  mark_notification_read,
)
from app.dependencies import require_authenticated_user
from app.models import User


router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/me")
async def list_my_notifications_route(
  limit: int = 20,
  offset: int = 0,
  category: str | None = None,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await list_my_notifications(auth_user, limit, offset, category)


@router.get("/preferences")
async def get_notification_preferences_route(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  subject = auth_user.subject if hasattr(auth_user, "subject") else auth_user
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  return {
    "status": "success",
    "message": "Notification preferences fetched",
    "data": {
      "notify_ai": user.notify_ai,
      "notify_practice": user.notify_practice,
      "notify_gamification": user.notify_gamification,
      "notify_reminder": user.notify_reminder,
      "notify_support": user.notify_support,
    },
  }


@router.post("/preferences")
async def update_notification_preferences_route(
  notify_ai: bool = Body(default=True),
  notify_practice: bool = Body(default=True),
  notify_gamification: bool = Body(default=True),
  notify_reminder: bool = Body(default=True),
  notify_support: bool = Body(default=True),
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  subject = auth_user.subject if hasattr(auth_user, "subject") else auth_user
  user = await User.get_or_none(id=subject.get("id"))
  if not user:
    raise HTTPException(status_code=404, detail="User not found")

  user.notify_ai = notify_ai
  user.notify_practice = notify_practice
  user.notify_gamification = notify_gamification
  user.notify_reminder = notify_reminder
  user.notify_support = notify_support
  await user.save()

  return {
    "status": "success",
    "message": "Notification preferences updated",
    "data": {
      "notify_ai": user.notify_ai,
      "notify_practice": user.notify_practice,
      "notify_gamification": user.notify_gamification,
      "notify_reminder": user.notify_reminder,
      "notify_support": user.notify_support,
    },
  }


@router.post("/me/read-all")
async def mark_all_notifications_read_route(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await mark_all_notifications_read(auth_user)


@router.post("/{notification_id}/read")
async def mark_notification_read_route(
  notification_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await mark_notification_read(notification_id, auth_user)

from datetime import datetime, date, timedelta
import json

from fastapi import HTTPException
from fastapi_jwt import JwtAuthorizationCredentials

from app.core.serializer import serialize_data
from app.dependencies.auth import token_subject
from app.models import Notifications, User, StudyPlans
from app.realtime.connection_manager import websocket_connections


CATEGORY_TYPES_MAP = {
  "ai": [
    "MATERIAL_UPLOADED",
    "MATERIAL_SUCCESS",
    "SUMMARY_SUCCESS",
    "SUMMARY_READY",
    "MATERIAL_FAILED",
    "SUMMARY_FAILED",
    "QUIZ_SUCCESS",
    "QUIZ_FAILED",
    "STUDY_PLAN_SUCCESS",
    "STUDY_PLAN_FAILED",
  ],
  "practice": [
    "PRACTICE_COMPLETED",
    "PRACTICE_SUCCESS",
    "QUIZ_COMPLETED",
    "ESSAY_GRADED",
    "ESSAY_GRADING_FAILED",
  ],
  "gamification": [
    "ACHIEVEMENT_UNLOCKED",
    "LEVEL_UP",
    "RANK_UP",
    "STREAK_ACTIVE",
    "STREAK_WARNING",
  ],
  "support": ["SUPPORT_SUBMITTED"],
  "reminder": ["REMINDER"],
}

def _get_preference_field_for_type(notification_type: str) -> str | None:
  t = notification_type.upper()
  if t in CATEGORY_TYPES_MAP["ai"]:
    return "notify_ai"
  elif t in CATEGORY_TYPES_MAP["practice"]:
    return "notify_practice"
  elif t in CATEGORY_TYPES_MAP["gamification"]:
    return "notify_gamification"
  elif t in CATEGORY_TYPES_MAP["reminder"]:
    return "notify_reminder"
  elif t in CATEGORY_TYPES_MAP["support"]:
    return "notify_support"
  return None


def _map_category_to_types(category: str) -> list[str] | None:
  cat = category.lower()
  if cat in ["ai"]:
    return CATEGORY_TYPES_MAP["ai"]
  elif cat in ["practice", "latihan"]:
    return CATEGORY_TYPES_MAP["practice"]
  elif cat in ["gamification", "gamifikasi"]:
    return CATEGORY_TYPES_MAP["gamification"]
  elif cat in ["support", "bantuan"]:
    return CATEGORY_TYPES_MAP["support"]
  elif cat in ["reminder", "pengingat"]:
    return CATEGORY_TYPES_MAP["reminder"]
  return None


async def broadcast_notification_trigger(user_id: int) -> None:
  """
  Menyiarkan event trigger notifikasi ke koneksi WebSocket aktif.
  """
  await broadcast_realtime_event({"event": "notification_created", "user_id": user_id})


async def broadcast_realtime_event(event_payload: dict) -> None:
  """
  Menyiarkan event realtime generik ke semua koneksi WebSocket aktif.
  Client dapat memfilter berdasarkan user_id di payload.
  """
  payload = json.dumps(event_payload)
  for connection in websocket_connections:
    try:
      await connection.send_text(payload)
    except Exception:
      pass


async def create_notification(
  *,
  user_id: int,
  notification_type: str,
  title: str,
  message: str,
  data: dict | None = None,
) -> Notifications | None:
  # Cek preferensi notifikasi user sebelum menyimpan ke database
  user = await User.get_or_none(id=user_id)
  if user:
    pref_field = _get_preference_field_for_type(notification_type)
    if pref_field and not getattr(user, pref_field, True):
      return None

  notification = await Notifications.create(
    user_id=user_id,
    type=notification_type,
    title=title[:150],
    message=message,
    data=data,
  )

  # Siarkan update realtime melalui WebSocket
  await broadcast_notification_trigger(user_id)

  return notification


async def check_and_trigger_streak_warning(user_id: int) -> None:
  """
  Memeriksa apakah streak hampir putus dan mengirimkan notifikasi.
  """
  user = await User.get_or_none(id=user_id)
  if not user or user.streak == 0 or not user.last_activity_date:
    return

  today = date.today()
  if today - user.last_activity_date == timedelta(days=1):
    start_of_today = datetime.combine(today, datetime.min.time())
    warning_exists = await Notifications.filter(
      user_id=user_id,
      type="STREAK_WARNING",
      created_at__gte=start_of_today,
    ).exists()

    if not warning_exists:
      await create_notification(
        user_id=user_id,
        notification_type="STREAK_WARNING",
        title="Streak Hampir Putus!",
        message="Ayo kerjakan latihan hari ini untuk mempertahankan streak belajar Anda!",
        data={"streak": user.streak},
      )


async def check_and_trigger_daily_reminders(user_id: int) -> None:
  """
  Memeriksa rencana belajar harian dan mengirimkan notifikasi pengingat.
  """
  user = await User.get_or_none(id=user_id)
  if not user:
    return

  today = date.today()
  start_of_today = datetime.combine(today, datetime.min.time())
  reminder_exists = await Notifications.filter(
    user_id=user_id,
    type="REMINDER",
    created_at__gte=start_of_today,
  ).exists()

  if not reminder_exists:
    latest_plan = (
      await StudyPlans.filter(user_id=user_id).order_by("-created_at").first()
    )
    if latest_plan and latest_plan.today_plan:
      plan_content = latest_plan.today_plan
      message = "Mari lanjutkan rencana belajar Anda hari ini! Selesaikan target belajar harian Anda."
      if isinstance(plan_content, list) and len(plan_content) > 0:
        topics = ", ".join(str(x) for x in plan_content[:2])
        message = f"Rencana belajar hari ini: {topics}. Ayo selesaikan target belajar harian Anda!"
      elif isinstance(plan_content, str):
        message = f"Rencana belajar hari ini: {plan_content}. Ayo selesaikan target belajar harian Anda!"

      await create_notification(
        user_id=user_id,
        notification_type="REMINDER",
        title="Pengingat Belajar Harian",
        message=message,
        data={"study_plan_id": latest_plan.id},
      )


async def list_my_notifications(
  auth_user: JwtAuthorizationCredentials,
  limit: int = 20,
  offset: int = 0,
  category: str | None = None,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")

  # Jalankan pemeriksaan dinamis untuk streak warning dan reminder belajar
  try:
    await check_and_trigger_streak_warning(user_id)
  except Exception:
    pass

  try:
    await check_and_trigger_daily_reminders(user_id)
  except Exception:
    pass

  safe_limit = min(max(limit, 1), 50)
  safe_offset = max(offset, 0)

  query = Notifications.filter(user_id=user_id)

  if category:
    types = _map_category_to_types(category)
    if types is not None:
      query = query.filter(type__in=types)

  notifications = (
    await query.order_by("-created_at")
    .limit(safe_limit)
    .offset(safe_offset)
  )

  unread_count = await Notifications.filter(
    user_id=user_id,
    is_read=False,
  ).count()

  return {
    "status": "success",
    "message": "Notifications fetched",
    "data": {
      "unread_count": unread_count,
      "items": [_serialize_notification(item) for item in notifications],
    },
  }


async def mark_notification_read(
  notification_id: int,
  auth_user: JwtAuthorizationCredentials,
) -> dict:
  subject = token_subject(auth_user)
  notification = await Notifications.get_or_none(
    id=notification_id,
    user_id=subject.get("id"),
  )
  if not notification:
    raise HTTPException(status_code=404, detail="Notification not found")

  if not notification.is_read:
    notification.is_read = True
    notification.read_at = datetime.now()
    await notification.save()

  return {
    "status": "success",
    "message": "Notification marked as read",
    "data": _serialize_notification(notification),
  }


async def mark_all_notifications_read(auth_user: JwtAuthorizationCredentials) -> dict:
  subject = token_subject(auth_user)
  now = datetime.now()
  updated_count = await Notifications.filter(
    user_id=subject.get("id"),
    is_read=False,
  ).update(is_read=True, read_at=now)

  return {
    "status": "success",
    "message": "Notifications marked as read",
    "data": {"updated_count": updated_count},
  }


def _serialize_notification(notification: Notifications) -> dict:
  return serialize_data(
    {
      "id": notification.id,
      "type": notification.type,
      "title": notification.title,
      "message": notification.message,
      "data": notification.data,
      "is_read": notification.is_read,
      "read_at": notification.read_at,
      "created_at": notification.created_at,
    }
  )

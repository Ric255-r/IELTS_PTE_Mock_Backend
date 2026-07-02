from tortoise import fields

from app.core.audit import AuditableModel

"""
 * Model entitas user.
 *
 * Karena memakai `AuditableModel`, operasi simpan dan hapus dapat
 * menghasilkan audit trail ketika audit diaktifkan oleh dependency auth.
 """


class User(AuditableModel):
  id = fields.BigIntField(pk=True)
  name = fields.CharField(max_length=100)
  email = fields.CharField(max_length=150, unique=True)
  password_hash = fields.CharField(max_length=255, null=True)
  avatar_url = fields.TextField(null=True)
  provider = fields.CharField(max_length=20, default="LOCAL")
  provider_id = fields.CharField(max_length=255, null=True)
  is_active = fields.BooleanField(default=False)
  otp_code = fields.CharField(max_length=6, null=True)
  otp_expired_at = fields.DatetimeField(null=True)
  xp = fields.IntField(default=0)
  streak = fields.IntField(default=0)
  max_streak = fields.IntField(default=0)
  last_activity_date = fields.DateField(null=True)
  notify_ai = fields.BooleanField(default=True)
  notify_practice = fields.BooleanField(default=True)
  notify_gamification = fields.BooleanField(default=True)
  notify_reminder = fields.BooleanField(default=True)
  notify_support = fields.BooleanField(default=True)
  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "users"
    unique_together = (("provider", "provider_id"),)

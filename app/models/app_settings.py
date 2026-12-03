from tortoise import fields

from app.core.audit import AuditableModel


class AppSettings(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)
  setting_key = fields.CharField(max_length=100, unique=True)
  setting_value = fields.TextField()
  value_type = fields.CharField(max_length=30, default="boolean")
  description = fields.CharField(max_length=255, null=True)
  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "app_settings"

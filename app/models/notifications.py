from tortoise import fields

from app.core.audit import AuditableModel


class Notifications(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  user = fields.ForeignKeyField(
    "models.User", related_name="notifications", on_delete=fields.CASCADE
  )

  type = fields.CharField(max_length=50)
  title = fields.CharField(max_length=150)
  message = fields.TextField()
  data = fields.JSONField(null=True)
  is_read = fields.BooleanField(default=False)
  read_at = fields.DatetimeField(null=True)
  created_at = fields.DatetimeField(auto_now_add=True)

  class Meta:
    table = "notifications"
    indexes = [("user", "is_read", "created_at")]

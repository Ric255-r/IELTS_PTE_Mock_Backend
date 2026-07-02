from tortoise import fields
from app.core.audit import AuditableModel


class GainedAchievements(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  user = fields.ForeignKeyField(
    "models.User", related_name="achievements", on_delete=fields.CASCADE
  )

  achievement_key = fields.CharField(max_length=100)
  title = fields.CharField(max_length=150)
  description = fields.TextField(null=True)
  icon = fields.CharField(max_length=50, null=True)
  unlocked_at = fields.DatetimeField(auto_now_add=True)

  class Meta:
    table = "gained_achievements"
    unique_together = (("user", "achievement_key"),)

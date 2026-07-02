from tortoise import fields

from app.core.audit import AuditableModel


class StudyPlans(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  user = fields.ForeignKeyField(
    "models.User", related_name="study_plans", on_delete=fields.CASCADE
  )

  title = fields.CharField(max_length=150)
  focus_topics = fields.JSONField(null=True)
  weaknesses = fields.JSONField(null=True)
  today_plan = fields.JSONField(null=True)
  weekly_plan = fields.JSONField(null=True)
  recommended_materials = fields.JSONField(null=True)
  raw_plan = fields.JSONField(null=True)

  provider = fields.CharField(max_length=20)
  model = fields.CharField(max_length=100)
  prompt_tokens = fields.IntField(null=True)
  completion_tokens = fields.IntField(null=True)
  total_tokens = fields.IntField(null=True)
  created_at = fields.DatetimeField(auto_now_add=True)

  class Meta:
    table = "study_plans"
    indexes = [("user", "created_at")]

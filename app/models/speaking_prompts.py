from tortoise import fields

from app.core.audit import AuditableModel


class SpeakingPrompts(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)
  mock_test = fields.ForeignKeyField(
    "models.MockTests", related_name="speaking_prompts", on_delete=fields.CASCADE
  )
  part_number = fields.IntField()
  prompt_type = fields.CharField(max_length=50)
  prompt_text = fields.TextField()
  follow_up_questions = fields.JSONField(null=True)
  preparation_seconds = fields.IntField(null=True)
  speaking_seconds = fields.IntField(null=True)
  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "speaking_prompts"

from tortoise import fields

from app.core.audit import AuditableModel


class WritingTasks(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)
  mock_test = fields.ForeignKeyField(
    "models.MockTests", related_name="writing_tasks", on_delete=fields.CASCADE
  )
  task_number = fields.IntField()
  task_type = fields.CharField(max_length=50)
  prompt_text = fields.TextField()
  visual_description = fields.TextField(null=True)
  model_answer = fields.TextField(null=True)
  word_limit = fields.IntField(null=True)
  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "writing_tasks"


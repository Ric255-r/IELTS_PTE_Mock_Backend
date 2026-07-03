from tortoise import fields

from app.core.audit import AuditableModel


class ReadingPassages(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)
  mock_test = fields.ForeignKeyField(
    "models.MockTests", related_name="reading_passages", on_delete=fields.CASCADE
  )
  title = fields.CharField(max_length=255)
  passage_text = fields.TextField()
  passage_number = fields.IntField()
  topic = fields.CharField(max_length=255, null=True)
  word_count = fields.IntField(default=0)
  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "reading_passages"


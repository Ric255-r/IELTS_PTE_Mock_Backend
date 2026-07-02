from tortoise import fields
from app.core.audit import AuditableModel


class PracticeSets(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke StudyMaterials
  material = fields.ForeignKeyField(
    "models.StudyMaterials", related_name="practice_sets", on_delete=fields.CASCADE
  )

  # ForeignKey ke User
  user = fields.ForeignKeyField(
    "models.User", related_name="practice_sets", on_delete=fields.CASCADE
  )

  title = fields.CharField(max_length=255)

  # Opsi: 'EASY', 'MEDIUM', 'HARD', 'MIXED'
  difficulty = fields.CharField(max_length=20, default="MIXED")

  question_count = fields.IntField(default=0)

  # Opsi: 'OPENAI', 'DEEPSEEK'
  provider = fields.CharField(max_length=20)
  model = fields.CharField(max_length=100)

  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "practice_sets"

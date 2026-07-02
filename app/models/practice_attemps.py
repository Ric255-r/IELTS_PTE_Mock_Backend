from tortoise import fields
from app.core.audit import AuditableModel


class PracticeAttempts(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke PracticeSets
  practice_set = fields.ForeignKeyField(
    "models.PracticeSets", related_name="attempts", on_delete=fields.CASCADE
  )

  # ForeignKey ke User
  user = fields.ForeignKeyField(
    "models.User", related_name="practice_attempts", on_delete=fields.CASCADE
  )

  # Opsi: 'IN_PROGRESS', 'COMPLETED'
  status = fields.CharField(max_length=20, default="IN_PROGRESS")

  total_questions = fields.IntField(default=0)
  correct_count = fields.IntField(default=0)
  wrong_count = fields.IntField(default=0)

  # DECIMAL(5,2) untuk skor (misal: 100.00 atau 85.50)
  score = fields.DecimalField(max_digits=5, decimal_places=2, null=True)

  started_at = fields.DatetimeField(auto_now_add=True)
  completed_at = fields.DatetimeField(null=True)

  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "practice_attempts"

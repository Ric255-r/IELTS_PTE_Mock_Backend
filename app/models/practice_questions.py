from tortoise import fields
from app.core.audit import AuditableModel


class PracticeQuestions(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke PracticeSets (Wajib)
  practice_set = fields.ForeignKeyField(
    "models.PracticeSets", related_name="questions", on_delete=fields.CASCADE
  )

  # ForeignKey ke StudyMaterials (Wajib)
  material = fields.ForeignKeyField(
    "models.StudyMaterials", related_name="practice_questions", on_delete=fields.CASCADE
  )

  # Opsi: 'MULTIPLE_CHOICE', 'ESSAY', 'TRUE_FALSE'
  question_type = fields.CharField(max_length=20)
  question_text = fields.TextField()

  explanation = fields.TextField(null=True)

  # Opsi: 'EASY', 'MEDIUM', 'HARD'
  difficulty = fields.CharField(max_length=15, default="MEDIUM")

  # Referensi ke chunk asal soal (Bisa NULL jika chunk dihapus)
  source_chunk = fields.ForeignKeyField(
    "models.MaterialChunks",
    related_name="derived_questions",
    on_delete=fields.SET_NULL,
    null=True,
  )

  order_number = fields.IntField()

  created_at = fields.DatetimeField(auto_now_add=True)

  class Meta:
    table = "practice_questions"

from tortoise import fields
from app.core.audit import AuditableModel


class PracticeAnswers(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke PracticeAttempts
  attempt = fields.ForeignKeyField(
    "models.PracticeAttempts", related_name="answers", on_delete=fields.CASCADE
  )

  # ForeignKey ke PracticeQuestions
  question = fields.ForeignKeyField(
    "models.PracticeQuestions", related_name="user_answers", on_delete=fields.CASCADE
  )

  # ForeignKey ke PracticeQuestionOptions (Bisa NULL jika tipe soalnya Esai)
  selected_option = fields.ForeignKeyField(
    "models.PracticeQuestionOptions",
    related_name="chosen_in_answers",
    on_delete=fields.SET_NULL,
    null=True,
  )

  essay_answer = fields.TextField(null=True)

  # Nilai kebenaran (NULL jika belum dinilai, misal pada esai yang menunggu proses AI)
  is_correct = fields.BooleanField(null=True)
  score = fields.DecimalField(max_digits=5, decimal_places=2, null=True)

  ai_feedback = fields.TextField(null=True)
  ai_explanation = fields.TextField(null=True)

  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "practice_answers"
    # Mencegah satu user menjawab soal yang sama dua kali dalam satu attempt
    unique_together = (("attempt", "question"),)

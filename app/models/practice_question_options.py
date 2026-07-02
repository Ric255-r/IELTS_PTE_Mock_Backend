from tortoise import fields
from app.core.audit import AuditableModel


class PracticeQuestionOptions(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke PracticeQuestions
  question = fields.ForeignKeyField(
    "models.PracticeQuestions", related_name="options", on_delete=fields.CASCADE
  )

  # Label seperti 'A', 'B', '1', dsb.
  option_label = fields.CharField(max_length=10)
  option_text = fields.TextField()

  # BooleanField untuk menentukan jawaban yang benar
  is_correct = fields.BooleanField(default=False)

  created_at = fields.DatetimeField(auto_now_add=True)

  class Meta:
    table = "practice_question_options"
    # Implementasi UNIQUE KEY uq_question_option_label (question_id, option_label)
    unique_together = (("question", "option_label"),)

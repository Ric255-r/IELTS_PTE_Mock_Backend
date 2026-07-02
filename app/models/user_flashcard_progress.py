from tortoise import fields

from app.core.audit import AuditableModel


class UserFlashcardProgress(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke User
  user = fields.ForeignKeyField(
    "models.User", related_name="flashcard_progress", on_delete=fields.CASCADE
  )

  # ForeignKey ke Flashcards
  flashcard = fields.ForeignKeyField(
    "models.Flashcards", related_name="user_progress", on_delete=fields.CASCADE
  )

  # Status hafalan user: 'BELUM_PAHAM' atau 'PAHAM'
  status = fields.CharField(max_length=15, default="BELUM_PAHAM")
  repetitions = fields.SmallIntField(default=0)  # Total kali dipelajari

  last_reviewed_at = fields.DatetimeField(null=True)
  next_review_at = fields.DatetimeField(null=True)

  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "user_flashcard_progress"
    unique_together = (("user", "flashcard"),)

from tortoise import fields

from app.core.audit import AuditableModel


class Flashcards(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke FlashcardDecks
  deck = fields.ForeignKeyField(
    "models.FlashcardDecks", related_name="cards", on_delete=fields.CASCADE
  )

  front_content = fields.TextField()  # Tanya / Istilah / Konsep
  back_content = fields.TextField()   # Jawab / Penjelasan / Definisi

  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "flashcards"

from tortoise import fields

from app.core.audit import AuditableModel


class FlashcardDecks(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)

  # ForeignKey ke StudyMaterials
  material = fields.ForeignKeyField(
    "models.StudyMaterials",
    related_name="flashcard_decks",
    on_delete=fields.CASCADE,
  )

  # ForeignKey ke User
  user = fields.ForeignKeyField(
    "models.User", related_name="flashcard_decks", on_delete=fields.CASCADE
  )

  title = fields.CharField(max_length=255)
  total_cards = fields.SmallIntField(default=0)

  # Melacak rentang halaman pembuatan dek ini
  page_start = fields.IntField(null=True)
  page_end = fields.IntField(null=True)

  # Sumber pembuatan: 'ORIGINAL_DOCUMENT' atau 'SUMMARY'
  source_type = fields.CharField(max_length=20, default="ORIGINAL_DOCUMENT")

  # Titik checkpoint indeks kartu terakhir yang dipelajari (0-indexed)
  last_studied_index = fields.IntField(default=0)

  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "flashcard_decks"

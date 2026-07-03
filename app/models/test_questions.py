from tortoise import fields
from app.core.audit import AuditableModel


class TestQuestions(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)

    section = fields.ForeignKeyField(
        "models.TestSections", related_name="questions", on_delete=fields.CASCADE
    )
    reading_passage = fields.ForeignKeyField(
        "models.ReadingPassages",
        related_name="questions",
        on_delete=fields.SET_NULL,
        null=True,
    )
    audio_source = fields.ForeignKeyField(
        "models.AudioSources",
        related_name="questions",
        on_delete=fields.SET_NULL,
        null=True,
    )
    writing_task = fields.ForeignKeyField(
        "models.WritingTasks",
        related_name="questions",
        on_delete=fields.SET_NULL,
        null=True,
    )
    speaking_prompt = fields.ForeignKeyField(
        "models.SpeakingPrompts",
        related_name="questions",
        on_delete=fields.SET_NULL,
        null=True,
    )

    # Opsi: 'MCQ', 'FILL_IN_BLANKS', 'ESSAY', 'READ_ALOUD', 'DESCRIBE_IMAGE', 'SUMMARIZE_TEXT', etc.
    question_type = fields.CharField(max_length=50)

    passage_text = fields.TextField(null=True)
    media_url = fields.CharField(max_length=500, null=True)
    question_text = fields.TextField()
    sample_answer = fields.TextField(null=True)

    # Menampung list pilihan ganda atau format isian dalam bentuk JSON
    options = fields.JSONField(null=True)

    order_number = fields.IntField(default=1)

    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "test_questions"

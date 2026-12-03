from tortoise import fields
from app.core.audit import AuditableModel


class UserAnswers(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)
    
    section_attempt = fields.ForeignKeyField(
        "models.SectionAttempts", related_name="answers", on_delete=fields.CASCADE
    )
    
    question = fields.ForeignKeyField(
        "models.TestQuestions", related_name="user_answers", on_delete=fields.CASCADE
    )
    
    user_answer_text = fields.TextField(null=True)
    user_audio_url = fields.CharField(max_length=500, null=True)
    
    # Untuk penilaian otomatis (Reading/Listening MCQ/FITB)
    is_correct = fields.BooleanField(null=True)
    
    # Penilaian per soal oleh AI (Writing/Speaking)
    score = fields.DecimalField(max_digits=5, decimal_places=2, null=True)
    ai_feedback = fields.TextField(null=True)
    # Opsi: 'NOT_REQUIRED', 'PENDING', 'GRADING', 'GRADED', 'FAILED'
    grading_status = fields.CharField(max_length=20, default="NOT_REQUIRED")
    
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "user_answers"

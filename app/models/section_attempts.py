from tortoise import fields
from app.core.audit import AuditableModel


class SectionAttempts(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)
    
    test_attempt = fields.ForeignKeyField(
        "models.MockTestAttempts", related_name="section_attempts", on_delete=fields.CASCADE
    )
    
    # Opsi: 'LISTENING', 'READING', 'WRITING', 'SPEAKING'
    section_type = fields.CharField(max_length=20)
    
    score = fields.DecimalField(max_digits=5, decimal_places=2, null=True)
    feedback = fields.TextField(null=True)
    
    # Opsi: 'NOT_STARTED', 'IN_PROGRESS', 'COMPLETED'
    status = fields.CharField(max_length=20, default="NOT_STARTED")

    current_question_id = fields.BigIntField(null=True)
    remaining_seconds = fields.IntField(null=True)
    timer_started_at = fields.DatetimeField(null=True)
    last_activity_at = fields.DatetimeField(null=True)
    
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "section_attempts"

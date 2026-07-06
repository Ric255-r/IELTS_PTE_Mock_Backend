from tortoise import fields
from app.core.audit import AuditableModel


class MockTestAttempts(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)

    user = fields.ForeignKeyField(
        "models.User", related_name="mock_test_attempts", on_delete=fields.CASCADE
    )

    mock_test = fields.ForeignKeyField(
        "models.MockTests", related_name="attempts", on_delete=fields.CASCADE
    )

    started_at = fields.DatetimeField(auto_now_add=True)
    completed_at = fields.DatetimeField(null=True)

    # Opsi: 'IN_PROGRESS', 'COMPLETED', 'GRADING'
    status = fields.CharField(max_length=20, default="IN_PROGRESS")

    # IELTS: Band score 0.0 - 9.0, PTE: Score 10 - 90
    overall_score = fields.DecimalField(max_digits=5, decimal_places=2, null=True)
    ai_feedback = fields.TextField(null=True)

    current_section_type = fields.CharField(max_length=30, null=True)
    current_question_id = fields.BigIntField(null=True)
    remaining_seconds = fields.IntField(null=True)
    timer_started_at = fields.DatetimeField(null=True)
    last_activity_at = fields.DatetimeField(null=True)

    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "mock_test_attempts"

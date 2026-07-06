from tortoise import fields

from app.core.audit import AuditableModel


class MockTestGenerationJobs(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)
    user = fields.ForeignKeyField(
        "models.User", related_name="mock_test_generation_jobs", on_delete=fields.CASCADE
    )
    mock_test = fields.ForeignKeyField(
        "models.MockTests",
        related_name="generation_jobs",
        on_delete=fields.SET_NULL,
        null=True,
    )

    test_type = fields.CharField(max_length=20)
    difficulty = fields.CharField(max_length=30)
    topic = fields.CharField(max_length=255, null=True)
    status = fields.CharField(max_length=30, default="QUEUED")
    progress_percent = fields.IntField(default=0)
    current_step = fields.CharField(max_length=100, null=True)
    generated_sections = fields.JSONField(null=True)
    failed_sections = fields.JSONField(null=True)
    quality_errors = fields.JSONField(null=True)
    error_message = fields.TextField(null=True)
    metadata = fields.JSONField(null=True)

    started_at = fields.DatetimeField(null=True)
    completed_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "mock_test_generation_jobs"

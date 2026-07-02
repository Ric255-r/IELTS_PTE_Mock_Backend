from tortoise import fields
from app.core.audit import AuditableModel


class MockTests(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)
    title = fields.CharField(max_length=255)
    
    # Opsi: 'IELTS', 'PTE'
    test_type = fields.CharField(max_length=20)
    
    total_duration_minutes = fields.IntField(default=180)
    is_active = fields.BooleanField(default=True)
    
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "mock_tests"

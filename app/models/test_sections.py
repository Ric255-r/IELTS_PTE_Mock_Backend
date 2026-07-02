from tortoise import fields
from app.core.audit import AuditableModel


class TestSections(AuditableModel):
    id = fields.BigIntField(pk=True, generated=True)
    
    mock_test = fields.ForeignKeyField(
        "models.MockTests", related_name="sections", on_delete=fields.CASCADE
    )
    
    # Opsi: 'LISTENING', 'READING', 'WRITING', 'SPEAKING'
    section_type = fields.CharField(max_length=20)
    instructions = fields.TextField(null=True)
    duration_minutes = fields.IntField(default=30)
    order_number = fields.IntField(default=1)
    
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "test_sections"

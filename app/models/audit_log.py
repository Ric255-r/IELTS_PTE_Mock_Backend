from tortoise import fields
from tortoise.models import Model

"""
 * Model penyimpanan audit trail.
 *
 * Model ini sengaja tidak mewarisi `AuditableModel` agar tidak
 * menimbulkan audit rekursif saat sistem menulis log audit.
 """


class AuditLog(Model):
  # Intentionally kept as a plain model to avoid recursive audit logging.
  id = fields.IntField(pk=True)
  actor_identifier = fields.CharField(max_length=100, null=True)
  actor_role = fields.CharField(max_length=50, null=True)
  action = fields.CharField(max_length=50)
  table_name = fields.CharField(max_length=100)
  record_id = fields.CharField(max_length=100, null=True)
  before_data = fields.JSONField(null=True)
  after_data = fields.JSONField(null=True)
  metadata = fields.JSONField(null=True)
  created_at = fields.DatetimeField(auto_now_add=True)

  class Meta:
    table = "audit_log"

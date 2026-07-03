from tortoise import fields

from app.core.audit import AuditableModel


class AudioSources(AuditableModel):
  id = fields.BigIntField(pk=True, generated=True)
  title = fields.CharField(max_length=255)
  topic = fields.CharField(max_length=255, null=True)
  source = fields.CharField(max_length=100)
  source_url = fields.CharField(max_length=1000, null=True)
  audio_url = fields.CharField(max_length=1000, null=True)
  transcript = fields.TextField(null=True)
  transcript_source = fields.CharField(max_length=255, null=True)
  duration_seconds = fields.IntField(null=True)
  accent = fields.CharField(max_length=100, null=True)
  cefr_level = fields.CharField(max_length=20, null=True)
  ielts_band = fields.DecimalField(max_digits=3, decimal_places=1, null=True)
  language = fields.CharField(max_length=50, default="en")
  license = fields.CharField(max_length=255, null=True)
  metadata = fields.JSONField(null=True)
  is_active = fields.BooleanField(default=True)
  created_at = fields.DatetimeField(auto_now_add=True)
  updated_at = fields.DatetimeField(auto_now=True)

  class Meta:
    table = "audio_sources"


from tortoise import fields
from tortoise.models import Model

class StudyMaterials(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "study_materials"

class MaterialPages(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "material_pages"

class MaterialChunks(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "material_chunks"

class MaterialChunkEmbeddings(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "material_chunk_embeddings"

class MaterialSummaries(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "material_summaries"

class MaterialFeedbacks(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "material_feedbacks"

class UserMaterialProgress(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "user_material_progress"

class AIProcessingJobs(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_processing_jobs"

class AIChatSessions(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_chat_sessions"

class AIChatMessages(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_chat_messages"

class AIChatMessageSources(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_chat_message_sources"

class AIChatPracticeSessions(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_chat_practice_sessions"

class AIChatPracticeMessages(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_chat_practice_messages"

class AIChatPracticeMessageSources(Model):
    id = fields.IntField(pk=True)
    class Meta:
        table = "ai_chat_practice_sources"

from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.study_materials import (
  StudyMaterials,
  MaterialPages,
  MaterialChunks,
  MaterialChunkEmbeddings,
  MaterialSummaries,
  MaterialFeedbacks,
  UserMaterialProgress,
  AIProcessingJobs,
  AIChatSessions,
  AIChatMessages,
  AIChatMessageSources,
  AIChatPracticeSessions,
  AIChatPracticeMessages,
  AIChatPracticeMessageSources,
)
from app.models.practice_sets import PracticeSets
from app.models.practice_questions import PracticeQuestions
from app.models.practice_question_options import PracticeQuestionOptions
from app.models.practice_attemps import PracticeAttempts
from app.models.practice_answers import PracticeAnswers
from app.models.notifications import Notifications
from app.models.study_plans import StudyPlans
from app.models.gained_achievements import GainedAchievements
from app.models.flashcard_decks import FlashcardDecks
from app.models.flashcards import Flashcards
from app.models.user_flashcard_progress import UserFlashcardProgress
from app.models.mock_tests import MockTests
from app.models.test_sections import TestSections
from app.models.test_questions import TestQuestions
from app.models.mock_test_attempts import MockTestAttempts
from app.models.mock_test_generation_jobs import MockTestGenerationJobs
from app.models.section_attempts import SectionAttempts
from app.models.user_answers import UserAnswers
from app.models.audio_sources import AudioSources
from app.models.reading_passages import ReadingPassages
from app.models.writing_tasks import WritingTasks
from app.models.speaking_prompts import SpeakingPrompts
from app.models.app_settings import AppSettings

__all__ = [
  "AuditLog",
  "User",
  "StudyMaterials",
  "MaterialPages",
  "MaterialChunks",
  "MaterialChunkEmbeddings",
  "MaterialSummaries",
  "MaterialFeedbacks",
  "UserMaterialProgress",
  "AIProcessingJobs",
  "AIChatSessions",
  "AIChatMessages",
  "AIChatMessageSources",
  "AIChatPracticeSessions",
  "AIChatPracticeMessages",
  "AIChatPracticeMessageSources",
  "PracticeSets",
  "PracticeQuestions",
  "PracticeQuestionOptions",
  "PracticeAttempts",
  "PracticeAnswers",
  "Notifications",
  "StudyPlans",
  "GainedAchievements",
  "FlashcardDecks",
  "Flashcards",
  "UserFlashcardProgress",
  "MockTests",
  "TestSections",
  "TestQuestions",
  "MockTestAttempts",
  "MockTestGenerationJobs",
  "SectionAttempts",
  "UserAnswers",
  "AudioSources",
  "ReadingPassages",
  "WritingTasks",
  "SpeakingPrompts",
  "AppSettings",
]

from fastapi import APIRouter

from app.routers.auth_router import router as auth_router
from app.routers.internal_router import router as internal_router
from app.routers.realtime_router import router as realtime_router
from app.routers.user_router import router as user_router
from app.routers.practice_sets_router import router as practice_sets_router
from app.routers.practice_questions_router import router as practice_questions_router
from app.routers.practice_question_options_router import (
  router as practice_question_options_router,
)
from app.routers.practice_attemps_router import router as practice_attemps_router
from app.routers.practice_answers_router import router as practice_answers_router
from app.routers.gamification_router import router as gamification_router
from app.routers.notifications_router import router as notifications_router
from app.routers.study_plans_router import router as study_plans_router
from app.routers.flashcards_router import router as flashcards_router
from app.routers.mock_test_router import router as mock_test_router

api_router = APIRouter(prefix="/api")
api_router.include_router(internal_router)
api_router.include_router(auth_router)
api_router.include_router(user_router)
api_router.include_router(realtime_router)
api_router.include_router(practice_sets_router)
api_router.include_router(practice_questions_router)
api_router.include_router(practice_question_options_router)
api_router.include_router(practice_attemps_router)
api_router.include_router(practice_answers_router)
api_router.include_router(gamification_router)
api_router.include_router(notifications_router)
api_router.include_router(study_plans_router)
api_router.include_router(flashcards_router)
api_router.include_router(mock_test_router)

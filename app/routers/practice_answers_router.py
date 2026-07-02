from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.practice_answers_controller import submit_practice_answer
from app.dependencies import require_authenticated_user
from app.schemas.requests.practice_answers import SubmitPracticeAnswerRequest


router = APIRouter(prefix="/practice-attempts", tags=["Practice Answers"])


@router.post("/{attempt_id}/answers")
async def submit_practice_answer_route(
  attempt_id: int,
  request: SubmitPracticeAnswerRequest,
  background_tasks: BackgroundTasks,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await submit_practice_answer(attempt_id, request, auth_user, background_tasks)

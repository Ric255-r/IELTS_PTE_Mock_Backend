from fastapi import APIRouter, BackgroundTasks, Depends, Form, File, UploadFile, Request
from fastapi_jwt import JwtAuthorizationCredentials

from app.dependencies import require_authenticated_user
from app.controllers.mock_test_controller import (
    get_available_mock_tests,
    get_user_mock_test_history,
    start_mock_test,
    submit_question_answer,
    finish_mock_test,
    get_mock_test_results,
)
from app.controllers.mock_test_generator_controller import generate_mock_test_from_ai

router = APIRouter(prefix="/mock-tests", tags=["Mock Tests"])


@router.post("/generate")
async def generate_mock_test_route(
    test_type: str = "IELTS",
    difficulty: str = "MEDIUM",
    topic: str | None = None,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await generate_mock_test_from_ai(test_type, difficulty, topic)


@router.get("")
async def get_available_mock_tests_route():
    return await get_available_mock_tests()


@router.get("/history")
async def get_user_mock_test_history_route(
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_user_mock_test_history(auth_user)


@router.post("/{id}/start")
async def start_mock_test_route(
    id: int,
    request: Request,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await start_mock_test(id, auth_user, request)


@router.post("/attempts/{attempt_id}/submit-answer")
async def submit_question_answer_route(
    attempt_id: int,
    background_tasks: BackgroundTasks,
    question_id: int = Form(...),
    user_answer_text: str = Form(None),
    audio_file: UploadFile = File(None),
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await submit_question_answer(
        attempt_id=attempt_id,
        question_id=question_id,
        user_answer_text=user_answer_text,
        audio_file=audio_file,
        auth_user=auth_user,
        background_tasks=background_tasks
    )


@router.post("/attempts/{attempt_id}/finish")
async def finish_mock_test_route(
    attempt_id: int,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await finish_mock_test(attempt_id, auth_user)


@router.get("/attempts/{attempt_id}/results")
async def get_mock_test_results_route(
    attempt_id: int,
    request: Request,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_mock_test_results(attempt_id, auth_user, request)






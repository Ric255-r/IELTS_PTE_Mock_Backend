from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from fastapi_jwt import JwtAuthorizationCredentials
from pydantic import BaseModel

from app.controllers.mock_test_controller import (
    finish_mock_test,
    get_available_mock_tests,
    get_mock_test_attempt,
    get_mock_test_results,
    get_mock_test_settings,
    get_user_mock_test_history,
    start_mock_test,
    submit_question_answer,
    sync_mock_test_timer,
    update_mock_test_settings,
)
from app.controllers.mock_test_generator_controller import (
    enqueue_mock_test_generation,
    get_mock_test_generation_job,
)
from app.dependencies import require_authenticated_user

router = APIRouter(prefix="/mock-tests", tags=["Mock Tests"])


class MockTestSettingsUpdateBody(BaseModel):
    strict_navigation: bool


@router.get("/settings")
async def get_mock_test_settings_route(
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_mock_test_settings(auth_user)


@router.put("/settings")
async def update_mock_test_settings_route(
    payload: MockTestSettingsUpdateBody,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await update_mock_test_settings(payload.strict_navigation, auth_user)


@router.post("/generate")
async def generate_mock_test_route(
    background_tasks: BackgroundTasks,
    test_type: str = "IELTS",
    difficulty: str = "MEDIUM",
    topic: str | None = None,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await enqueue_mock_test_generation(background_tasks, auth_user, test_type, difficulty, topic)


@router.get("/generation-jobs/{job_id}")
async def get_mock_test_generation_job_route(
    job_id: int,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_mock_test_generation_job(job_id, auth_user)


@router.get("")
async def get_available_mock_tests_route(
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_available_mock_tests(auth_user)


@router.get("/history")
async def get_user_mock_test_history_route(
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_user_mock_test_history(auth_user)


@router.post("/{id}/start")
async def start_mock_test_route(
    id: int,
    request: Request,
    restart: bool = False,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await start_mock_test(id, auth_user, request, restart=restart)


@router.get("/attempts/{attempt_id}")
async def get_mock_test_attempt_route(
    attempt_id: int,
    request: Request,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_mock_test_attempt(attempt_id, auth_user, request)


@router.post("/attempts/{attempt_id}/sync-timer")
async def sync_mock_test_timer_route(
    attempt_id: int,
    section_type: str = Form(...),
    question_id: int | None = Form(None),
    remaining_seconds: int = Form(...),
    paused: bool = Form(False),
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await sync_mock_test_timer(
        attempt_id=attempt_id,
        section_type=section_type,
        question_id=question_id,
        remaining_seconds=remaining_seconds,
        auth_user=auth_user,
        paused=paused,
    )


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
        background_tasks=background_tasks,
    )


@router.post("/attempts/{attempt_id}/finish")
async def finish_mock_test_route(
    attempt_id: int,
    background_tasks: BackgroundTasks,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await finish_mock_test(attempt_id, auth_user, background_tasks)


@router.get("/attempts/{attempt_id}/results")
async def get_mock_test_results_route(
    attempt_id: int,
    request: Request,
    auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
    return await get_mock_test_results(attempt_id, auth_user, request)

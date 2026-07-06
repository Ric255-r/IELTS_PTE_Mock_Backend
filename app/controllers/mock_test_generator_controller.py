from datetime import datetime

from fastapi import BackgroundTasks, HTTPException
from fastapi_jwt import JwtAuthorizationCredentials

from app.core.serializer import serialize_data
from app.dependencies.auth import token_subject
from app.models import MockTestGenerationJobs
from app.services.mock_tests import MockTestService


async def enqueue_mock_test_generation(
  background_tasks: BackgroundTasks,
  auth_user: JwtAuthorizationCredentials,
  test_type: str = "IELTS",
  difficulty: str = "MEDIUM",
  topic: str | None = None,
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  job = await MockTestGenerationJobs.create(
    user_id=user_id,
    test_type=test_type.upper(),
    difficulty=difficulty.upper(),
    topic=topic,
    status="QUEUED",
    progress_percent=0,
    current_step="Queued for generation",
    generated_sections=[],
    failed_sections={},
    quality_errors=[],
  )
  background_tasks.add_task(_run_generation_job, job.id, user_id, test_type, difficulty, topic)
  return {
    "status": "success",
    "message": "Mock test generation job queued",
    "data": serialize_data(job),
  }


async def get_mock_test_generation_job(
  job_id: int, auth_user: JwtAuthorizationCredentials
) -> dict:
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  job = await MockTestGenerationJobs.filter(id=job_id, user_id=user_id).prefetch_related("mock_test").first()
  if not job:
    raise HTTPException(status_code=404, detail="Generation job tidak ditemukan")
  data = serialize_data(job)
  if job.mock_test:
    data["mock_test"] = serialize_data(job.mock_test)
  return {"status": "success", "data": data}


async def generate_mock_test_from_ai(
  auth_user: JwtAuthorizationCredentials,
  test_type: str = "IELTS",
  difficulty: str = "MEDIUM",
  topic: str | None = None,
) -> dict:
  """Compatibility path for callers that still expect synchronous generation."""
  subject = token_subject(auth_user)
  user_id = subject.get("id")
  service = MockTestService()
  result = await service.generate_mock_test(test_type, difficulty, topic, owner_user_id=user_id)
  is_ready = result.mock_test.generation_status == "READY"
  return {
    "status": "success" if is_ready else "failed",
    "message": "Mock test generation completed and passed validation"
    if is_ready
    else "Mock test generation did not pass validation and is not available yet.",
    "data": serialize_data(result.mock_test),
    "generated_sections": result.generated_sections,
    "failed_sections": result.failed_sections,
    "quality_errors": result.quality_errors,
  }


async def _run_generation_job(
  job_id: int,
  user_id: int,
  test_type: str,
  difficulty: str,
  topic: str | None,
) -> None:
  job = await MockTestGenerationJobs.get_or_none(id=job_id)
  if not job:
    return

  async def update_progress(step: str, percent: int) -> None:
    active_job = await MockTestGenerationJobs.get_or_none(id=job_id)
    if not active_job:
      return
    active_job.current_step = step
    active_job.progress_percent = percent
    await active_job.save()

  try:
    job.status = "RUNNING"
    job.started_at = datetime.now()
    job.current_step = "Starting generation"
    job.progress_percent = 1
    await job.save()

    service = MockTestService()
    result = await service.generate_mock_test(
      test_type,
      difficulty,
      topic,
      owner_user_id=user_id,
      progress_callback=update_progress,
    )

    job.mock_test_id = result.mock_test.id
    job.generated_sections = result.generated_sections
    job.failed_sections = result.failed_sections
    job.quality_errors = result.quality_errors
    job.status = "COMPLETED" if result.mock_test.generation_status == "READY" else "FAILED"
    job.error_message = result.mock_test.generation_error
    job.current_step = "Completed" if job.status == "COMPLETED" else "Validation failed"
    job.progress_percent = 100
    job.completed_at = datetime.now()
    await job.save()
  except Exception as exc:
    failed_job = await MockTestGenerationJobs.get_or_none(id=job_id)
    if not failed_job:
      return
    failed_job.status = "FAILED"
    failed_job.error_message = str(exc)
    failed_job.current_step = "Generation failed"
    failed_job.progress_percent = 100
    failed_job.completed_at = datetime.now()
    await failed_job.save()

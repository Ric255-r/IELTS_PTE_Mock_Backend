from fastapi import APIRouter, Depends

from app.controllers.internal_controller import run_internal_job
from app.dependencies import verify_internal_job_token

"""
 * Router untuk endpoint job internal.
 """

router = APIRouter(prefix="/internal", tags=["Internal"])


@router.post("/jobs/run", dependencies=[Depends(verify_internal_job_token)])
async def run_job():
  return await run_internal_job()

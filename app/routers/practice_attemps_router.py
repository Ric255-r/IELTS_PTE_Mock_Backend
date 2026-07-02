from fastapi import APIRouter, Depends
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.practice_attemps_controller import (
  finish_practice_attempt,
  get_practice_attempt_detail,
)
from app.controllers.practice_pdf_controller import generate_practice_attempt_pdf
from app.dependencies import require_authenticated_user


router = APIRouter(prefix="/practice-attempts", tags=["Practice Attempts"])


@router.get("/{attempt_id}")
async def get_practice_attempt_detail_route(
  attempt_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_practice_attempt_detail(attempt_id, auth_user)


@router.get("/{attempt_id}/pdf")
async def get_practice_attempt_pdf_route(
  attempt_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await generate_practice_attempt_pdf(attempt_id, auth_user)


@router.post("/{attempt_id}/finish")
async def finish_practice_attempt_route(
  attempt_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await finish_practice_attempt(attempt_id, auth_user)


from fastapi import APIRouter, Depends
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.practice_attemps_controller import start_practice_attempt
from app.controllers.practice_sets_controller import get_practice_set_detail
from app.controllers.practice_pdf_controller import generate_practice_set_pdf
from app.dependencies import require_authenticated_user


router = APIRouter(prefix="/practice-sets", tags=["Practice Sets"])


@router.get("/{practice_set_id}")
async def get_practice_set_detail_route(
  practice_set_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_practice_set_detail(practice_set_id, auth_user)


@router.get("/{practice_set_id}/pdf")
async def get_practice_set_pdf_route(
  practice_set_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await generate_practice_set_pdf(practice_set_id, auth_user)


@router.post("/{practice_set_id}/attempts", status_code=201)
async def start_practice_attempt_route(
  practice_set_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await start_practice_attempt(practice_set_id, auth_user)


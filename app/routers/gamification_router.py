from fastapi import APIRouter, Depends
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.gamification_controller import (
  add_xp,
  check_and_unlock_achievements,
  get_achievements,
  get_gamification_profile,
  update_daily_streak,
)
from app.dependencies import require_authenticated_user

router = APIRouter(prefix="/gamification", tags=["Gamification"])


def _user_id(creds: JwtAuthorizationCredentials) -> int:
  subject = creds.subject if hasattr(creds, "subject") else creds
  return subject["id"]


@router.get("/me", dependencies=[Depends(require_authenticated_user)])
async def my_gamification(
  creds: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_gamification_profile(_user_id(creds))


@router.get("/me/achievements", dependencies=[Depends(require_authenticated_user)])
async def my_achievements(
  creds: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_achievements(_user_id(creds))


@router.post("/me/xp", dependencies=[Depends(require_authenticated_user)])
async def add_my_xp(
  amount: int = 1,
  creds: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await add_xp(_user_id(creds), amount)


@router.post("/me/streak", dependencies=[Depends(require_authenticated_user)])
async def update_my_streak(
  creds: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await update_daily_streak(_user_id(creds))


@router.post("/me/check-achievements", dependencies=[Depends(require_authenticated_user)])
async def refresh_my_achievements(
  creds: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await check_and_unlock_achievements(_user_id(creds))

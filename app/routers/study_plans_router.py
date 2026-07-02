from fastapi import APIRouter, Depends, Query
from fastapi_jwt import JwtAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from app.controllers.study_plans_controller import (
  generate_study_plan,
  get_latest_study_plan,
  get_study_plan_detail,
  list_my_study_plans_history,
  list_my_study_plans_dates,
  update_study_plan_tasks,
)
from app.dependencies import require_authenticated_user


class UpdateTaskStatusRequest(BaseModel):
  task_index: int
  is_completed: bool


class GenerateStudyPlanRequest(BaseModel):
  target_date: Optional[str] = None
  material_ids: list[int] = []


router = APIRouter(prefix="/study-plans", tags=["Study Plans"])


@router.get("/me/latest")
async def get_latest_study_plan_route(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_latest_study_plan(auth_user)


@router.post("/me/generate")
async def generate_study_plan_route(
  body: GenerateStudyPlanRequest,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await generate_study_plan(
    auth_user,
    target_date=body.target_date,
    material_ids=body.material_ids,
  )


@router.get("/me/history")
async def list_my_study_plans_history_route(
  limit: int = Query(10, ge=1, le=100),
  offset: int = Query(0, ge=0),
  date: str = Query(None),
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await list_my_study_plans_history(auth_user, limit, offset, date)


@router.get("/me/history/dates")
async def list_my_study_plans_dates_route(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await list_my_study_plans_dates(auth_user)


@router.get("/{id}")
async def get_study_plan_detail_route(
  id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_study_plan_detail(id, auth_user)


@router.put("/{id}/tasks")
async def update_study_plan_tasks_route(
  id: int,
  body: UpdateTaskStatusRequest,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await update_study_plan_tasks(
    study_plan_id=id,
    task_index=body.task_index,
    is_completed=body.is_completed,
    auth_user=auth_user,
  )

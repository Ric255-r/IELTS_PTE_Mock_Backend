from fastapi import APIRouter, Depends, BackgroundTasks

from app.controllers.user_controller import (
  create_user,
  delete_user,
  get_current_user_settings,
  get_user_detail,
  list_users,
  submit_support_request,
  update_current_user_settings,
  update_user,
)
from app.dependencies import require_authenticated_user
from app.schemas.requests.auth import (
  CurrentUserSettingsUpdateRequest,
  SupportRequest,
  UserCreateRequest,
  UserUpdateRequest,
)

"""
 * Router CRUD user.
 *
 * Pola alur:
 * - Router menerima request dan dependency auth.
 * - Router memanggil controller.
 * - Error ditangani secara terpusat oleh global exception handler.
 """

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", dependencies=[Depends(require_authenticated_user)])
async def get_users():
  return await list_users()


@router.get("/me", dependencies=[Depends(require_authenticated_user)])
async def get_me(current_user=Depends(require_authenticated_user)):
  subject = current_user.subject if hasattr(current_user, "subject") else current_user
  return await get_user_detail(subject["id"])


@router.get("/me/settings")
async def get_current_user_settings_route(
  auth_user=Depends(require_authenticated_user),
):
  return await get_current_user_settings(auth_user)


@router.put("/me/settings")
async def update_current_user_settings_route(
  payload: CurrentUserSettingsUpdateRequest,
  auth_user=Depends(require_authenticated_user),
):
  return await update_current_user_settings(auth_user, payload)


@router.post("/me/support-requests", status_code=201)
async def submit_support_request_route(
  payload: SupportRequest,
  auth_user=Depends(require_authenticated_user),
):
  return await submit_support_request(auth_user, payload)


@router.get("/{user_id}", dependencies=[Depends(require_authenticated_user)])
async def get_user(user_id: int):
  return await get_user_detail(user_id)


@router.post("/register")
async def create_user_route(payload: UserCreateRequest, background_tasks: BackgroundTasks):
  return await create_user(payload, background_tasks)


@router.put("/{user_id}", dependencies=[Depends(require_authenticated_user)])
async def update_user_route(user_id: int, payload: UserUpdateRequest):
  return await update_user(user_id, payload)


@router.delete("/{user_id}", dependencies=[Depends(require_authenticated_user)])
async def delete_user_route(user_id: int):
  return await delete_user(user_id)

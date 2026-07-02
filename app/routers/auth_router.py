from fastapi import APIRouter, Depends, Security, BackgroundTasks
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.auth_controller import (
  get_current_user,
  login_user_with_google,
  login_user,
  refresh_user_token,
  verify_user_otp,
  resend_user_otp,
  forgot_password,
  verify_forgot_password_otp,
  reset_password,
  change_password,
)
from app.dependencies import require_authenticated_user
from app.schemas.requests.auth import (
  GoogleLoginRequest,
  LoginRequest,
  OTPVerifyRequest,
  OTPResendRequest,
  ForgotPasswordRequest,
  ForgotPasswordVerifyRequest,
  ResetPasswordRequest,
  ChangePasswordRequest,
)
from jwt_auth import refresh_security

"""
 * Router autentikasi.
 *
 * Endpoint pada file ini bertugas untuk login, membaca user aktif,
 * dan refresh token.
 """

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login")
async def login(payload: LoginRequest):
  return await login_user(payload)


@router.post("/google/mobile")
async def login_google_mobile(payload: GoogleLoginRequest):
  return await login_user_with_google(payload)


@router.get("/me")
async def me(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  return await get_current_user(auth_user)


@router.post("/refresh-token")
async def refresh_token(
  auth_user: JwtAuthorizationCredentials = Security(refresh_security),
):
  return await refresh_user_token(auth_user)


@router.post("/verify-otp")
async def verify_otp(payload: OTPVerifyRequest):
  return await verify_user_otp(payload)


@router.post("/resend-otp")
async def resend_otp(payload: OTPResendRequest, background_tasks: BackgroundTasks):
  return await resend_user_otp(payload, background_tasks)


@router.post("/forgot-password")
async def forgot_password_route(
  payload: ForgotPasswordRequest,
  background_tasks: BackgroundTasks,
):
  return await forgot_password(
    payload,
    background_tasks,
  )


@router.post("/verify-forgot-password-otp")
async def verify_forgot_route(
  payload: ForgotPasswordVerifyRequest,
):
  return await verify_forgot_password_otp(
    payload,
  )


@router.post("/reset-password")
async def reset_password_route(
  payload: ResetPasswordRequest,
):
  return await reset_password(
    payload,
  )


@router.post("/change-password")
async def change_password_route(
  payload: ChangePasswordRequest,
  auth_user=Depends(require_authenticated_user),
):
  return await change_password(auth_user, payload)


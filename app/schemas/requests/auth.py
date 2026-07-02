from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
  email: str
  password: str = Field(min_length=1)


class GoogleLoginRequest(BaseModel):
  id_token: str = Field(min_length=1)


class UserCreateRequest(BaseModel):
  name: str = Field(min_length=1, max_length=100)
  email: str = Field(min_length=3, max_length=150)
  password: str = Field(min_length=1, max_length=255)
  is_active: bool = True


class UserUpdateRequest(BaseModel):
  name: str | None = Field(default=None, min_length=1, max_length=100)
  email: str | None = Field(default=None, min_length=3, max_length=150)
  password: str | None = Field(default=None, min_length=1, max_length=255)
  is_active: bool | None = None


class CurrentUserSettingsUpdateRequest(BaseModel):
  name: str = Field(min_length=1, max_length=100)


class SupportRequest(BaseModel):
  subject: str = Field(min_length=3, max_length=150)
  message: str = Field(min_length=10, max_length=2000)


class OTPVerifyRequest(BaseModel):
  email: str = Field(min_length=3, max_length=150)
  otp: str = Field(min_length=6, max_length=6)


class OTPResendRequest(BaseModel):
  email: str = Field(min_length=3, max_length=150)


class ForgotPasswordRequest(BaseModel):
  email: str = Field(
    min_length=3,
    max_length=150,
  )


class ForgotPasswordVerifyRequest(BaseModel):
  email: str = Field(
    min_length=3,
    max_length=150,
  )

  otp: str = Field(
    min_length=6,
    max_length=6,
  )


class ResetPasswordRequest(BaseModel):
  email: str = Field(
    min_length=3,
    max_length=150,
  )

  otp: str = Field(
    min_length=6,
    max_length=6,
  )

  new_password: str = Field(
    min_length=1,
    max_length=255,
  )


class ChangePasswordRequest(BaseModel):
  old_password: str = Field(min_length=1)
  new_password: str = Field(min_length=6, max_length=255)


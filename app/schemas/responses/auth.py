from pydantic import BaseModel, EmailStr


class TokenResponse(BaseModel):
  access_token: str
  refresh_token: str


class UserResponse(BaseModel):
  id: int
  name: str
  email: EmailStr
  provider: str
  avatar_url: str | None = None
  is_active: bool

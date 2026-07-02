from fastapi import APIRouter, Depends

from app.dependencies import require_authenticated_user


router = APIRouter(prefix="/practice-questions", tags=["Practice Questions"])

from fastapi import APIRouter, BackgroundTasks, Depends, Body
from fastapi_jwt import JwtAuthorizationCredentials

from app.controllers.flashcards_controller import (
  generate_flashcard_deck_from_summary,
  get_flashcard_deck_cards,
  list_flashcard_decks,
  reset_deck_progress,
  save_flashcard_progress,
  save_deck_checkpoint,
)
from app.dependencies import require_authenticated_user

router = APIRouter(prefix="/flashcards", tags=["Flashcards"])


@router.get("/decks")
async def list_flashcard_decks_route(
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  """
  Mendapatkan daftar semua dek flashcard milik user aktif.
  """
  return await list_flashcard_decks(auth_user)


@router.get("/decks/{deck_id}/cards")
async def get_flashcard_deck_cards_route(
  deck_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  """
  Mendapatkan daftar semua kartu tanya-jawab di dalam dek tertentu.
  """
  return await get_flashcard_deck_cards(deck_id, auth_user)


@router.post("/decks/{deck_id}/reset")
async def reset_deck_progress_route(
  deck_id: int,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  """
  Mereset progress/status hafalan dari semua kartu di dalam dek tertentu.
  """
  return await reset_deck_progress(deck_id, auth_user)


@router.post("/{card_id}/progress")
async def save_flashcard_progress_route(
  card_id: int,
  status: str = Body(..., embed=True),
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  """
  Menyimpan jawaban / progress hafalan pengguna ('PAHAM' atau 'BELUM_PAHAM') pada kartu tertentu.
  """
  return await save_flashcard_progress(card_id, status, auth_user)


@router.post("/decks/{deck_id}/checkpoint")
async def save_deck_checkpoint_route(
  deck_id: int,
  index: int = Body(..., embed=True),
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  """
  Menyimpan checkpoint indeks kartu terakhir yang dipelajari pada dek tertentu.
  Dilengkapi pengaman pencocokan user_id.
  """
  return await save_deck_checkpoint(deck_id, index, auth_user)


@router.post("/materials/{material_id}/generate-from-summary")
async def generate_flashcard_deck_from_summary_route(
  material_id: int,
  background_tasks: BackgroundTasks,
  auth_user: JwtAuthorizationCredentials = Depends(require_authenticated_user),
):
  """
  Memulai proses AI untuk generate dek flashcard baru langsung dari ringkasan cerdas yang sudah ada.
  """
  return await generate_flashcard_deck_from_summary(
    material_id=material_id,
    auth_user=auth_user,
    background_tasks=background_tasks,
  )

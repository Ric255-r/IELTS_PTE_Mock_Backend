from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.database import init_tortoise
from app.core.error_handler import register_exception_handlers
from app.routers import api_router
from utils.logging_config import app_logger, configure_uvicorn_logging
import os

"""
 * Bootstrap utama aplikasi FastAPI.
 *
 * Mekanisme:
 * - Mengaktifkan logging aplikasi dan uvicorn.
 * - Menambahkan middleware CORS global.
 * - Mendaftarkan exception handler terpusat.
 * - Menginisialisasi koneksi Tortoise ORM.
 * - Memasang seluruh router API dan health check.
 """

configure_uvicorn_logging()

app = FastAPI(title="Backend Template FastAPI")
app.add_middleware(
  CORSMiddleware,
  allow_origins=["*"],
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)

# Pastikan folder storage ada
os.makedirs("storage", exist_ok=True)
app.mount("/storage", StaticFiles(directory="storage"), name="storage")

init_tortoise(app)
register_exception_handlers(app)
app.include_router(api_router)

health_router = APIRouter(tags=["Health"])


@health_router.get("/health")
async def health_check():
  """
   * Endpoint sederhana untuk health check service.
   *
   * @return dict Status aplikasi.
   """
  return {"status": "ok"}


app.include_router(health_router)
app_logger.info("Application routes loaded")

if __name__ == "__main__":
  import uvicorn

  uvicorn.run(app, host="0.0.0.0", port=8000)

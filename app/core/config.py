import os
from pathlib import Path

from dotenv import load_dotenv

"""
 * Utilitas konfigurasi aplikasi.
 *
 * File ini bertanggung jawab membaca konfigurasi koneksi database,
 * secret JWT, dan token internal dari environment variable.
 """

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE, override=True)

AI_CONTEXT_CONFIG_DOCS = """
Panduan konfigurasi context prompt AI:

MAX_PROMPT_CONTEXT_CHARS
  Batas maksimal karakter konteks mentah yang boleh dikirim ke AI.
  Nilai ini dipakai saat aplikasi mengambil isi materi asli, potongan dokumen,
  atau konteks belajar utama sebelum prompt dikirim ke model.

SUMMARY_BATCH_CONTEXT_CHARS
  Batas karakter untuk tahap ringkasan bertahap atau map-reduce.
  Nilai ini dipakai saat aplikasi mengelompokkan chunk materi menjadi batch
  ringkasan, serta saat mengompresi gabungan ringkasan sebelum final summary.

Jika kedua nilai sama besar:
  Sistem lebih longgar. AI dapat menerima konteks mentah dan kumpulan ringkasan
  sementara dalam ukuran yang sama besar. Compression lebih jarang terjadi,
  tetapi request AI bisa lebih berat, lebih lambat, dan lebih boros token.

Jika SUMMARY_BATCH_CONTEXT_CHARS lebih kecil dari MAX_PROMPT_CONTEXT_CHARS:
  Sistem tetap bisa membaca konteks mentah yang besar, tetapi hasil ringkasan
  sementara akan dijaga lebih ringkas sebelum masuk tahap final. Ini biasanya
  lebih stabil dan hemat token, tetapi detail kecil lebih mungkin tersaring.

Catatan:
  Satuan kedua konfigurasi ini adalah karakter, bukan token. Jumlah token aktual
  tetap bergantung pada tokenizer model AI dan isi teks yang dikirim.
"""


def read_db_config() -> dict:
  """
  * Membaca konfigurasi database dari environment variable.
  *
  * @return dict Konfigurasi database terstruktur.
  * @throws ValueError Jika ada variable wajib yang belum diisi.
  """
  db_name = os.getenv("DB_NAME")
  host = os.getenv("DB_HOST")
  user = os.getenv("DB_USER")
  password = os.getenv("DB_PASSWORD", "")
  port = os.getenv("DB_PORT", "3306")

  missing_values = [
    key
    for key, value in {
      "DB_NAME": db_name,
      "DB_HOST": host,
      "DB_USER": user,
    }.items()
    if not value
  ]
  if missing_values:
    raise ValueError(
      f"Missing required database environment variables: {', '.join(missing_values)}"
    )

  return {
    "db_name": db_name,
    "host": host,
    "user": user,
    "password": password,
    "port": int(port),
  }


def build_mysql_dsn(config: dict) -> str:
  """
  * Menyusun DSN MySQL untuk dipakai oleh Tortoise ORM.
  *
  * @param dict config Hasil pembacaan konfigurasi database.
  * @return str DSN koneksi database.
  """
  password_segment = f":{config['password']}" if config["password"] else ""
  return (
    f"mysql://{config['user']}{password_segment}"
    f"@{config['host']}:{config['port']}/{config['db_name']}"
  )


def get_internal_job_token() -> str | None:
  """
  * Mengambil token internal job dari environment variable.
  *
  * @return str|None Token internal jika tersedia.
  """
  return os.getenv("INTERNAL_JOB_TOKEN")


def get_access_secret() -> str:
  """
  * Mengambil secret untuk access token JWT.
  *
  * @return str Secret access token.
  """
  return os.getenv("JWT_ACCESS_SECRET", "change-me")


def get_refresh_secret() -> str:
  """
  * Mengambil secret untuk refresh token JWT.
  *
  * @return str Secret refresh token.
  """
  return os.getenv("JWT_REFRESH_SECRET", "change-me")


def get_google_client_id() -> str | None:
  """
  * Mengambil Google OAuth client ID untuk verifikasi ID token.
  *
  * @return str|None Client ID Google jika tersedia.
  """
  return os.getenv("GOOGLE_CLIENT_ID_WEB") or os.getenv("GOOGLE_CLIENT_ID")


def get_deepseek_api_key() -> str | None:
  """
  * Mengambil API key DeepSeek yang dipakai lewat OpenAI SDK.
  *
  * @return str|None API key DeepSeek jika tersedia.
  """
  return os.getenv("DEEPSEEK_API_KEY")


def get_deepseek_base_url() -> str:
  """
  * Mengambil base URL DeepSeek OpenAI-compatible API.
  *
  * @return str Base URL DeepSeek.
  """
  return os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")


def get_deepseek_chat_model() -> str:
  """
  * Mengambil nama model chat DeepSeek.
  *
  * @return str Nama model DeepSeek.
  """
  return os.getenv("DEEPSEEK_CHAT_MODEL", "deepseek-v4-pro")


def get_deepseek_chat_model_flash() -> str:
  """
  * Mengambil nama model chat DeepSeek.
  *
  * @return str Nama model DeepSeek.
  """
  return os.getenv("DEEPSEEK_CHAT_MODEL_FLASH", "deepseek-v4-flash")


def get_max_prompt_context_chars() -> int:
  """
  * Mengambil batas maksimal karakter konteks prompt AI.
  *
  * @return int Batas karakter konteks prompt.
  """
  return int(os.getenv("MAX_PROMPT_CONTEXT_CHARS", "48000"))


def get_summary_batch_context_chars() -> int:
  """
  * Mengambil batas maksimal karakter batch ringkasan AI.
  *
  * Nilai ini dipakai untuk proses map-reduce summary, bukan sebagai batas
  * utama semua prompt AI. Biasanya boleh lebih kecil dari
  * MAX_PROMPT_CONTEXT_CHARS agar tahap final summary lebih stabil.
  *
  * @return int Batas karakter batch ringkasan.
  """
  return int(os.getenv("SUMMARY_BATCH_CONTEXT_CHARS", "30000"))


def get_smtp_config() -> dict:
  """
  * Mengambil konfigurasi SMTP untuk pengiriman OTP.
  *
  * @return dict Konfigurasi SMTP terstruktur.
  """
  return {
    "host": os.getenv("SMTP_HOST", "smtp.gmail.com"),
    "port": int(os.getenv("SMTP_PORT", "587")),
    "user": os.getenv("SMTP_USER", ""),
    "password": os.getenv("SMTP_PASSWORD", ""),
    "sender": os.getenv("SMTP_SENDER", "RAG Study App <ricardoado27@gmail.com>"),
  }

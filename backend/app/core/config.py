import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

if not SECRET_KEY:
    raise ValueError("SECRET_KEY is not configured")

BACKEND_DIR = Path(__file__).resolve().parents[2]

_raw_upload_dir = os.getenv("UPLOAD_DIR", "").strip()
_upload_path = Path(_raw_upload_dir) if _raw_upload_dir else BACKEND_DIR / "uploads"
UPLOAD_DIR = (
    _upload_path.resolve()
    if _upload_path.is_absolute()
    else (BACKEND_DIR / _upload_path).resolve()
)

MAX_UPLOAD_SIZE_BYTES = int(
    os.getenv("MAX_UPLOAD_SIZE_BYTES", str(10 * 1024 * 1024))
)
if MAX_UPLOAD_SIZE_BYTES <= 0:
    raise ValueError("MAX_UPLOAD_SIZE_BYTES must be positive")

MAX_FILES_PER_UPLOAD = int(os.getenv("MAX_FILES_PER_UPLOAD", "10"))
if MAX_FILES_PER_UPLOAD <= 0:
    raise ValueError("MAX_FILES_PER_UPLOAD must be positive")
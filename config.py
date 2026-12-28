"""Application configuration loaded from environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(value: str | None, default: int) -> int:
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _resolve_path(value: str | None, default: Path) -> str:
    if not value:
        return str(default)

    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me")
    DEBUG = _as_bool(os.getenv("FLASK_DEBUG"), default=False)
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = _as_int(os.getenv("PORT"), default=5000)

    DATABASE_PATH = _resolve_path(
        os.getenv("DATABASE_PATH"),
        BASE_DIR / "instance" / "scam_detective.db",
    )

    # Only a small JSON payload is ever needed for analysis or gameplay requests.
    MAX_CONTENT_LENGTH = 64 * 1024

    QWEN_API_KEY = os.getenv("QWEN_API_KEY") or os.getenv("DASHSCOPE_API_KEY", "")
    QWEN_BASE_URL = os.getenv(
        "QWEN_BASE_URL",
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    ).rstrip("/")
    QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-plus")
    AI_REQUEST_TIMEOUT = _as_int(os.getenv("AI_REQUEST_TIMEOUT"), default=30)

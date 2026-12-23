"""TalentAI application configuration."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Base configuration."""

    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    DATABASE_PATH = os.getenv("DATABASE_PATH", str(BASE_DIR / "instance" / "talentai.db"))
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "instance" / "uploads"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))  # 5 MB
    ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}

    # Cookie security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", False)
    PERMANENT_SESSION_LIFETIME = 3600 * 8  # 8 hours

    # CSRF protection (disable only in isolated unit tests when desired)
    CSRF_ENABLED = _env_bool("CSRF_ENABLED", True)

    # Seed default demo accounts on an empty database
    SEED_DEFAULT_USERS = _env_bool("SEED_DEFAULT_USERS", True)
    DEFAULT_ADMIN_EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@talentai.local")
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@12345")
    DEFAULT_USER_EMAIL = os.getenv("DEFAULT_USER_EMAIL", "user@talentai.local")
    DEFAULT_USER_PASSWORD = os.getenv("DEFAULT_USER_PASSWORD", "User@12345")


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", True)
    SEED_DEFAULT_USERS = _env_bool("SEED_DEFAULT_USERS", False)


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    CSRF_ENABLED = False
    SEED_DEFAULT_USERS = False
    SESSION_COOKIE_SECURE = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}

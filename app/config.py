"""
FaceTrack Pro - Configuration
Loads settings from environment variables (.env file).
"""

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# === Project Paths ===
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FACES_DIR = DATA_DIR / "faces"
MODELS_DIR = DATA_DIR / "models"
LOGS_DIR = DATA_DIR / "logs"
FRONTEND_DIR = BASE_DIR / "frontend"

# Values that must never be used outside DEBUG mode
_PLACEHOLDERS = {
    "",
    "change-me",
    "change-me-too",
    "change-this-password",
    "your-jwt-secret-key-change-this",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8-sig",
        case_sensitive=False,
        extra="ignore",
    )

    # === Application ===
    APP_NAME: str = Field(default="FaceTrack Pro")
    APP_VERSION: str = Field(default="0.2.0")
    DEBUG: bool = Field(default=False)
    LOG_LEVEL: str = Field(default="INFO")
    # IANA time zone used for "today" / daily stats and CSV export (data is stored in UTC)
    TIMEZONE: str = Field(default="Asia/Tehran")

    # === Server ===
    HOST: str = Field(default="127.0.0.1")
    PORT: int = Field(default=8000)

    # === Database ===
    DATABASE_URL: str = Field(default="sqlite:///./data/facetrack.db")
    AUTO_CREATE_SCHEMA: bool = Field(default=True)
    REDIS_URL: str = Field(default="")

    # === JWT Auth (admin panel) ===
    # If JWT_SECRET_KEY is not set a random one is generated at start-up
    # (admins must log in again after every restart).
    JWT_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60)
    LOGIN_MAX_ATTEMPTS: int = Field(default=5)
    LOGIN_WINDOW_SECONDS: int = Field(default=300)

    # === Face Recognition ===
    FACE_MODEL: str = Field(default="buffalo_sc")
    FACE_MODEL_ROOT: str = Field(default="")  # empty = insightface default (~/.insightface)
    FACE_SIMILARITY_THRESHOLD: float = Field(default=0.5)
    FACE_DETECTION_SIZE: int = Field(default=640)
    PRELOAD_MODELS: bool = Field(default=True)

    # === Liveness Detection ===
    LIVENESS_ENABLED: bool = Field(default=True)
    LIVENESS_EAR_THRESHOLD: float = Field(default=0.25)
    LIVENESS_TURN_THRESHOLD: float = Field(default=0.15)  # nose offset / face width
    LIVENESS_TEXTURE_MIN: float = Field(default=60.0)  # Laplacian variance on the face crop
    LIVENESS_SESSION_TIMEOUT: float = Field(default=30.0)  # seconds to finish all challenges
    MAX_ATTEMPTS_PER_CONNECTION: int = Field(default=5)
    MAX_FRAME_BYTES: int = Field(default=1_500_000)
    MAX_WEBSOCKET_SESSIONS: int = Field(default=40)

    # === Abuse protection and capacity ===
    ENFORCE_RATE_LIMITS: bool = Field(default=True)
    TRUST_PROXY_HEADERS: bool = Field(default=True)
    REQUIRE_PRIVILEGED_MFA: bool = Field(default=True)
    HTTP_REQUESTS_PER_WINDOW: int = Field(default=300)
    LOGIN_REQUESTS_PER_WINDOW: int = Field(default=20)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60)
    HTTP_MAX_REQUEST_BYTES: int = Field(default=2_000_000)

    # === Database capacity ===
    DB_POOL_SIZE: int = Field(default=20)
    DB_MAX_OVERFLOW: int = Field(default=20)
    DB_POOL_RECYCLE_SECONDS: int = Field(default=1800)
    UVICORN_WORKERS: int = Field(default=2)

    # === Attendance / Enrollment ===
    ATTENDANCE_COOLDOWN_MINUTES: int = Field(default=5)
    ENROLLMENT_TOKEN_TTL_SECONDS: int = Field(default=120)
    AUTO_APPROVE_SIGNUPS: bool = Field(default=False)

    # === Registration photos (shown to admins; delete with the user) ===
    STORE_FACE_PHOTOS: bool = Field(default=True)
    FACE_PHOTO_MAX_SIZE: int = Field(default=480)  # long side in pixels
    PHOTOS_DIR: str = Field(default="")  # empty = data/faces

    # === GPU ===
    USE_GPU: bool = Field(default=True)
    CUDA_VISIBLE_DEVICES: str = Field(default="0")

    # === Admin ===
    ADMIN_EMAIL: str = Field(default="admin@facetrack.local")
    ADMIN_PASSWORD: str = Field(default="")  # used once to bootstrap the first Owner

    # === CORS ===
    ALLOWED_ORIGINS: str = Field(default="http://localhost:8000,http://127.0.0.1:8000")

    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse ALLOWED_ORIGINS into a list."""
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @field_validator("JWT_SECRET_KEY", mode="before")
    @classmethod
    def _random_key_if_blank(cls, value: object) -> object:
        return value

    @model_validator(mode="after")
    def _check_secrets(self) -> "Settings":
        problems = []
        if isinstance(self.JWT_SECRET_KEY, str) and not self.JWT_SECRET_KEY.strip():
            if self.DEBUG:
                self.JWT_SECRET_KEY = secrets.token_urlsafe(48)
            else:
                problems.append("JWT_SECRET_KEY is not set")
        if self.ADMIN_PASSWORD and (
            self.ADMIN_PASSWORD in _PLACEHOLDERS or len(self.ADMIN_PASSWORD) < 12
        ):
            problems.append("ADMIN_PASSWORD is a placeholder or shorter than 12 characters")
        if self.JWT_SECRET_KEY in _PLACEHOLDERS or len(self.JWT_SECRET_KEY) < 32:
            problems.append("JWT_SECRET_KEY is a placeholder or shorter than 32 characters")
        if problems:
            message = "Insecure configuration: " + "; ".join(problems)
            if not self.DEBUG:
                raise ValueError(message + ". Fix your .env (or set DEBUG=True for local dev).")
            logger.warning(message)
        return self


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()

# Ensure directories exist
for _directory in (DATA_DIR, FACES_DIR, MODELS_DIR, LOGS_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

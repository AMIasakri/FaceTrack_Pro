"""
FaceTrack Pro - Configuration
Loads settings from environment variables (.env file)
"""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# === Project Paths ===
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FACES_DIR = DATA_DIR / "faces"
MODELS_DIR = DATA_DIR / "models"
LOGS_DIR = DATA_DIR / "logs"

# Ensure directories exist
for directory in [DATA_DIR, FACES_DIR, MODELS_DIR, LOGS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # === Application ===
    APP_NAME: str = Field(default="FaceTrack Pro")
    APP_VERSION: str = Field(default="0.1.0")
    DEBUG: bool = Field(default=True)
    SECRET_KEY: str = Field(default="change-me-in-production")

    # === Server ===
    HOST: str = Field(default="127.0.0.1")
    PORT: int = Field(default=8000)

    # === Database ===
    DATABASE_URL: str = Field(default="sqlite:///./data/facetrack.db")

    # === JWT Auth ===
    JWT_SECRET_KEY: str = Field(default="change-me-too")
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30)

    # === Face Recognition ===
    FACE_MODEL: str = Field(default="buffalo_sc")
    FACE_SIMILARITY_THRESHOLD: float = Field(default=0.5)
    FACE_DETECTION_SIZE: int = Field(default=640)

    # === Liveness Detection ===
    LIVENESS_ENABLED: bool = Field(default=True)
    LIVENESS_EAR_THRESHOLD: float = Field(default=0.25)
    LIVENESS_BLINK_TIMEOUT: float = Field(default=2.0)

    # === GPU ===
    USE_GPU: bool = Field(default=True)
    CUDA_VISIBLE_DEVICES: str = Field(default="0")

    # === Admin ===
    ADMIN_EMAIL: str = Field(default="admin@facetrack.local")
    ADMIN_PASSWORD: str = Field(default="change-this-password")

    # === CORS ===
    ALLOWED_ORIGINS: str = Field(
        default="http://localhost:3000,http://localhost:8000"
    )

    @property
    def allowed_origins_list(self) -> List[str]:
        """Parse ALLOWED_ORIGINS into a list."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",")]


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
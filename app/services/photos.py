"""
FaceTrack Pro - Registration photos (optional, admin-only).

A reduced JPEG of the verified frame is stored on disk next to the embedding so an admin
can check who registered. Controlled by STORE_FACE_PHOTOS; deleted with the user.
Files are named by numeric user id only and are never served as static files.
"""

import logging
from pathlib import Path

import cv2
import numpy as np

from app.config import FACES_DIR, settings

logger = logging.getLogger(__name__)

JPEG_QUALITY = 85


def photos_dir() -> Path:
    path = Path(settings.PHOTOS_DIR) if settings.PHOTOS_DIR else FACES_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def photo_path(user_id: int) -> Path:
    return photos_dir() / f"{int(user_id)}.jpg"


def encode_photo(frame: np.ndarray) -> bytes | None:
    """Downscale (long side <= FACE_PHOTO_MAX_SIZE) and JPEG-encode a BGR frame."""
    height, width = frame.shape[:2]
    scale = settings.FACE_PHOTO_MAX_SIZE / max(height, width)
    if scale < 1:
        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    return buffer.tobytes() if ok else None


def save_photo(user_id: int, data: bytes) -> None:
    photo_path(user_id).write_bytes(data)


def delete_photo(user_id: int) -> None:
    try:
        photo_path(user_id).unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not delete photo of user %s", user_id)
        raise


def has_photo(user_id: int) -> bool:
    return photo_path(user_id).is_file()

"""
FaceTrack Pro - Liveness WebSocket (used by the signup page).

After the liveness checklist passes, the verified face is stored server-side and the
browser receives a one-time enrollment token (see app.services.enrollment).
"""

import asyncio

import numpy as np
from fastapi import APIRouter, WebSocket

from app.api.ws_session import run_session
from app.config import settings
from app.db.database import SessionLocal
from app.services.enrollment import enrollment_store
from app.services.matching import find_best_match
from app.services.photos import encode_photo

router = APIRouter()


def _issue_token(embedding: np.ndarray, frame: np.ndarray) -> dict:
    with SessionLocal() as db:
        existing, _ = find_best_match(
            db, embedding, settings.FACE_SIMILARITY_THRESHOLD, only_active=False
        )
    if existing is not None:
        return {"status": "already_registered", "message": "This face is already registered."}

    photo = encode_photo(frame) if settings.STORE_FACE_PHOTOS else None
    token = enrollment_store.create(embedding, photo)
    if token is None:
        return {"status": "error", "message": "Server is busy, please try again shortly."}
    return {
        "status": "passed",
        "message": (
            "Profile photo captured. Complete the form to finish."
            if photo is not None
            else "Liveness verified. Complete the form to finish."
        ),
        "token": token,
        "expires_in": settings.ENROLLMENT_TOKEN_TTL_SECONDS,
    }


@router.websocket("/ws/liveness")
async def liveness_websocket(websocket: WebSocket):
    async def on_passed(embedding: np.ndarray, frame: np.ndarray) -> dict:
        return await asyncio.to_thread(_issue_token, embedding, frame)

    await run_session(
        websocket,
        on_passed,
        capture_profile_photo=settings.STORE_FACE_PHOTOS,
    )

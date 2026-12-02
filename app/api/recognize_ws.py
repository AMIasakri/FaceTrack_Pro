"""
FaceTrack Pro - Recognition WebSocket (used by the check-in kiosk page).

Liveness + recognition + attendance recording all happen on the server. The browser only
streams frames and displays the verdict, so attendance can't be forged from the client.

Query parameter: ?check_type=check_in|check_out
"""

import asyncio

import numpy as np
from fastapi import APIRouter, WebSocket

from app.api.ws_session import run_session
from app.config import settings
from app.db.database import SessionLocal
from app.services.attendance import CHECK_TYPES, record_attendance, serialize
from app.services.matching import find_best_match

router = APIRouter()


def _recognize(embedding: np.ndarray, check_type: str) -> dict:
    threshold = settings.FACE_SIMILARITY_THRESHOLD
    with SessionLocal() as db:
        user, similarity = find_best_match(db, embedding, threshold, only_active=True)
        if user is None:
            _, any_similarity = find_best_match(db, embedding, threshold, only_active=False)
            if any_similarity >= threshold:
                return {
                    "status": "pending",
                    "message": "Your account is waiting for administrator approval.",
                    "similarity": round(any_similarity, 4),
                }
            return {
                "status": "retry",
                "message": "Face not recognised. Please try again.",
                "similarity": round(similarity, 4),
            }

        record, created = record_attendance(db, user, similarity, check_type)
        label = check_type.replace("_", " ")
        return {
            "status": "success" if created else "duplicate",
            "message": (
                f"{label.title()} recorded."
                if created
                else f"Already recorded a {label} in the last "
                f"{settings.ATTENDANCE_COOLDOWN_MINUTES} minutes."
            ),
            "similarity": round(similarity, 4),
            "user": {"id": user.id, "name": user.name, "employee_id": user.employee_id},
            "attendance": serialize(record, user),
        }


@router.websocket("/ws/recognize")
async def recognize_websocket(websocket: WebSocket, check_type: str = "check_in"):
    if check_type not in CHECK_TYPES:
        check_type = "check_in"

    async def on_passed(embedding: np.ndarray, _frame: np.ndarray) -> dict:
        return await asyncio.to_thread(_recognize, embedding, check_type)

    await run_session(websocket, on_passed)

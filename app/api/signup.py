"""
FaceTrack Pro - Signup API.

Flow: the browser passes the liveness check over /ws/liveness, receives a one-time token,
and redeems it here together with the profile data. No image is ever uploaded.
New users are *pending* (inactive) until an admin approves them.
"""

import logging
import threading

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api.deps import DbSession
from app.config import settings
from app.models.user import User
from app.schemas import SignupRequest
from app.services.enrollment import enrollment_store
from app.services.matching import find_best_match
from app.services.photos import delete_photo, save_photo

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["signup"])
_signup_lock = threading.Lock()


@router.post("/signup", status_code=201)
def signup(body: SignupRequest, db: DbSession):
    """Register a new user from a verified face (token from /ws/liveness)."""
    pending = enrollment_store.claim(body.token)
    if pending is None:
        raise HTTPException(
            status_code=400, detail="Face verification expired. Please redo the liveness check."
        )

    embedding = pending.embedding
    with _signup_lock:
        existing, _ = find_best_match(
            db, embedding, settings.FACE_SIMILARITY_THRESHOLD, only_active=False
        )
        if existing is not None:
            raise HTTPException(status_code=409, detail="This face is already registered")

        user = User(
            name=body.name,
            email=str(body.email).lower() if body.email else None,
            employee_id=body.employee_id,
            is_active=settings.AUTO_APPROVE_SIGNUPS,
        )
        user.set_embedding(embedding)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            enrollment_store.restore(body.token, pending)
            raise HTTPException(
                status_code=409, detail="E-mail or employee ID is already registered"
            ) from None
        except SQLAlchemyError:
            db.rollback()
            enrollment_store.restore(body.token, pending)
            raise
    db.refresh(user)
    photo = pending.photo if settings.STORE_FACE_PHOTOS else None
    delete_photo(user.id)  # never inherit a stale file from a reused id
    if photo:
        try:
            save_photo(user.id, photo)
        except OSError:
            logger.exception("Could not store registration photo of user %s", user.id)
    logger.info("New signup: id=%s active=%s", user.id, user.is_active)

    return {
        "success": True,
        "status": "active" if user.is_active else "pending",
        "message": (
            "Registration complete."
            if user.is_active
            else "Registration received. An administrator must approve your account."
        ),
        "user": {"id": user.id, "name": user.name},
    }

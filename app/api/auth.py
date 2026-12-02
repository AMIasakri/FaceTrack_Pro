"""
FaceTrack Pro - Admin authentication API.
"""

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import AdminUser
from app.config import settings
from app.core.security import authenticate_admin, create_access_token, login_limiter
from app.schemas import LoginRequest

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, request: Request):
    """Exchange admin credentials for a short-lived Bearer token."""
    client = request.client.host if request.client else "unknown"
    if login_limiter.is_blocked(client):
        raise HTTPException(status_code=429, detail="Too many failed attempts, try again later")

    if not authenticate_admin(body.email, body.password):
        login_limiter.register_failure(client)
        raise HTTPException(status_code=401, detail="Invalid e-mail or password")

    login_limiter.reset(client)
    return {
        "access_token": create_access_token(body.email.strip().lower()),
        "token_type": "bearer",
        "expires_in": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


@router.get("/me")
def me(admin: AdminUser):
    return {"email": admin}

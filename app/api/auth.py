"""
FaceTrack Pro - Admin authentication API.
"""

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession
from app.config import settings
from app.core.request_limits import client_ip
from app.core.security import create_access_token, hash_password, login_limiter, verify_password
from app.core.time_utils import utcnow
from app.core.totp import (
    decrypt_secret,
    encrypt_secret,
    generate_secret,
    provisioning_uri,
    verify_totp,
)
from app.models.admin_account import AdminAccount
from app.schemas import LoginRequest, MfaConfirmRequest, MfaSetupRequest, PasswordChange
from app.services.admin_accounts import add_audit_event

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_DUMMY_PASSWORD_HASH = hash_password("not-a-real-account-password")


def _privileged(account: AdminAccount) -> bool:
    return account.role in {"owner", "hr"}


def _verify_account(db: DbSession, email: str, password: str) -> AdminAccount:
    account = db.scalar(select(AdminAccount).where(AdminAccount.email == email.strip().lower()))
    candidate_hash = account.password_hash if account else _DUMMY_PASSWORD_HASH
    if account is None or not account.is_active or not verify_password(password, candidate_hash):
        raise HTTPException(status_code=401, detail="Invalid e-mail or password")
    return account


@router.post("/login")
def login(body: LoginRequest, request: Request, db: DbSession):
    """Exchange admin credentials for a short-lived Bearer token."""
    client = client_ip(request.scope)
    email = str(body.email).strip().lower()
    if login_limiter.is_blocked(client):
        raise HTTPException(status_code=429, detail="Too many failed attempts, try again later")

    account = db.scalar(select(AdminAccount).where(AdminAccount.email == email))
    candidate_hash = account.password_hash if account else _DUMMY_PASSWORD_HASH
    password_valid = verify_password(body.password, candidate_hash)
    if account is None or not account.is_active or not password_valid:
        login_limiter.register_failure(client)
        raise HTTPException(status_code=401, detail="Invalid e-mail or password")
    if settings.REQUIRE_PRIVILEGED_MFA and _privileged(account) and not account.mfa_enabled:
        raise HTTPException(
            status_code=403,
            detail="MFA_SETUP_REQUIRED",
            headers={"X-FaceTrack-MFA": "setup-required"},
        )
    if settings.REQUIRE_PRIVILEGED_MFA and _privileged(account) and account.mfa_enabled:
        secret = decrypt_secret(account.mfa_secret or "")
        if secret is None or not body.mfa_code or not verify_totp(secret, body.mfa_code):
            login_limiter.register_failure(client)
            raise HTTPException(status_code=401, detail="Invalid MFA code")

    login_limiter.reset(client)
    account.last_login_at = utcnow()
    add_audit_event(db, account, "admin.login", "admin_account", account.id)
    db.commit()
    return {
        "access_token": create_access_token(
            account.id, account.email, account.role, account.token_version
        ),
        "token_type": "bearer",
        "expires_in": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "admin": {
            "id": account.id,
            "email": account.email,
            "display_name": account.display_name,
            "role": account.role,
            "must_change_password": account.must_change_password,
        },
    }


@router.post("/mfa/setup")
def mfa_setup(body: MfaSetupRequest, db: DbSession):
    account = _verify_account(db, body.email, body.password)
    if not _privileged(account):
        raise HTTPException(status_code=403, detail="MFA is required only for privileged accounts")
    secret = generate_secret()
    account.mfa_secret = encrypt_secret(secret)
    account.mfa_enabled = False
    db.commit()
    return {
        "secret": secret,
        "provisioning_uri": provisioning_uri(secret, account.email),
    }


@router.post("/mfa/confirm")
def mfa_confirm(body: MfaConfirmRequest, db: DbSession):
    account = _verify_account(db, body.email, body.password)
    if not _privileged(account):
        raise HTTPException(status_code=403, detail="MFA is required only for privileged accounts")
    secret = decrypt_secret(account.mfa_secret or "")
    if secret is None or not verify_totp(secret, body.code):
        raise HTTPException(status_code=401, detail="Invalid MFA code")
    account.mfa_enabled = True
    account.token_version += 1
    db.commit()
    add_audit_event(db, account, "admin.mfa_enabled", "admin_account", account.id)
    db.commit()
    return {"success": True}


@router.get("/me")
def me(admin: AdminUser):
    return {
        "id": admin.id,
        "email": admin.email,
        "display_name": admin.display_name,
        "role": admin.role,
        "must_change_password": admin.must_change_password,
    }


@router.post("/password")
def change_password(body: PasswordChange, admin: AdminUser, db: DbSession):
    account = db.get(AdminAccount, admin.id)
    if account is None or not verify_password(body.current_password, account.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=422, detail="New password must be different from the current password"
        )
    account.password_hash = hash_password(body.new_password)
    account.token_version += 1
    account.must_change_password = False
    add_audit_event(db, account, "admin.password_changed", "admin_account", account.id)
    db.commit()
    return {"success": True}

"""Shared authentication and authorization dependencies."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.admin_account import AdminAccount

DbSession = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AdminIdentity:
    id: int
    email: str
    display_name: str
    role: str
    must_change_password: bool


def require_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: DbSession,
    request: Request,
) -> AdminIdentity:
    """Require a valid, active administrator account."""
    claims = decode_access_token(credentials.credentials) if credentials else None
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    account = db.get(AdminAccount, claims["admin_id"])
    if (
        account is None
        or not account.is_active
        or account.email != claims["sub"]
        or account.role != claims["role"]
        or account.token_version != claims["token_version"]
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if account.must_change_password and request.url.path != "/api/v1/auth/password":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Change your temporary password before continuing",
        )
    return AdminIdentity(
        id=account.id,
        email=account.email,
        display_name=account.display_name,
        role=account.role,
        must_change_password=account.must_change_password,
    )


def _require_roles(*roles: str):
    def dependency(
        admin: Annotated[AdminIdentity, Depends(require_admin)],
    ) -> AdminIdentity:
        if admin.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return admin

    return dependency


require_owner = _require_roles("owner")
require_hr = _require_roles("owner", "hr")
require_staff = _require_roles("owner", "hr", "auditor")

AdminUser = Annotated[AdminIdentity, Depends(require_admin)]
OwnerUser = Annotated[AdminIdentity, Depends(require_owner)]
HrUser = Annotated[AdminIdentity, Depends(require_hr)]
StaffUser = Annotated[AdminIdentity, Depends(require_staff)]

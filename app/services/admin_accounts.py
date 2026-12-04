"""Administrator account provisioning and audit-log helpers."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import hash_password
from app.models.admin_account import AdminAccount, AuditLog

logger = logging.getLogger(__name__)


def ensure_bootstrap_owner(db: Session) -> None:
    """Create the initial owner once, from environment configuration."""
    existing = db.scalar(select(AdminAccount.id).limit(1))
    if existing is not None:
        return
    if not settings.ADMIN_PASSWORD:
        if settings.DEBUG:
            return
        raise RuntimeError("Set ADMIN_EMAIL and ADMIN_PASSWORD to bootstrap the first Owner")
    email = settings.ADMIN_EMAIL.strip().lower()
    owner = AdminAccount(
        email=email,
        display_name=email.split("@", 1)[0],
        password_hash=hash_password(settings.ADMIN_PASSWORD),
        role="owner",
        is_active=True,
        must_change_password=False,
    )
    db.add(owner)
    db.commit()
    logger.info("Bootstrapped initial owner account: %s", email)


def add_audit_event(
    db: Session,
    actor: AdminAccount,
    action: str,
    target_type: str,
    target_id: int | str | None = None,
    details: dict | None = None,
) -> None:
    """Add an audit event to the caller's transaction without sensitive values."""
    db.add(
        AuditLog(
            actor_admin_id=actor.id,
            actor_email=actor.email,
            action=action,
            target_type=target_type,
            target_id=None if target_id is None else str(target_id),
            details=details or {},
        )
    )

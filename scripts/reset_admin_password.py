"""Reset an administrator password from a trusted local shell."""

import getpass
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.core.time_utils import utcnow
from app.db.database import SessionLocal
from app.models.admin_account import AdminAccount, AuditLog


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/reset_admin_password.py ADMIN_EMAIL")
        return 2

    email = sys.argv[1].strip().lower()
    password = getpass.getpass("New password (at least 12 characters): ")
    confirmation = getpass.getpass("Confirm new password: ")
    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return 2
    if password != confirmation:
        print("Passwords do not match.")
        return 2

    with SessionLocal() as db:
        account = db.scalar(select(AdminAccount).where(AdminAccount.email == email))
        if account is None or account.role != "owner":
            print("No Owner account exists for that e-mail.")
            return 1
        account.password_hash = hash_password(password)
        account.is_active = True
        account.must_change_password = False
        account.token_version += 1
        db.add(
            AuditLog(
                actor_email="local-cli",
                action="admin_account.password_reset",
                target_type="admin_account",
                target_id=str(account.id),
                details={"method": "trusted_local_cli"},
                created_at=utcnow(),
            )
        )
        db.commit()
    print("Owner password reset. Existing sessions have been revoked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Add encrypted TOTP MFA settings to administrator accounts.

Revision ID: c7d1e4a5b6f8
Revises: 2f3c9b8a1d74
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d1e4a5b6f8"
down_revision: str | None = "2f3c9b8a1d74"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("admin_accounts", sa.Column("mfa_secret", sa.Text(), nullable=True))
    op.add_column(
        "admin_accounts",
        sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("admin_accounts", "mfa_enabled")
    op.drop_column("admin_accounts", "mfa_secret")

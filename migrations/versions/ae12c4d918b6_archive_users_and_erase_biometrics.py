"""Allow archiving users without losing attendance history.

Revision ID: ae12c4d918b6
Revises: 64ec2f12cb82
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ae12c4d918b6"
down_revision: str | None = "64ec2f12cb82"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("archived_at", sa.DateTime(), nullable=True))
        batch_op.alter_column("embedding", existing_type=sa.LargeBinary(), nullable=True)


def downgrade() -> None:
    raise NotImplementedError("Archived-user data cannot be restored by a schema downgrade.")

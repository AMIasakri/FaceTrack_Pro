"""Add company work schedule, leave, and holiday calendar.

Revision ID: 2f3c9b8a1d74
Revises: ae12c4d918b6
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2f3c9b8a1d74"
down_revision: str | None = "ae12c4d918b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "calendar_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("work_days", sa.JSON(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_admin_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["updated_by_admin_id"], ["admin_accounts.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "employee_leaves",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by_admin_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["created_by_admin_id"], ["admin_accounts.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_employee_leaves_user_id", "employee_leaves", ["user_id"])
    op.create_index("ix_employee_leaves_start_date", "employee_leaves", ["start_date"])
    op.create_index("ix_employee_leaves_end_date", "employee_leaves", ["end_date"])
    op.create_table(
        "company_holidays",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by_admin_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["created_by_admin_id"], ["admin_accounts.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_company_holidays_holiday_date", "company_holidays", ["holiday_date"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_company_holidays_holiday_date", table_name="company_holidays")
    op.drop_table("company_holidays")
    op.drop_index("ix_employee_leaves_end_date", table_name="employee_leaves")
    op.drop_index("ix_employee_leaves_start_date", table_name="employee_leaves")
    op.drop_index("ix_employee_leaves_user_id", table_name="employee_leaves")
    op.drop_table("employee_leaves")
    op.drop_table("calendar_settings")

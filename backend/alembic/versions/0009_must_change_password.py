"""require temporary admin passwords to be changed

Revision ID: d8f3a2b9c4e1
Revises: c7d9e1f4a8b2
Create Date: 2026-11-30 10:00:00.000000
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "d8f3a2b9c4e1"
down_revision = "c7d9e1f4a8b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")

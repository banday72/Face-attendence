"""store session start geofence

Revision ID: e4b7c8d9f101
Revises: d8a3f6c1e2b4
Create Date: 2026-12-02 15:30:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e4b7c8d9f101"
down_revision: str | Sequence[str] | None = "d8a3f6c1e2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns() -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {column["name"] for column in inspector.get_columns("attendance_sessions")}


def upgrade() -> None:
    columns = _columns()
    if "location_radius_meters" not in columns:
        op.add_column(
            "attendance_sessions",
            sa.Column("location_radius_meters", sa.Float(), nullable=True),
        )
    if "start_latitude" not in columns:
        op.add_column("attendance_sessions", sa.Column("start_latitude", sa.Float(), nullable=True))
    if "start_longitude" not in columns:
        op.add_column("attendance_sessions", sa.Column("start_longitude", sa.Float(), nullable=True))


def downgrade() -> None:
    columns = _columns()
    for column in ("start_longitude", "start_latitude", "location_radius_meters"):
        if column in columns:
            op.drop_column("attendance_sessions", column)

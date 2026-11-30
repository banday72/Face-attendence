"""add admin portal indexes

Revision ID: a4c7e9d1b6f2
Revises: d8f3a2b9c4e1
Create Date: 2026-11-30 11:05:00.000000

"""
from __future__ import annotations

from alembic import op

revision = "a4c7e9d1b6f2"
down_revision = "d8f3a2b9c4e1"
branch_labels = None
depends_on = None


INDEXES = (
    ("ix_users_role_is_active_created_at", "users", ["role", "is_active", "created_at"]),
    ("ix_enrollments_class_id_status", "enrollments", ["class_id", "status"]),
    ("ix_schedules_day_of_week_start_time", "schedules", ["day_of_week", "start_time"]),
    ("ix_attendance_sessions_class_status_starts_at", "attendance_sessions", ["class_id", "status", "starts_at"]),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    for name, _table, _columns in reversed(INDEXES):
        op.drop_index(name)

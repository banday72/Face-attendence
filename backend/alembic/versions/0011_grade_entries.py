"""grade_entries

Revision ID: b5f8d2c3a1e4
Revises: a4c7e9d1b6f2
Create Date: 2026-11-30 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5f8d2c3a1e4"
down_revision: Union[str, Sequence[str], None] = "a4c7e9d1b6f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "grade_entries" not in inspector.get_table_names():
        op.create_table(
            "grade_entries",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("class_id", sa.String(length=36), nullable=False),
            sa.Column("student_id", sa.String(length=36), nullable=False),
            sa.Column("quiz_1", sa.Numeric(5, 2), nullable=True),
            sa.Column("quiz_2", sa.Numeric(5, 2), nullable=True),
            sa.Column("quiz_3", sa.Numeric(5, 2), nullable=True),
            sa.Column("quiz_4", sa.Numeric(5, 2), nullable=True),
            sa.Column("quiz_5", sa.Numeric(5, 2), nullable=True),
            sa.Column("quiz_6", sa.Numeric(5, 2), nullable=True),
            sa.Column("assignment_1", sa.Numeric(5, 2), nullable=True),
            sa.Column("assignment_2", sa.Numeric(5, 2), nullable=True),
            sa.Column("assignment_3", sa.Numeric(5, 2), nullable=True),
            sa.Column("assignment_4", sa.Numeric(5, 2), nullable=True),
            sa.Column("lab_report_1", sa.Numeric(5, 2), nullable=True),
            sa.Column("lab_report_2", sa.Numeric(5, 2), nullable=True),
            sa.Column("lab_report_3", sa.Numeric(5, 2), nullable=True),
            sa.Column("lab_report_4", sa.Numeric(5, 2), nullable=True),
            sa.Column("lab_report_5", sa.Numeric(5, 2), nullable=True),
            sa.Column("lab_report_6", sa.Numeric(5, 2), nullable=True),
            sa.Column("project_proposal", sa.Numeric(5, 2), nullable=True),
            sa.Column("project_presentation", sa.Numeric(5, 2), nullable=True),
            sa.Column("midterm", sa.Numeric(5, 2), nullable=True),
            sa.Column("final_term", sa.Numeric(5, 2), nullable=True),
            sa.Column("entered_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("updated_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("notes", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["class_id"], ["classes.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["entered_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("class_id", "student_id", name="uq_grade_entries_class_student"),
        )

    existing_indexes = {index["name"] for index in inspector.get_indexes("grade_entries")} if "grade_entries" in inspector.get_table_names() else set()
    for name, columns in (
        ("ix_grade_entries_class_id", ["class_id"]),
        ("ix_grade_entries_student_id", ["student_id"]),
        ("ix_grade_entries_entered_by_user_id", ["entered_by_user_id"]),
        ("ix_grade_entries_updated_by_user_id", ["updated_by_user_id"]),
    ):
        if name not in existing_indexes:
            op.create_index(name, "grade_entries", columns, unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "grade_entries" not in inspector.get_table_names():
        return
    existing_indexes = {index["name"] for index in inspector.get_indexes("grade_entries")}
    for name in (
        "ix_grade_entries_updated_by_user_id",
        "ix_grade_entries_entered_by_user_id",
        "ix_grade_entries_student_id",
        "ix_grade_entries_class_id",
    ):
        if name in existing_indexes:
            op.drop_index(name, table_name="grade_entries")
    op.drop_table("grade_entries")

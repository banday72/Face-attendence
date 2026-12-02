"""department programs

Revision ID: c7e4a1b9d2f0
Revises: b5f8d2c3a1e4
Create Date: 2026-12-01 12:00:00.000000

"""

from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

import sqlalchemy as sa
from alembic import op

revision: str = "c7e4a1b9d2f0"
down_revision: Union[str, Sequence[str], None] = "b5f8d2c3a1e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "syllabus" not in {column["name"] for column in inspector.get_columns("courses")}:
        op.add_column("courses", sa.Column("syllabus", sa.Text(), nullable=True))

    if "subject_assignments" not in tables:
        op.create_table(
            "subject_assignments",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("department_id", sa.String(length=36), nullable=False),
            sa.Column("course_id", sa.String(length=36), nullable=False),
            sa.Column("semester_id", sa.String(length=36), nullable=False),
            sa.Column("professor_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["professor_id"], ["professors.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["semester_id"], ["semesters.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "course_id",
                "semester_id",
                "professor_id",
                name="uq_subject_assignments_course_semester_professor",
            ),
        )
        op.create_index("ix_subject_assignments_department_id", "subject_assignments", ["department_id"])
        op.create_index("ix_subject_assignments_course_id", "subject_assignments", ["course_id"])
        op.create_index("ix_subject_assignments_semester_id", "subject_assignments", ["semester_id"])
        op.create_index("ix_subject_assignments_professor_id", "subject_assignments", ["professor_id"])

    existing_names = {
        row[0] for row in bind.execute(sa.text("select name from semesters")).fetchall()
    }
    existing_codes = {
        row[0] for row in bind.execute(sa.text("select code from semesters")).fetchall()
    }
    departments = bind.execute(
        sa.text("select id, name, code from departments order by created_at, name")
    ).fetchall()
    now = datetime.now(timezone.utc)
    academic_year = str(now.year)

    for department in departments:
        department_id, department_name, department_code = department
        for number in range(1, 9):
            exists = bind.execute(
                sa.text(
                    "select 1 from semesters where department_id = :department_id and number = :number limit 1"
                ),
                {"department_id": department_id, "number": number},
            ).first()
            if exists:
                continue
            base_code = f"{department_code or 'DEP'}-S{number}"[:20]
            code = base_code
            suffix = 1
            while code in existing_codes:
                code = f"{base_code[:17]}-{suffix}"[:20]
                suffix += 1
            base_name = f"{department_name} Semester {number}"[:150]
            name = base_name
            suffix = 1
            while name in existing_names:
                name = f"{base_name[:145]} ({suffix})"[:150]
                suffix += 1
            bind.execute(
                sa.text(
                    """
                    insert into semesters
                        (id, name, code, number, academic_year, department_id, is_active, created_at, updated_at)
                    values
                        (:id, :name, :code, :number, :academic_year, :department_id, false, :now, :now)
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "name": name,
                    "code": code,
                    "number": number,
                    "academic_year": academic_year,
                    "department_id": department_id,
                    "now": now,
                },
            )
            existing_names.add(name)
            existing_codes.add(code)

    constraint_names = {
        constraint["name"] for constraint in inspector.get_unique_constraints("semesters")
    }
    if "uq_semesters_department_number" not in constraint_names:
        op.create_unique_constraint(
            "uq_semesters_department_number", "semesters", ["department_id", "number"]
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    constraint_names = {
        constraint["name"] for constraint in inspector.get_unique_constraints("semesters")
    }
    if "uq_semesters_department_number" in constraint_names:
        op.drop_constraint("uq_semesters_department_number", "semesters", type_="unique")

    if "subject_assignments" in tables:
        op.drop_table("subject_assignments")

    if "syllabus" in {column["name"] for column in inspector.get_columns("courses")}:
        op.drop_column("courses", "syllabus")

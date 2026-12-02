"""department-scoped admins and student sections

Revision ID: d8a3f6c1e2b4
Revises: c7e4a1b9d2f0
Create Date: 2026-12-02 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d8a3f6c1e2b4"
down_revision: Union[str, Sequence[str], None] = "c7e4a1b9d2f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {column["name"] for column in inspector.get_columns(table)}


def _indexes(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {index["name"] for index in inspector.get_indexes(table)}


def upgrade() -> None:
    if "department_id" not in _columns("users"):
        with op.batch_alter_table("users") as batch_op:
            batch_op.add_column(sa.Column("department_id", sa.String(length=36), nullable=True))
            batch_op.create_foreign_key(
                "fk_users_department_id_departments",
                "departments",
                ["department_id"],
                ["id"],
                ondelete="SET NULL",
            )
    if "ix_users_department_id" not in _indexes("users"):
        op.create_index("ix_users_department_id", "users", ["department_id"])

    if "section" not in _columns("students"):
        op.add_column("students", sa.Column("section", sa.String(length=30), nullable=True))

    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            update users
            set department_id = (
                select students.department_id
                from students
                where students.user_id = users.id
                limit 1
            )
            where department_id is null
              and exists (
                select 1 from students
                where students.user_id = users.id
                  and students.department_id is not null
              )
            """
        )
    )
    bind.execute(
        sa.text(
            """
            update users
            set department_id = (
                select professors.department_id
                from professors
                where professors.user_id = users.id
                limit 1
            )
            where department_id is null
              and exists (
                select 1 from professors
                where professors.user_id = users.id
                  and professors.department_id is not null
              )
            """
        )
    )


def downgrade() -> None:
    if "ix_users_department_id" in _indexes("users"):
        op.drop_index("ix_users_department_id", table_name="users")
    if "department_id" in _columns("users"):
        with op.batch_alter_table("users") as batch_op:
            batch_op.drop_constraint("fk_users_department_id_departments", type_="foreignkey")
            batch_op.drop_column("department_id")
    if "section" in _columns("students"):
        op.drop_column("students", "section")

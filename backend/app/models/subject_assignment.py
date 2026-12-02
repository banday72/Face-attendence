from __future__ import annotations

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SubjectAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subject_assignments"
    __table_args__ = (
        UniqueConstraint(
            "course_id",
            "semester_id",
            "professor_id",
            name="uq_subject_assignments_course_semester_professor",
        ),
    )

    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"), index=True, nullable=False
    )
    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    semester_id: Mapped[str] = mapped_column(
        ForeignKey("semesters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    professor_id: Mapped[str] = mapped_column(
        ForeignKey("professors.id", ondelete="CASCADE"), index=True, nullable=False
    )

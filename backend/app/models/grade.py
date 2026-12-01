from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.class_ import Class_
    from app.models.student import Student
    from app.models.user import User


class GradeEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "grade_entries"
    __table_args__ = (
        UniqueConstraint("class_id", "student_id", name="uq_grade_entries_class_student"),
    )

    class_id: Mapped[str] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True, nullable=False)

    quiz_1: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quiz_2: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quiz_3: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quiz_4: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quiz_5: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quiz_6: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    assignment_1: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    assignment_2: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    assignment_3: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    assignment_4: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    lab_report_1: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    lab_report_2: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    lab_report_3: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    lab_report_4: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    lab_report_5: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    lab_report_6: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    project_proposal: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    project_presentation: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    midterm: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    final_term: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    entered_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    updated_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    notes: Mapped[str | None] = mapped_column(String(500))

    class_: Mapped[Class_] = relationship(back_populates="grade_entries")
    student: Mapped[Student] = relationship(back_populates="grade_entries")
    entered_by: Mapped[User | None] = relationship(foreign_keys=[entered_by_user_id])
    updated_by: Mapped[User | None] = relationship(foreign_keys=[updated_by_user_id])

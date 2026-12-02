from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Course, Department, Professor, Semester, SubjectAssignment, User


def _unique_semester_name(db: Session, department: Department, number: int) -> str:
    base = f"{department.name} Semester {number}"[:150]
    existing = set(db.scalars(select(Semester.name)).all())
    if base not in existing:
        return base
    for index in range(1, 1000):
        candidate = f"{base[:145]} ({index})"[:150]
        if candidate not in existing:
            return candidate
    raise AppError(409, "conflict", "Unable to generate unique semester name")


def _unique_semester_code(db: Session, department: Department, number: int) -> str:
    base = f"{department.code or 'DEP'}-S{number}"[:20]
    existing = set(db.scalars(select(Semester.code)).all())
    if base not in existing:
        return base
    for index in range(1, 1000):
        candidate = f"{base[:17]}-{index}"[:20]
        if candidate not in existing:
            return candidate
    raise AppError(409, "conflict", "Unable to generate unique semester code")


def ensure_department_semesters(db: Session, department: Department) -> None:
    existing_numbers = set(
        db.scalars(
            select(Semester.number).where(
                Semester.department_id == department.id, Semester.number.is_not(None)
            )
        ).all()
    )
    year = str(datetime.now(UTC).year)
    now = datetime.now(UTC)
    for number in range(1, 9):
        if number in existing_numbers:
            continue
        db.add(
            Semester(
                id=str(uuid.uuid4()),
                name=_unique_semester_name(db, department, number),
                code=_unique_semester_code(db, department, number),
                number=number,
                academic_year=year,
                department_id=department.id,
                program=department.name,
                is_active=number == 1,
                created_at=now,
                updated_at=now,
            )
        )
        db.flush()


def delete_department_semesters(db: Session, department_id: str) -> None:
    db.execute(delete(SubjectAssignment).where(SubjectAssignment.department_id == department_id))
    db.execute(delete(Semester).where(Semester.department_id == department_id))


def semester_slot_exists(db: Session, department_id: str, number: int, exclude_id: str | None = None) -> bool:
    query = select(Semester.id).where(
        Semester.department_id == department_id, Semester.number == number
    )
    if exclude_id:
        query = query.where(Semester.id != exclude_id)
    return db.scalar(query.limit(1)) is not None


def validate_assignment_scope(
    db: Session, course: Course, semester_id: str, professor_ids: list[str]
) -> tuple[Semester, list[Professor]]:
    semester = db.get(Semester, semester_id)
    if semester is None or semester.department_id != course.department_id:
        raise AppError(400, "bad_request", "Semester must belong to the subject department")
    if semester.number is None or not 1 <= semester.number <= 8:
        raise AppError(400, "bad_request", "Semester number must be between 1 and 8")
    professors: list[Professor] = []
    for professor_id in set(professor_ids):
        professor = db.get(Professor, professor_id)
        if professor is None or professor.department_id != course.department_id:
            raise AppError(400, "bad_request", "Teacher must belong to the subject department")
        user = db.get(User, professor.user_id)
        if user is None or not user.is_active:
            raise AppError(400, "bad_request", "Teacher must be active")
        professors.append(professor)
    return semester, professors

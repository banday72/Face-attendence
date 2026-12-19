from __future__ import annotations

from decimal import Decimal
from typing import cast

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.deps import assert_professor_owns_class, professor_profile
from app.core.errors import AppError
from app.models import Class_, Course, Enrollment, GradeEntry, Student, User
from app.schemas.common import Page, PaginationParams, paginate
from app.schemas.grades import (
    GradebookOut,
    GradeComponentOut,
    GradeRowIn,
    GradeRowOut,
    StudentGradeClassOut,
)
from app.services.class_service import professor_class_filter
from app.utils.uuid import new_uuid, utcnow


def components_for_credits(credits: int) -> list[GradeComponentOut]:
    if credits == 3:
        defs = [
            ("quiz_1", "Quiz 1", 4.5),
            ("quiz_2", "Quiz 2", 4.5),
            ("quiz_3", "Quiz 3", 4.5),
            ("quiz_4", "Quiz 4", 4.5),
            ("assignment_1", "Assignment 1", 3),
            ("assignment_2", "Assignment 2", 3),
            ("assignment_3", "Assignment 3", 3),
            ("assignment_4", "Assignment 4", 3),
            ("midterm", "Midterm", 30),
            ("final_term", "Final Term", 40),
        ]
    elif credits == 2:
        defs = [
            ("quiz_1", "Quiz 1", 6),
            ("quiz_2", "Quiz 2", 6),
            ("quiz_3", "Quiz 3", 6),
            ("assignment_1", "Assignment 1", 4),
            ("assignment_2", "Assignment 2", 4),
            ("assignment_3", "Assignment 3", 4),
            ("midterm", "Midterm", 30),
            ("final_term", "Final Term", 40),
        ]
    elif credits == 1:
        defs = [
            ("lab_report_1", "Lab Report 1", 2.5),
            ("lab_report_2", "Lab Report 2", 2.5),
            ("lab_report_3", "Lab Report 3", 2.5),
            ("lab_report_4", "Lab Report 4", 2.5),
            ("lab_report_5", "Lab Report 5", 2.5),
            ("lab_report_6", "Lab Report 6", 2.5),
            ("project_proposal", "Project Proposal", 7.5),
            ("project_presentation", "Project Presentation", 7.5),
            ("midterm", "Midterm", 30),
            ("final_term", "Final Term", 40),
        ]
    else:
        defs = [
            ("midterm", "Midterm", 30),
            ("final_term", "Final Term", 40),
        ]
    return [GradeComponentOut(key=k, label=label, max_marks=float(m)) for k, label, m in defs]


COMPONENT_KEYS = {
    "quiz_1",
    "quiz_2",
    "quiz_3",
    "quiz_4",
    "quiz_5",
    "quiz_6",
    "assignment_1",
    "assignment_2",
    "assignment_3",
    "assignment_4",
    "lab_report_1",
    "lab_report_2",
    "lab_report_3",
    "lab_report_4",
    "lab_report_5",
    "lab_report_6",
    "project_proposal",
    "project_presentation",
    "midterm",
    "final_term",
}


def _to_float(value: Decimal | float | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _component_map(credits: int) -> dict[str, float]:
    return {component.key: float(component.max_marks) for component in components_for_credits(credits)}


def _grade_value(entry: GradeEntry | None, key: str) -> float | None:
    if entry is None:
        return None
    return _to_float(cast(Decimal | None, getattr(entry, key)))


def _row_totals(credits: int, entry: GradeEntry | None) -> tuple[float, float, float]:
    components = _component_map(credits)
    obtained = 0.0
    max_total = sum(components.values())
    for key in components:
        value = _grade_value(entry, key)
        if value is not None:
            obtained += value
    percentage = round((obtained / max_total) * 100, 2) if max_total else 0.0
    return round(obtained, 2), round(max_total, 2), percentage


def _entry_snapshot(entry: GradeEntry | None, keys: list[str]) -> dict[str, float | None | str]:
    if entry is None:
        return {key: None for key in keys}
    snap: dict[str, float | None | str] = {}
    for key in keys:
        value = getattr(entry, key)
        snap[key] = _to_float(value) if isinstance(value, Decimal) else cast(float | str | None, value)
    return snap


def _load_class(db: Session, class_id: str) -> tuple[Class_, Course]:
    row = db.execute(
        select(Class_, Course).join(Course, Course.id == Class_.course_id).where(Class_.id == class_id)
    ).first()
    if row is None:
        raise AppError(404, "not_found", "Class not found")
    return cast(tuple[Class_, Course], tuple(row))


def _class_gradebook_rows(db: Session, class_: Class_) -> list[tuple[Student, User, Enrollment, GradeEntry | None]]:
    rows = db.execute(
        select(Student, User, Enrollment, GradeEntry)
        .join(User, User.id == Student.user_id)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(
            GradeEntry,
            (GradeEntry.class_id == class_.id) & (GradeEntry.student_id == Student.id),
        )
        .where(Enrollment.class_id == class_.id, Enrollment.status == "enrolled")
        .order_by(Student.university_id.asc())
    ).all()
    return cast(list[tuple[Student, User, Enrollment, GradeEntry | None]], [tuple(row) for row in rows])


def serialize_row(
    student: Student,
    user: User,
    enrollment: Enrollment,
    entry: GradeEntry | None,
    credits: int,
) -> GradeRowOut:
    total_obtained, total_max, percentage = _row_totals(credits, entry)
    data: dict[str, object] = {
        "student_id": student.id,
        "university_id": student.university_id,
        "student_name": user.full_name,
        "enrollment_status": enrollment.status,
        "total_obtained": total_obtained,
        "total_max": total_max,
        "percentage": percentage,
    }
    for key in COMPONENT_KEYS:
        data[key] = _grade_value(entry, key)
    return GradeRowOut.model_validate(data)


def get_class_gradebook(db: Session, *, actor: User, class_id: str) -> GradebookOut:
    class_, course = _load_class(db, class_id)
    assert_professor_owns_class(db, actor, class_.id)
    rows = _class_gradebook_rows(db, class_)
    components = components_for_credits(course.credits)
    return GradebookOut(
        class_id=class_.id,
        course_code=course.code,
        course_name=course.name,
        course_credits=course.credits,
        section=class_.section,
        components=components,
        rows=[
            serialize_row(student, user, enrollment, entry, course.credits)
            for student, user, enrollment, entry in rows
        ],
    )


def upsert_class_grades(
    db: Session,
    *,
    actor: User,
    class_id: str,
    rows: list[GradeRowIn],
    request: Request | None = None,
) -> GradebookOut:
    class_, course = _load_class(db, class_id)
    assert_professor_owns_class(db, actor, class_.id)
    allowed = _component_map(course.credits)
    enrolled_rows = _class_gradebook_rows(db, class_)
    enrolled = {student.id: (student, user, enrollment, entry) for student, user, enrollment, entry in enrolled_rows}
    now = utcnow()

    for row in rows:
        if row.student_id not in enrolled:
            raise AppError(404, "not_found", f"Enrolled student not found in this class: {row.student_id}")
        _student, _user, _enrollment, entry = enrolled[row.student_id]
        changes: dict[str, dict[str, float | str | None]] = {}
        snapshot_keys = list(allowed.keys()) + ["notes"]
        before = _entry_snapshot(entry, snapshot_keys)

        if entry is None:
            entry = GradeEntry(
                id=new_uuid(),
                class_id=class_.id,
                student_id=row.student_id,
                entered_by_user_id=actor.id,
                updated_by_user_id=actor.id,
                created_at=now,
                updated_at=now,
            )
            db.add(entry)
            enrolled[row.student_id] = (_student, _user, _enrollment, entry)

        for key, max_marks in allowed.items():
            value = getattr(row, key)
            old = _to_float(cast(Decimal | None, getattr(entry, key)))
            new = _to_float(value)
            if new is not None and new > max_marks:
                raise AppError(
                    422,
                    "validation_error",
                    f"{key} exceeds max {max_marks} for {course.credits}-credit course",
                )
            if old != new:
                setattr(entry, key, value)
                changes[key] = {"from": old, "to": new}

        old_notes = entry.notes
        if old_notes != row.notes:
            entry.notes = row.notes
            changes["notes"] = {"from": old_notes, "to": row.notes}

        if changes:
            entry.updated_by_user_id = actor.id
            entry.updated_at = utcnow()
            if entry.entered_by_user_id is None:
                entry.entered_by_user_id = actor.id
            write_audit_log(
                db,
                action="grade.upsert",
                entity_type="grade_entry",
                entity_id=entry.id,
                actor=actor,
                before=before,
                after=_entry_snapshot(entry, snapshot_keys),
                reason="Professor/admin updated class grades",
                request=request,
            )

    db.flush()
    return get_class_gradebook(db, actor=actor, class_id=class_id)


def list_student_grades(
    db: Session,
    *,
    student: Student,
    params: PaginationParams,
) -> Page[StudentGradeClassOut]:
    query = (
        select(Class_)
        .join(Enrollment, Enrollment.class_id == Class_.id)
        .join(Course, Course.id == Class_.course_id)
        .where(Enrollment.student_id == student.id, Enrollment.status == "enrolled")
        .order_by(Course.code.asc(), Class_.section.asc())
    )
    result = paginate(db, query, params)
    classes = [cast(Class_, item) for item in result.items]
    class_ids = [class_.id for class_ in classes]
    entries = {
        entry.class_id: entry
        for entry in db.scalars(
            select(GradeEntry).where(GradeEntry.student_id == student.id, GradeEntry.class_id.in_(class_ids))
        ).all()
    } if class_ids else {}
    items: list[StudentGradeClassOut] = []
    for class_ in classes:
        course = class_.course
        entry = entries.get(class_.id)
        row = None
        if entry is not None:
            row = serialize_row(
                student,
                student.user,
                Enrollment(class_id=class_.id, student_id=student.id, status="enrolled"),
                entry,
                course.credits,
            )
        items.append(
            StudentGradeClassOut(
                class_id=class_.id,
                course_code=course.code,
                course_name=course.name,
                course_credits=course.credits,
                section=class_.section,
                term=class_.term,
                components=components_for_credits(course.credits),
                row=row,
            )
        )
    return Page[StudentGradeClassOut](
        items=items,
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


def list_professor_grade_classes(db: Session, actor: User) -> list[Class_]:
    query = select(Class_).join(Course, Course.id == Class_.course_id)
    if actor.role == "professor":
        query = query.where(professor_class_filter(professor_profile(db, actor).id))
    return list(db.scalars(query.order_by(Course.code.asc(), Class_.section.asc())).all())

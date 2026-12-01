from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.v1.endpoints._helpers import pagination
from app.core.deps import (
    DB_Dependency,
    require_professor_or_admin,
    require_student,
    student_profile,
)
from app.models import User
from app.schemas.common import Page
from app.schemas.grades import GradebookOut, GradebookUpsertIn, StudentGradeClassOut
from app.services import grade_service

router = APIRouter(tags=["grades"])


@router.get("/professor/classes/{class_id}/grades", response_model=GradebookOut)
def get_class_gradebook(
    class_id: str,
    db: DB_Dependency,
    user: User = Depends(require_professor_or_admin),
) -> GradebookOut:
    return grade_service.get_class_gradebook(db, actor=user, class_id=class_id)


@router.put("/professor/classes/{class_id}/grades", response_model=GradebookOut)
def upsert_class_grades(
    class_id: str,
    payload: GradebookUpsertIn,
    request: Request,
    db: DB_Dependency,
    user: User = Depends(require_professor_or_admin),
) -> GradebookOut:
    response = grade_service.upsert_class_grades(
        db,
        actor=user,
        class_id=class_id,
        rows=payload.rows,
        request=request,
    )
    db.commit()
    return response


@router.get("/student/grades/me", response_model=Page[StudentGradeClassOut])
def my_grades(
    db: DB_Dependency,
    user: User = Depends(require_student),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> Page[StudentGradeClassOut]:
    params = pagination(page, page_size, "created_at", "asc")
    student = student_profile(db, user)
    return grade_service.list_student_grades(db, student=student, params=params)

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from typing import Any, Literal, cast

from fastapi import (
    APIRouter,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.endpoints._helpers import pagination
from app.core.audit import write_audit_log
from app.core.config import settings
from app.core.deps import DB_Dependency, require_admin
from app.core.errors import AppError
from app.core.rate_limit import face_register_limit
from app.core.security import hash_password, hash_token
from app.models import (
    AttendanceRecord,
    AttendanceSession,
    AuditLog,
    BulkImportUpload,
    Class_,
    Classroom,
    Course,
    Department,
    Enrollment,
    Professor,
    RefreshToken,
    RegistrationInvite,
    Schedule,
    Semester,
    Student,
    User,
    class_professors,
    course_professors,
    course_semesters,
)
from app.schemas.admin import (
    AlertOut,
    AlertsOut,
    AuditLogOut,
    BulkImportError,
    BulkImportPreviewOut,
    BulkImportResult,
    BulkImportUploadOut,
    ClassCreate,
    ClassOut,
    ClassProfessorOut,
    ClassUpdate,
    CourseCreate,
    CourseOut,
    CourseProfessorOut,
    CourseUpdate,
    DashboardOut,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    EnrollmentCreate,
    EnrollmentOut,
    FacultyOut,
    InviteCreate,
    PasswordResetIn,
    ProfessorOptionOut,
    ScheduleCreate,
    ScheduleOut,
    ScheduleUpdate,
    SemesterCreate,
    SemesterOut,
    SemesterUpdate,
    StudentOptionOut,
    UserAdminOut,
    UserCreate,
    UserUpdate,
)
from app.schemas.auth import InviteCreatedOut, InviteOut, Role
from app.schemas.common import Page, apply_sort, paginate
from app.schemas.face import AdminFaceRegisterIn, FaceRegisterOut, FaceStatusOut
from app.services import (
    class_service,
    department_program_service,
    face_service,
    invite_service,
)
from app.utils.uuid import new_uuid, utcnow

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _scope_id(actor: User) -> str | None:
    return actor.department_id


def _require_super_admin(actor: User) -> None:
    if actor.department_id:
        raise AppError(403, "forbidden", "Super administrator access is required")


def _assert_department_access(actor: User, department_id: str | None) -> None:
    scope = _scope_id(actor)
    if scope and department_id != scope:
        raise AppError(403, "forbidden", "You can only access your assigned department")


def _effective_department(actor: User, requested: str | None) -> str | None:
    scope = _scope_id(actor)
    if scope is None:
        return requested
    if requested and requested != scope:
        raise AppError(403, "forbidden", "You can only access your assigned department")
    return scope


def _assert_user_access(actor: User, user: User) -> None:
    scope = _scope_id(actor)
    if scope is None:
        return
    if user.department_id != scope:
        raise AppError(403, "forbidden", "You can only access users in your department")
    if user.role == "admin" and user.id != actor.id:
        raise AppError(403, "forbidden", "Department admins cannot manage other administrators")


def _get_or_404(db: Session, model: Any, entity_id: str, label: str) -> Any:
    entity = db.get(model, entity_id)
    if entity is None:
        raise AppError(404, "not_found", f"{label} not found")
    return entity


def _resolve_student(db: Session, identifier: str) -> Student:
    student = db.get(Student, identifier)
    if student is None:
        student = db.scalar(select(Student).where(Student.user_id == identifier))
    if student is None:
        raise AppError(404, "not_found", "Student not found")
    return student


def _check_unique(db: Session, model: Any, column: Any, value: Any, label: str, exclude_id: str | None = None) -> None:
    query = select(model).where(column == value)
    if exclude_id:
        query = query.where(model.id != exclude_id)
    if db.scalar(query) is not None:
        raise AppError(409, "conflict", f"{label} already exists")


def _snapshot(entity: Any, fields: list[str]) -> dict[str, Any]:
    return {field: getattr(entity, field, None) for field in fields}


def _apply(entity: Any, payload: Any) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    before = {}
    for key, value in updates.items():
        before[key] = getattr(entity, key, None)
        setattr(entity, key, value)
    return before


def _department_name(db: Session, department_id: str | None) -> str | None:
    if not department_id:
        return None
    department = db.get(Department, department_id)
    return department.name if department else None


def _user_out(db: Session, user: User) -> UserAdminOut:
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    professor = db.scalar(select(Professor).where(Professor.user_id == user.id))
    profile = student or professor
    return UserAdminOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=cast(Role, user.role),
        is_active=user.is_active,
        phone=user.phone,
        created_at=user.created_at,
        department_id=profile.department_id if profile else user.department_id,
        department_name=_department_name(
            db, profile.department_id if profile else user.department_id
        ),
        university_id=student.university_id if student else None,
        employee_id=professor.employee_id if professor else None,
        program=student.program if student else None,
        year_level=student.year_level if student else None,
        section=student.section if student else None,
        title=professor.title if professor else None,
        office=professor.office if professor else None,
    )


def _course_out(db: Session, course: Course) -> CourseOut:
    return CourseOut(
        id=course.id,
        code=course.code,
        name=course.name,
        credits=course.credits,
        course_type=course.course_type,
        department_id=course.department_id,
        department_name=_department_name(db, course.department_id),
        description=course.description,
        syllabus=course.syllabus,
        semester_ids=list(
            db.scalars(
                select(course_semesters.c.semester_id).where(
                    course_semesters.c.course_id == course.id
                )
            ).all()
        ),
        created_at=course.created_at,
    )


def _set_course_semesters(
    db: Session, course: Course, semester_ids: list[str], actor: User
) -> None:
    unique_ids = set(semester_ids)
    for semester_id in unique_ids:
        semester = _get_or_404(db, Semester, semester_id, "Semester")
        if semester.department_id:
            _assert_department_access(actor, semester.department_id)
        if semester.department_id and semester.department_id != course.department_id:
            raise AppError(400, "bad_request", "Semester belongs to a different department")
    db.execute(delete(course_semesters).where(course_semesters.c.course_id == course.id))
    for semester_id in unique_ids:
        db.execute(
            course_semesters.insert().values(
                course_id=course.id,
                semester_id=semester_id,
                created_at=utcnow(),
            )
        )


def _professor_option_out(db: Session, professor: Professor) -> ProfessorOptionOut:
    return ProfessorOptionOut(
        id=professor.id,
        user_id=professor.user_id,
        email=professor.user.email,
        full_name=professor.user.full_name,
        employee_id=professor.employee_id,
        department_id=professor.department_id,
        department_name=_department_name(db, professor.department_id),
        title=professor.title,
        is_active=professor.user.is_active,
    )


def _student_option_out(db: Session, student: Student) -> StudentOptionOut:
    return StudentOptionOut(
        id=student.id,
        user_id=student.user_id,
        email=student.user.email,
        full_name=student.user.full_name,
        university_id=student.university_id,
        department_id=student.department_id,
        department_name=_department_name(db, student.department_id),
        program=student.program,
        year_level=student.year_level,
        section=student.section,
        is_active=student.user.is_active,
    )


def _course_professor_out(db: Session, course_id: str, professor: Professor, assigned_at: datetime) -> CourseProfessorOut:
    return CourseProfessorOut(
        id=f"{course_id}:{professor.id}",
        course_id=course_id,
        professor_id=professor.id,
        full_name=professor.user.full_name,
        email=professor.user.email,
        employee_id=professor.employee_id,
        department_name=_department_name(db, professor.department_id),
        assigned_at=assigned_at,
    )


def _semester_out(db: Session, semester: Semester) -> SemesterOut:
    class_count = int(
        db.scalar(select(func.count()).select_from(Class_).where(Class_.semester_id == semester.id)) or 0
    )
    student_count = int(
        db.scalar(
            select(func.count(func.distinct(Enrollment.student_id)))
            .join(Class_, Class_.id == Enrollment.class_id)
            .where(Class_.semester_id == semester.id)
        )
        or 0
    )
    current_id = db.scalar(
        select(Semester.id)
        .where(Semester.is_active.is_(True))
        .order_by(Semester.academic_year.desc(), Semester.start_date.desc(), Semester.name.asc())
        .limit(1)
    )
    return SemesterOut(
        id=semester.id,
        name=semester.name,
        code=semester.code,
        number=semester.number,
        academic_year=semester.academic_year,
        session=semester.session,
        department_id=semester.department_id,
        department_name=_department_name(db, semester.department_id) if semester.department_id else None,
        program=semester.program,
        start_date=semester.start_date,
        end_date=semester.end_date,
        registration_start=semester.registration_start,
        registration_end=semester.registration_end,
        exam_start=semester.exam_start,
        exam_end=semester.exam_end,
        is_active=semester.is_active,
        class_count=class_count,
        student_count=student_count,
        is_current=current_id == semester.id,
        created_at=semester.created_at,
    )


def _faculty_out(db: Session, professor: Professor) -> FacultyOut:
    course_count = int(
        db.scalar(
            select(func.count())
            .select_from(course_professors)
            .where(course_professors.c.professor_id == professor.id)
        )
        or 0
    )
    class_count = int(
        db.scalar(
            select(func.count())
            .select_from(Class_)
            .where(class_service.professor_class_filter(professor.id))
        )
        or 0
    )
    return FacultyOut(
        id=professor.id,
        user_id=professor.user_id,
        email=professor.user.email,
        full_name=professor.user.full_name,
        employee_id=professor.employee_id,
        department_id=professor.department_id,
        department_name=_department_name(db, professor.department_id),
        title=professor.title,
        office=professor.office,
        is_active=professor.user.is_active,
        course_count=course_count,
        class_count=class_count,
        created_at=professor.created_at,
    )


def _class_professor_out(db: Session, class_: Class_, professor: Professor, assigned_at: datetime) -> ClassProfessorOut:
    course = db.get(Course, class_.course_id)
    semester = db.get(Semester, class_.semester_id) if class_.semester_id else None
    class_name = class_.name or (
        f"{course.code}-{class_.section}" if course else class_.section
    )
    return ClassProfessorOut(
        id=f"{class_.id}:{professor.id}",
        class_id=class_.id,
        class_name=class_name,
        course_id=class_.course_id,
        course_name=course.name if course else None,
        semester_id=class_.semester_id,
        semester=semester.name if semester else class_.term,
        academic_year=semester.academic_year if semester else None,
        professor_id=professor.id,
        full_name=professor.user.full_name,
        email=professor.user.email,
        employee_id=professor.employee_id,
        department_name=_department_name(db, professor.department_id),
        assigned_at=assigned_at,
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DB_Dependency, actor: User = Depends(require_admin)) -> DashboardOut:
    scope = _scope_id(actor)

    def count(model: Any, *conditions: Any) -> int:
        query = select(func.count()).select_from(model)
        if conditions:
            query = query.where(*conditions)
        return int(db.scalar(query) or 0)

    counts = {
        "users": count(User, User.department_id == scope) if scope else count(User),
        "students": count(Student, Student.department_id == scope) if scope else count(Student),
        "professors": count(Professor, Professor.department_id == scope)
        if scope
        else count(Professor),
        "departments": count(Department, Department.id == scope) if scope else count(Department),
        "courses": count(Course, Course.department_id == scope) if scope else count(Course),
        "classes": count(Class_, Class_.department_id == scope) if scope else count(Class_),
    }
    session_query = select(func.count()).select_from(AttendanceSession)
    active_query = select(func.count()).select_from(AttendanceSession).where(
        AttendanceSession.status == "active"
    )
    record_query = select(func.count()).select_from(AttendanceRecord)
    attended_query = (
        select(func.count())
        .select_from(AttendanceRecord)
        .where(AttendanceRecord.status.in_(["present", "late"]))
    )
    if scope:
        scoped_sessions = (
            select(AttendanceSession.id)
            .join(Class_, Class_.id == AttendanceSession.class_id)
            .where(Class_.department_id == scope)
        )
        scoped_records = (
            select(AttendanceRecord.id)
            .join(AttendanceSession, AttendanceSession.id == AttendanceRecord.session_id)
            .join(Class_, Class_.id == AttendanceSession.class_id)
            .where(Class_.department_id == scope)
        )
        session_query = session_query.where(AttendanceSession.id.in_(scoped_sessions))
        active_query = active_query.where(AttendanceSession.id.in_(scoped_sessions))
        record_query = record_query.where(AttendanceRecord.id.in_(scoped_records))
        attended_query = attended_query.where(AttendanceRecord.id.in_(scoped_records))
    counts["sessions"] = int(db.scalar(session_query) or 0)
    counts["active_sessions"] = int(db.scalar(active_query) or 0)
    counts["attendance_records"] = int(db.scalar(record_query) or 0)
    total = counts["attendance_records"]
    attended = int(db.scalar(attended_query) or 0)
    return DashboardOut(
        counts=counts,
        attendance={
            "total": total,
            "attended": attended,
            "attendance_rate": round(attended / total, 4) if total else 0.0,
        },
    )


@router.get("/alerts", response_model=AlertsOut)
def alerts(db: DB_Dependency, actor: User = Depends(require_admin)) -> AlertsOut:
    now = utcnow()
    items: list[AlertOut] = []
    attended_case = case((AttendanceRecord.status.in_(["present", "late"]), 1), else_=0)
    attendance_query = (
        select(
            Student.id,
            User.full_name,
            User.email,
            func.count(AttendanceRecord.id).label("total"),
            func.sum(attended_case).label("attended"),
        )
        .join(User, User.id == Student.user_id)
        .join(AttendanceRecord, AttendanceRecord.student_id == Student.id)
    )
    if actor.department_id:
        attendance_query = attendance_query.where(Student.department_id == actor.department_id)
    low_attendance = db.execute(
        attendance_query.group_by(Student.id, User.full_name, User.email)
        .having(func.count(AttendanceRecord.id) >= 3)
        .having(func.sum(attended_case) * 1.0 / func.count(AttendanceRecord.id) < 0.75)
        .order_by(func.count(AttendanceRecord.id).desc())
        .limit(5)
    ).all()
    for student_id, full_name, email, total, attended_count in low_attendance:
        rate = round((attended_count or 0) / total * 100)
        items.append(
            AlertOut(
                id=f"low-attendance-{student_id}",
                title=f"Low attendance: {full_name}",
                description=f"{rate}% attendance across {total} marked sessions.",
                severity="warning",
                href=f"/admin/users?search={email}",
                created_at=now,
            )
        )

    session_query = select(AttendanceSession).where(
        AttendanceSession.status == "active",
        or_(AttendanceSession.current_qr_hash.is_(None), AttendanceSession.ends_at < now),
    )
    if actor.department_id:
        session_query = session_query.join(
            Class_, Class_.id == AttendanceSession.class_id
        ).where(Class_.department_id == actor.department_id)
    sessions = db.scalars(
        session_query.order_by(AttendanceSession.starts_at.desc()).limit(5)
    ).all()
    for session in sessions:
        overdue = session.ends_at < now
        items.append(
            AlertOut(
                id=f"session-{session.id}",
                title="Active session needs attention",
                description=(
                    f"Session ended at {session.ends_at:%H:%M} but is still active."
                    if overdue
                    else "Session is active but has no QR code."
                ),
                severity="danger" if overdue else "info",
                href="/professor/sessions",
                created_at=now,
            )
        )

    return AlertsOut(items=items[:8])


@router.get("/departments", response_model=Page[DepartmentOut])
def list_departments(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=100),
    sort_by: Literal["name", "code", "created_at"] = "name",
    sort_order: Literal["asc", "desc"] = "asc",
) -> Page[DepartmentOut]:
    query = select(Department)
    if actor.department_id:
        query = query.where(Department.id == actor.department_id)
    if search:
        pattern = f"%{search}%"
        query = query.where(or_(Department.name.ilike(pattern), Department.code.ilike(pattern)))
    query = apply_sort(query, getattr(Department, sort_by), pagination(page, page_size, sort_by, sort_order))
    return paginate(db, query, pagination(page, page_size, sort_by, sort_order))


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Department:
    _require_super_admin(actor)
    _check_unique(db, Department, Department.name, payload.name, "Department name")
    _check_unique(db, Department, Department.code, payload.code, "Department code")
    department = Department(
        id=new_uuid(),
        name=payload.name,
        code=payload.code,
        description=payload.description,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(department)
    db.flush()
    department_program_service.ensure_department_semesters(db, department)
    write_audit_log(
        db,
        action="department.create",
        entity_type="department",
        entity_id=department.id,
        actor=actor,
        after=_snapshot(department, ["id", "name", "code", "description"]),
        request=request,
    )
    db.commit()
    db.refresh(department)
    return department


@router.get("/departments/{department_id}", response_model=DepartmentOut)
def get_department(
    department_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Department:
    _assert_department_access(actor, department_id)
    return _get_or_404(db, Department, department_id, "Department")


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: str,
    payload: DepartmentUpdate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> Department:
    department = _get_or_404(db, Department, department_id, "Department")
    _assert_department_access(actor, department.id)
    if payload.name:
        _check_unique(db, Department, Department.name, payload.name, "Department name", department_id)
    if payload.code:
        _check_unique(db, Department, Department.code, payload.code, "Department code", department_id)
    before = _apply(department, payload)
    department.updated_at = utcnow()
    write_audit_log(
        db,
        action="department.update",
        entity_type="department",
        entity_id=department.id,
        actor=actor,
        before=before,
        after=_snapshot(department, ["id", "name", "code", "description"]),
        request=request,
    )
    db.commit()
    return department


@router.delete("/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(
    department_id: str,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> Response:
    _require_super_admin(actor)
    department = _get_or_404(db, Department, department_id, "Department")
    administrator_count = int(
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.department_id == department_id, User.role == "admin")
        )
        or 0
    )
    if administrator_count:
        raise AppError(409, "conflict", "Department has assigned administrators and cannot be deleted")
    department_program_service.delete_department_semesters(db, department_id)
    write_audit_log(
        db,
        action="department.delete",
        entity_type="department",
        entity_id=department.id,
        actor=actor,
        before=_snapshot(department, ["id", "name", "code"]),
        request=request,
    )
    db.delete(department)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Department is referenced by other records") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/semesters", response_model=Page[SemesterOut])
def list_semesters(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=100),
    is_active: bool | None = None,
    department_id: str | None = None,
    sort_by: Literal["name", "code", "academic_year", "start_date", "created_at"] = "academic_year",
    sort_order: Literal["asc", "desc"] = "desc",
) -> Page[SemesterOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    department_id = _effective_department(actor, department_id)
    query = select(Semester)
    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(
                Semester.name.ilike(pattern),
                Semester.code.ilike(pattern),
                Semester.academic_year.ilike(pattern),
            )
        )
    if is_active is not None:
        query = query.where(Semester.is_active == is_active)
    if department_id:
        query = query.where(Semester.department_id == department_id)
    query = apply_sort(query, getattr(Semester, sort_by), params)
    result = paginate(db, query, params)
    return Page[SemesterOut](
        items=[_semester_out(db, semester) for semester in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.post("/semesters", response_model=SemesterOut, status_code=status.HTTP_201_CREATED)
def create_semester(
    payload: SemesterCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> SemesterOut:
    department_id = _effective_department(actor, payload.department_id)
    _check_unique(db, Semester, Semester.name, payload.name, "Semester name")
    _check_unique(db, Semester, Semester.code, payload.code, "Semester code")
    if department_id:
        _get_or_404(db, Department, department_id, "Department")
        if payload.number is None:
            raise AppError(400, "bad_request", "Department semester number is required")
        if department_program_service.semester_slot_exists(db, department_id, payload.number):
            raise AppError(409, "conflict", "This department semester already exists")
    semester = Semester(
        id=new_uuid(),
        name=payload.name,
        code=payload.code,
        number=payload.number,
        academic_year=payload.academic_year,
        session=payload.session,
        department_id=department_id,
        program=payload.program,
        start_date=payload.start_date,
        end_date=payload.end_date,
        registration_start=payload.registration_start,
        registration_end=payload.registration_end,
        exam_start=payload.exam_start,
        exam_end=payload.exam_end,
        is_active=payload.is_active,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(semester)
    db.flush()
    write_audit_log(
        db,
        action="semester.create",
        entity_type="semester",
        entity_id=semester.id,
        actor=actor,
        after=_snapshot(semester, ["id", "name", "code", "academic_year", "is_active"]),
        request=request,
    )
    db.commit()
    db.refresh(semester)
    return _semester_out(db, semester)


@router.get("/semesters/{semester_id}", response_model=SemesterOut)
def get_semester(
    semester_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> SemesterOut:
    semester = _get_or_404(db, Semester, semester_id, "Semester")
    _assert_department_access(actor, semester.department_id)
    return _semester_out(db, semester)


@router.patch("/semesters/{semester_id}", response_model=SemesterOut)
def update_semester(
    semester_id: str,
    payload: SemesterUpdate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> SemesterOut:
    semester = _get_or_404(db, Semester, semester_id, "Semester")
    _assert_department_access(actor, semester.department_id)
    updates = payload.model_dump(exclude_unset=True)
    if "department_id" in updates:
        updates["department_id"] = _effective_department(actor, updates["department_id"])
    if updates.get("name"):
        _check_unique(db, Semester, Semester.name, updates["name"], "Semester name", semester_id)
    if updates.get("code"):
        _check_unique(db, Semester, Semester.code, updates["code"], "Semester code", semester_id)
    if updates.get("department_id"):
        _get_or_404(db, Department, updates["department_id"], "Department")
    target_department_id = updates.get("department_id", semester.department_id)
    target_number = updates.get("number", semester.number)
    if semester.department_id and (
        target_department_id != semester.department_id or target_number != semester.number
    ):
        raise AppError(400, "bad_request", "Department semester number is fixed to 1-8")
    if target_department_id:
        if target_number is None:
            raise AppError(400, "bad_request", "Department semester number is required")
        if department_program_service.semester_slot_exists(
            db, target_department_id, target_number, exclude_id=semester_id
        ):
            raise AppError(409, "conflict", "This department semester already exists")
    before = {key: getattr(semester, key, None) for key in updates}
    for key, value in updates.items():
        setattr(semester, key, value)
    semester.updated_at = utcnow()
    write_audit_log(
        db,
        action="semester.update",
        entity_type="semester",
        entity_id=semester.id,
        actor=actor,
        before=before,
        after=_snapshot(semester, ["id", "name", "code", "academic_year", "is_active"]),
        request=request,
    )
    db.commit()
    return _semester_out(db, semester)


@router.delete("/semesters/{semester_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_semester(
    semester_id: str, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Response:
    semester = _get_or_404(db, Semester, semester_id, "Semester")
    _assert_department_access(actor, semester.department_id)
    if semester.department_id and semester.number and 1 <= semester.number <= 8:
        raise AppError(409, "conflict", "The 8 department semester slots cannot be deleted")
    class_count = int(
        db.scalar(select(func.count()).select_from(Class_).where(Class_.semester_id == semester_id)) or 0
    )
    if class_count:
        raise AppError(409, "conflict", "Semester is referenced by classes and cannot be deleted")
    write_audit_log(
        db,
        action="semester.delete",
        entity_type="semester",
        entity_id=semester.id,
        actor=actor,
        before=_snapshot(semester, ["id", "name", "code", "academic_year"]),
        request=request,
    )
    db.delete(semester)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users", response_model=Page[UserAdminOut])
def list_users(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    role: Literal["admin", "professor", "student"] | None = None,
    is_active: bool | None = None,
    semester_id: str | None = None,
    class_id: str | None = None,
    search: str | None = Query(None, max_length=100),
    sort_by: Literal["email", "full_name", "role", "created_at"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> Page[UserAdminOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(User)
    if actor.department_id:
        query = query.where(
            User.department_id == actor.department_id,
            User.role != "admin",
        )
    if role:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    if semester_id or class_id:
        enrollment_query = select(Student.user_id).join(
            Enrollment, Enrollment.student_id == Student.id
        )
        if class_id:
            enrollment_query = enrollment_query.where(Enrollment.class_id == class_id)
        if semester_id:
            enrollment_query = enrollment_query.join(
                Class_, Class_.id == Enrollment.class_id
            ).where(Class_.semester_id == semester_id)
        query = query.where(User.id.in_(enrollment_query))
    if search:
        pattern = f"%{search}%"
        query = query.where(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    query = apply_sort(query, getattr(User, sort_by), params)
    result = paginate(db, query, params)
    return Page[UserAdminOut](
        items=[_user_out(db, user) for user in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


def _create_user_record(
    db: Session, payload: UserCreate, actor: User, request: Request
) -> User:
    if actor.department_id:
        if payload.role == "admin":
            raise AppError(403, "forbidden", "Department admins cannot create administrators")
        if payload.department_id and payload.department_id != actor.department_id:
            raise AppError(403, "forbidden", "You can only create users in your department")
    department_id = _effective_department(actor, payload.department_id)
    if payload.role == "admin" and department_id is None:
        raise AppError(422, "validation_error", "A department is required for department administrators")
    email = str(payload.email).lower()
    _check_unique(db, User, User.email, email, "Email")
    if payload.role == "student":
        _check_unique(db, Student, Student.university_id, payload.university_id, "University ID")
    if payload.role == "professor":
        _check_unique(db, Professor, Professor.employee_id, payload.employee_id, "Employee ID")
    if department_id:
        _get_or_404(db, Department, department_id, "Department")
    class_ = None
    if payload.class_id:
        if payload.role != "student":
            raise AppError(400, "bad_request", "class_id is only valid for students")
        class_ = _get_or_404(db, Class_, payload.class_id, "Class")
        _assert_department_access(actor, class_.department_id)
        if department_id and class_.department_id != department_id:
            raise AppError(400, "bad_request", "Class belongs to a different department")

    user = User(
        id=new_uuid(),
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        department_id=department_id,
        phone=payload.phone,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(user)
    db.flush()
    student = None
    if payload.role == "student":
        student = Student(
            id=new_uuid(),
            user_id=user.id,
            university_id=payload.university_id,
            department_id=department_id,
            program=payload.program,
            year_level=payload.year_level,
            section=payload.section,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.add(student)
    elif payload.role == "professor":
        db.add(
            Professor(
                id=new_uuid(),
                user_id=user.id,
                employee_id=payload.employee_id,
                department_id=department_id,
                title=payload.title,
                office=payload.office,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
    db.flush()
    if student is not None and class_ is not None:
        enrollment = Enrollment(
            id=new_uuid(),
            class_id=class_.id,
            student_id=student.id,
            status="enrolled",
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        db.add(enrollment)
        db.flush()
        write_audit_log(
            db,
            action="enrollment.create",
            entity_type="enrollment",
            entity_id=enrollment.id,
            actor=actor,
            after={"class_id": class_.id, "student_id": student.id},
            reason="Student creation with class enrollment",
            request=request,
        )
    write_audit_log(
        db,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        after={"email": user.email, "role": user.role, "full_name": user.full_name},
        request=request,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "User could not be created due to duplicate identifiers") from exc
    db.refresh(user)
    return user


@router.post("/users", response_model=UserAdminOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> UserAdminOut:
    return _user_out(db, _create_user_record(db, payload, actor, request))


def _invite_out(db: Session, invite: RegistrationInvite) -> InviteOut:
    return InviteOut(
        id=invite.id,
        full_name=invite.full_name,
        email=invite.email,
        university_id=invite.university_id,
        department_id=invite.department_id,
        department_name=_department_name(db, invite.department_id),
        program=invite.program,
        year_level=invite.year_level,
        status=invite_service.invite_status(invite),
        expires_at=invite.expires_at,
        created_at=invite.created_at,
        used_at=invite.used_at,
        revoked_at=invite.revoked_at,
    )


@router.get("/invites", response_model=Page[InviteOut])
def list_invites(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: Literal["created_at", "expires_at", "full_name", "email"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> Page[InviteOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(RegistrationInvite)
    if actor.department_id:
        query = query.where(RegistrationInvite.department_id == actor.department_id)
    query = apply_sort(query, getattr(RegistrationInvite, sort_by), params)
    result = paginate(db, query, params)
    return Page[InviteOut](
        items=[_invite_out(db, invite) for invite in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.post("/invites", response_model=InviteCreatedOut, status_code=status.HTTP_201_CREATED)
def create_invite(
    payload: InviteCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> InviteCreatedOut:
    email = str(payload.email).lower()
    _check_unique(db, User, User.email, email, "Email")
    _check_unique(db, Student, Student.university_id, payload.university_id, "University ID")
    department_id = _effective_department(actor, payload.department_id)
    if department_id:
        _get_or_404(db, Department, department_id, "Department")

    now = utcnow()
    active = db.scalar(
        select(RegistrationInvite).where(
            or_(
                RegistrationInvite.email == email,
                RegistrationInvite.university_id == payload.university_id,
            ),
            RegistrationInvite.used_at.is_(None),
            RegistrationInvite.revoked_at.is_(None),
            RegistrationInvite.expires_at > now,
        )
    )
    if active is not None:
        raise AppError(409, "conflict", "An active invite already exists for this student")

    token = invite_service.new_invite_token()
    invite = RegistrationInvite(
        id=new_uuid(),
        token_hash=hash_token(token),
        full_name=payload.full_name,
        email=email,
        university_id=payload.university_id,
        department_id=department_id,
        program=payload.program,
        year_level=payload.year_level,
        expires_at=now + timedelta(days=settings.invite_ttl_days),
        created_by_user_id=actor.id,
        created_at=now,
        updated_at=now,
    )
    db.add(invite)
    db.flush()
    write_audit_log(
        db,
        action="invite.create",
        entity_type="registration_invite",
        entity_id=invite.id,
        actor=actor,
        after={"email": invite.email, "university_id": invite.university_id},
        request=request,
    )
    db.commit()
    data = _invite_out(db, invite).model_dump()
    data.update({"token": token, "url": invite_service.invite_url(token)})
    return InviteCreatedOut(**data)


@router.post("/invites/{invite_id}/revoke", response_model=InviteOut)
def revoke_invite(
    invite_id: str, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> InviteOut:
    invite = _get_or_404(db, RegistrationInvite, invite_id, "Invite")
    _assert_department_access(actor, invite.department_id)
    if invite.used_at is not None:
        raise AppError(409, "conflict", "A used invite cannot be revoked")
    if invite.revoked_at is None:
        invite.revoked_at = utcnow()
        invite.updated_at = utcnow()
        write_audit_log(
            db,
            action="invite.revoke",
            entity_type="registration_invite",
            entity_id=invite.id,
            actor=actor,
            before={"status": "pending"},
            after={"status": "revoked"},
            request=request,
        )
        db.commit()
    return _invite_out(db, invite)


_BULK_IMPORT_COLUMNS = [
    "role",
    "full_name",
    "email",
    "password",
    "university_id",
    "employee_id",
    "department",
    "phone",
    "program",
    "year_level",
    "title",
    "office",
]
_BULK_PASSWORD_MASK = "********"
_BULK_PREVIEW_SAMPLE_LIMIT = 10


def _parse_bulk_csv(
    db: Session, raw: bytes, actor: User | None = None
) -> tuple[list[tuple[int, UserCreate]], list[BulkImportError], int]:
    if len(raw) > 2_000_000:
        raise AppError(413, "validation_error", "CSV file exceeds the 2 MB limit")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(422, "validation_error", "CSV file must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise AppError(422, "validation_error", "CSV file is empty")
    missing = {"role", "full_name", "email"} - set(reader.fieldnames)
    if missing:
        raise AppError(422, "validation_error", f"CSV is missing columns: {', '.join(sorted(missing))}")
    rows = list(reader)
    if not rows:
        raise AppError(422, "validation_error", "CSV file has no data rows")
    if len(rows) > 500:
        raise AppError(422, "validation_error", "CSV import is limited to 500 rows")

    payloads: list[tuple[int, UserCreate]] = []
    errors: list[BulkImportError] = []
    for row_number, row in enumerate(rows, start=2):
        values: dict[str, Any] = {key: (value or "").strip() for key, value in row.items() if key}
        values = {key: value for key, value in values.items() if value}
        email = values.get("email", "")
        try:
            department = values.pop("department", None)
            if department and not values.get("department_id"):
                department_query = select(Department).where(
                    or_(
                        func.lower(Department.name) == department.lower(),
                        func.lower(Department.code) == department.lower(),
                    )
                )
                if actor and actor.department_id:
                    department_query = department_query.where(
                        Department.id == actor.department_id
                    )
                department_row = db.scalar(department_query)
                if department_row is None:
                    raise AppError(422, "validation_error", f"Department '{department}' was not found")
                values["department_id"] = department_row.id
            if actor and actor.department_id:
                values["department_id"] = actor.department_id
            if "year_level" in values:
                try:
                    values["year_level"] = int(values["year_level"])
                except ValueError as exc:
                    raise AppError(422, "validation_error", "year_level must be a number") from exc
            payloads.append((row_number, UserCreate(**values)))
        except (AppError, ValidationError, ValueError) as exc:
            message = exc.message if isinstance(exc, AppError) else str(exc)
            password = values.get("password")
            if password:
                message = message.replace(password, _BULK_PASSWORD_MASK)
            errors.append(BulkImportError(row=row_number, email=email, error=message[:500]))
    return payloads, errors, len(rows)


def _bulk_preview_sample(payload: UserCreate) -> dict[str, Any]:
    sample = payload.model_dump(mode="json", exclude_none=True)
    sample["email"] = str(payload.email).lower()
    sample["password"] = _BULK_PASSWORD_MASK
    return sample


def _bulk_upload_out(db: Session, upload: BulkImportUpload) -> BulkImportUploadOut:
    actor = db.get(User, upload.actor_user_id) if upload.actor_user_id else None
    return BulkImportUploadOut(
        id=upload.id,
        actor_name=actor.full_name if actor else None,
        filename=upload.filename,
        total=upload.total,
        created=upload.created,
        failed=upload.failed,
        created_at=upload.created_at,
    )


@router.get("/users/bulk/template")
def bulk_import_template() -> Response:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(_BULK_IMPORT_COLUMNS)
    writer.writerow(
        [
            "student",
            "Sample Student",
            "sample.student@university.edu",
            "Student123!",
            "STU-0001",
            "",
            "",
            "",
            "Computer Science",
            "1",
            "",
            "",
        ]
    )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="users_bulk_template.csv"'},
    )


@router.post("/users/bulk/preview", response_model=BulkImportPreviewOut)
async def preview_bulk_import(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    file: UploadFile = File(...),
) -> BulkImportPreviewOut:
    payloads, errors, total = _parse_bulk_csv(db, await file.read(), actor)
    return BulkImportPreviewOut(
        total=total,
        valid=len(payloads),
        samples=[_bulk_preview_sample(payload) for _, payload in payloads[:_BULK_PREVIEW_SAMPLE_LIMIT]],
        errors=errors,
    )


@router.get("/users/bulk/uploads", response_model=Page[BulkImportUploadOut])
def list_bulk_import_uploads(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: Literal["filename", "total", "created", "failed", "created_at"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> Page[BulkImportUploadOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(BulkImportUpload)
    if actor.department_id:
        query = query.join(User, User.id == BulkImportUpload.actor_user_id).where(
            User.department_id == actor.department_id
        )
    query = apply_sort(query, getattr(BulkImportUpload, sort_by), params)
    result = paginate(db, query, params)
    return Page[BulkImportUploadOut](
        items=[_bulk_upload_out(db, upload) for upload in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.get("/users/bulk/uploads/{upload_id}/errors.csv")
def bulk_import_errors_csv(
    upload_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Response:
    upload = _get_or_404(db, BulkImportUpload, upload_id, "Bulk import upload")
    uploader = db.get(User, upload.actor_user_id) if upload.actor_user_id else None
    _assert_department_access(actor, uploader.department_id if uploader else None)
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["row", "email", "error"])
    for error in upload.errors:
        writer.writerow([error.get("row", ""), error.get("email", ""), error.get("error", "")])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="bulk_import_errors_{upload_id}.csv"'},
    )


@router.post("/users/bulk", response_model=BulkImportResult)
async def bulk_import_users(
    request: Request,
    db: DB_Dependency,
    file: UploadFile = File(...),
    actor: User = Depends(require_admin),
) -> BulkImportResult:
    actor_id = actor.id
    payloads, parse_errors, total = _parse_bulk_csv(db, await file.read(), actor)
    errors = list(parse_errors)
    created = 0
    for row_number, payload in payloads:
        try:
            _create_user_record(db, payload, actor, request)
            created += 1
        except (AppError, ValidationError, IntegrityError, ValueError) as exc:
            db.rollback()
            message = exc.message if isinstance(exc, AppError) else str(exc)
            errors.append(
                BulkImportError(row=row_number, email=str(payload.email), error=message[:500])
            )

    upload = BulkImportUpload(
        actor_user_id=actor_id,
        filename=file.filename or "upload.csv",
        total=total,
        created=created,
        failed=len(errors),
        errors=[error.model_dump() for error in errors],
    )
    db.add(upload)
    db.flush()
    write_audit_log(
        db,
        action="user.bulk_import",
        entity_type="bulk_import_upload",
        entity_id=upload.id,
        actor=actor,
        after={"filename": upload.filename, "total": total, "created": created, "failed": len(errors)},
        request=request,
    )
    db.commit()
    db.refresh(upload)
    return BulkImportResult(
        total=total, created=created, failed=len(errors), errors=errors, upload_id=upload.id
    )


@router.get("/users/{user_id}", response_model=UserAdminOut)
def get_user(
    user_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> UserAdminOut:
    user = _get_or_404(db, User, user_id, "User")
    _assert_user_access(actor, user)
    return _user_out(db, user)


@router.patch("/users/{user_id}", response_model=UserAdminOut)
def update_user(
    user_id: str,
    payload: UserUpdate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> UserAdminOut:
    user = _get_or_404(db, User, user_id, "User")
    _assert_user_access(actor, user)
    updates = payload.model_dump(exclude_unset=True)
    before: dict[str, Any] = {}
    if "email" in updates and updates["email"] is not None:
        email = str(updates["email"]).lower()
        _check_unique(db, User, User.email, email, "Email", user_id)
        updates["email"] = email
    if "password" in updates:
        password = updates.pop("password")
        if password is not None:
            before["hashed_password"] = "<redacted>"
            updates["hashed_password"] = hash_password(password)

    profile_fields = {
        "department_id",
        "university_id",
        "employee_id",
        "program",
        "year_level",
        "section",
        "title",
        "office",
    }
    profile_updates = {key: updates.pop(key) for key in list(updates) if key in profile_fields}
    for key, value in updates.items():
        if value is None and key not in {"email", "full_name", "phone", "is_active", "hashed_password"}:
            continue
        before.setdefault(key, getattr(user, key, None))
        setattr(user, key, value)

    student = db.scalar(select(Student).where(Student.user_id == user.id))
    professor = db.scalar(select(Professor).where(Professor.user_id == user.id))
    profile = student or professor
    if user.role == "admin":
        if "department_id" in profile_updates:
            department_id = _effective_department(actor, profile_updates.pop("department_id"))
            if not department_id:
                raise AppError(422, "validation_error", "A department is required for department administrators")
            _get_or_404(db, Department, department_id, "Department")
            before["department_id"] = user.department_id
            user.department_id = department_id
        if profile_updates:
            raise AppError(
                422,
                "validation_error",
                "Profile fields require a student or professor account",
            )
    elif profile_updates:
        if profile is None:
            raise AppError(422, "validation_error", "Profile fields require a student or professor account")
        if "department_id" in profile_updates:
            department_id = _effective_department(actor, profile_updates["department_id"])
            if department_id:
                _get_or_404(db, Department, department_id, "Department")
            before["department_id"] = user.department_id
            user.department_id = department_id
            profile_updates["department_id"] = department_id
        if profile_updates.get("university_id") and student:
            _check_unique(db, Student, Student.university_id, profile_updates["university_id"], "University ID", student.id)
        if profile_updates.get("employee_id") and professor:
            _check_unique(db, Professor, Professor.employee_id, profile_updates["employee_id"], "Employee ID", professor.id)
        for key, value in profile_updates.items():
            if value is None and key not in {
                "department_id",
                "university_id",
                "employee_id",
                "program",
                "year_level",
                "section",
                "title",
                "office",
            }:
                continue
            before.setdefault(f"profile.{key}", getattr(profile, key, None))
            setattr(profile, key, value)

    user.updated_at = utcnow()
    write_audit_log(
        db,
        action="user.update",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        before=before,
        after={"email": user.email, "full_name": user.full_name, "is_active": user.is_active},
        request=request,
    )
    db.commit()
    return _user_out(db, user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: str, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Response:
    if user_id == actor.id:
        raise AppError(409, "conflict", "Administrators cannot delete their own account")
    user = _get_or_404(db, User, user_id, "User")
    _assert_user_access(actor, user)
    write_audit_log(
        db,
        action="user.delete",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        before={"email": user.email, "role": user.role},
        request=request,
    )
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/reset-password", response_model=UserAdminOut)
def reset_user_password(
    user_id: str,
    payload: PasswordResetIn,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> UserAdminOut:
    user = _get_or_404(db, User, user_id, "User")
    _assert_user_access(actor, user)
    if user.role == "admin":
        raise AppError(409, "conflict", "Admin passwords cannot be reset from user management")
    user.hashed_password = hash_password(payload.password)
    user.must_change_password = True
    user.updated_at = utcnow()
    revoked_at = utcnow()
    revoked = db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": revoked_at}, synchronize_session=False)
    write_audit_log(
        db,
        action="user.password_reset",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        before={"hashed_password": "<redacted>"},
        after={"revoked_sessions": revoked},
        request=request,
    )
    db.commit()
    return _user_out(db, user)


@router.get("/professors", response_model=Page[ProfessorOptionOut])
def list_professors(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=100),
    sort_by: Literal["full_name", "email", "employee_id", "created_at"] = "full_name",
    sort_order: Literal["asc", "desc"] = "asc",
) -> Page[ProfessorOptionOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(Professor).join(User, User.id == Professor.user_id)
    if actor.department_id:
        query = query.where(Professor.department_id == actor.department_id)
    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                Professor.employee_id.ilike(pattern),
            )
        )
    sort_column: Any
    if sort_by == "created_at":
        sort_column = Professor.created_at
    elif sort_by == "employee_id":
        sort_column = Professor.employee_id
    else:
        sort_column = getattr(User, sort_by)
    query = apply_sort(query, sort_column, params)
    result = paginate(db, query, params)
    return Page[ProfessorOptionOut](
        items=[_professor_option_out(db, professor) for professor in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.get("/faculty", response_model=Page[FacultyOut])
def list_faculty(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=100),
    department_id: str | None = None,
    is_active: bool | None = None,
    sort_by: Literal["full_name", "email", "employee_id", "created_at"] = "full_name",
    sort_order: Literal["asc", "desc"] = "asc",
) -> Page[FacultyOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    department_id = _effective_department(actor, department_id)
    query = select(Professor).join(User, User.id == Professor.user_id)
    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                Professor.employee_id.ilike(pattern),
            )
        )
    if department_id:
        query = query.where(Professor.department_id == department_id)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    sort_column: Any
    if sort_by == "created_at":
        sort_column = Professor.created_at
    elif sort_by == "employee_id":
        sort_column = Professor.employee_id
    else:
        sort_column = getattr(User, sort_by)
    query = apply_sort(query, sort_column, params)
    result = paginate(db, query, params)
    return Page[FacultyOut](
        items=[_faculty_out(db, professor) for professor in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.get("/students", response_model=Page[StudentOptionOut])
def list_students(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    semester_id: str | None = None,
    class_id: str | None = None,
    department_id: str | None = None,
    semester_number: int | None = Query(None, ge=1, le=8),
    search: str | None = Query(None, max_length=100),
    sort_by: Literal["full_name", "email", "university_id", "created_at"] = "full_name",
    sort_order: Literal["asc", "desc"] = "asc",
) -> Page[StudentOptionOut]:
    department_id = _effective_department(actor, department_id)
    if semester_number is not None and not department_id:
        raise AppError(
            400,
            "bad_request",
            "department_id is required when filtering by semester_number",
        )
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(Student).join(User, User.id == Student.user_id)
    if department_id:
        query = query.where(Student.department_id == department_id)
    if semester_number is not None:
        semester_ids = select(Semester.id).where(
            Semester.department_id == department_id,
            Semester.number == semester_number,
        )
        enrolled_ids = (
            select(Enrollment.student_id)
            .join(Class_, Class_.id == Enrollment.class_id)
            .where(Class_.semester_id.in_(semester_ids))
        )
        query = query.where(
            or_(Student.year_level == semester_number, Student.id.in_(enrolled_ids))
        )
    if semester_id or class_id:
        enrollment_query = select(Enrollment.student_id)
        if class_id:
            enrollment_query = enrollment_query.where(Enrollment.class_id == class_id)
        if semester_id:
            enrollment_query = enrollment_query.join(
                Class_, Class_.id == Enrollment.class_id
            ).where(Class_.semester_id == semester_id)
        query = query.where(Student.id.in_(enrollment_query))
    if search:
        pattern = f"%{search}%"
        query = query.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                Student.university_id.ilike(pattern),
            )
        )
    sort_column: Any
    if sort_by == "created_at":
        sort_column = Student.created_at
    elif sort_by == "university_id":
        sort_column = Student.university_id
    else:
        sort_column = getattr(User, sort_by)
    query = apply_sort(query, sort_column, params)
    result = paginate(db, query, params)
    return Page[StudentOptionOut](
        items=[_student_option_out(db, student) for student in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.get("/courses", response_model=Page[CourseOut])
def list_courses(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    department_id: str | None = None,
    search: str | None = Query(None, max_length=100),
    sort_by: Literal["code", "name", "created_at"] = "code",
    sort_order: Literal["asc", "desc"] = "asc",
) -> Page[CourseOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    department_id = _effective_department(actor, department_id)
    query = select(Course)
    if department_id:
        query = query.where(Course.department_id == department_id)
    if search:
        pattern = f"%{search}%"
        query = query.where(or_(Course.code.ilike(pattern), Course.name.ilike(pattern)))
    query = apply_sort(query, getattr(Course, sort_by), params)
    result = paginate(db, query, params)
    return Page[CourseOut](
        items=[_course_out(db, course) for course in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> CourseOut:
    department_id = _effective_department(actor, payload.department_id)
    if not department_id:
        raise AppError(400, "bad_request", "Course department is required")
    _check_unique(db, Course, Course.code, payload.code, "Course code")
    _get_or_404(db, Department, department_id, "Department")
    course = Course(
        id=new_uuid(),
        code=payload.code,
        name=payload.name,
        credits=payload.credits,
        course_type=payload.course_type,
        department_id=department_id,
        description=payload.description,
        syllabus=payload.syllabus,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(course)
    db.flush()
    _set_course_semesters(db, course, payload.semester_ids, actor)
    write_audit_log(
        db,
        action="course.create",
        entity_type="course",
        entity_id=course.id,
        actor=actor,
        after={
            **_snapshot(course, ["id", "code", "name", "credits", "department_id"]),
            "semester_ids": payload.semester_ids,
        },
        request=request,
    )
    db.commit()
    db.refresh(course)
    return _course_out(db, course)


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(
    course_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> CourseOut:
    course = _get_or_404(db, Course, course_id, "Course")
    _assert_department_access(actor, course.department_id)
    return _course_out(db, course)


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(
    course_id: str,
    payload: CourseUpdate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> CourseOut:
    course = _get_or_404(db, Course, course_id, "Course")
    _assert_department_access(actor, course.department_id)
    updates = payload.model_dump(exclude_unset=True)
    semester_ids = updates.pop("semester_ids", None)
    if updates.get("code"):
        _check_unique(db, Course, Course.code, updates["code"], "Course code", course_id)
    if "department_id" in updates:
        department_id = _effective_department(actor, updates["department_id"])
        if not department_id:
            raise AppError(400, "bad_request", "Course department is required")
        _get_or_404(db, Department, department_id, "Department")
        updates["department_id"] = department_id
    before: dict[str, Any] = {}
    for key, value in updates.items():
        before[key] = getattr(course, key, None)
        setattr(course, key, value)
    if semester_ids is not None or "department_id" in updates:
        existing_semester_ids = list(
            db.scalars(
                select(course_semesters.c.semester_id).where(
                    course_semesters.c.course_id == course.id
                )
            ).all()
        )
        before["semester_ids"] = existing_semester_ids
        _set_course_semesters(
            db,
            course,
            semester_ids if semester_ids is not None else existing_semester_ids,
            actor,
        )
    course.updated_at = utcnow()
    write_audit_log(
        db,
        action="course.update",
        entity_type="course",
        entity_id=course.id,
        actor=actor,
        before=before,
        after={
            **_snapshot(course, ["id", "code", "name", "credits", "department_id"]),
            "semester_ids": list(
                db.scalars(
                    select(course_semesters.c.semester_id).where(
                        course_semesters.c.course_id == course.id
                    )
                ).all()
            ),
        },
        request=request,
    )
    db.commit()
    return _course_out(db, course)


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: str, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Response:
    course = _get_or_404(db, Course, course_id, "Course")
    _assert_department_access(actor, course.department_id)
    write_audit_log(
        db,
        action="course.delete",
        entity_type="course",
        entity_id=course.id,
        actor=actor,
        before=_snapshot(course, ["id", "code", "name"]),
        request=request,
    )
    db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/courses/{course_id}/professors", response_model=list[CourseProfessorOut])
def list_course_professors(
    course_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> list[CourseProfessorOut]:
    course = _get_or_404(db, Course, course_id, "Course")
    _assert_department_access(actor, course.department_id)
    rows = db.execute(
        select(course_professors)
        .where(course_professors.c.course_id == course_id)
        .order_by(course_professors.c.created_at)
    ).mappings().all()
    result: list[CourseProfessorOut] = []
    for row in rows:
        professor = db.get(Professor, row["professor_id"])
        if professor:
            result.append(_course_professor_out(db, course_id, professor, row["created_at"]))
    return result


@router.post(
    "/courses/{course_id}/professors/{professor_id}",
    response_model=CourseProfessorOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_professor_to_course(
    course_id: str,
    professor_id: str,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> CourseProfessorOut:
    course = _get_or_404(db, Course, course_id, "Course")
    _assert_department_access(actor, course.department_id)
    professor = _get_or_404(db, Professor, professor_id, "Professor")
    _assert_department_access(actor, professor.department_id)
    if professor.department_id != course.department_id:
        raise AppError(400, "bad_request", "Professor belongs to a different department")
    existing = db.execute(
        select(course_professors).where(
            course_professors.c.course_id == course_id,
            course_professors.c.professor_id == professor_id,
        )
    ).first()
    if existing:
        raise AppError(409, "conflict", "Professor is already assigned to this course")
    assigned_at = utcnow()
    try:
        db.execute(
            course_professors.insert().values(
                course_id=course_id, professor_id=professor_id, created_at=assigned_at
            )
        )
        write_audit_log(
            db,
            action="course_professor.assign",
            entity_type="course_professor",
            entity_id=professor_id,
            actor=actor,
            after={"course_id": course_id, "professor_id": professor_id},
            request=request,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Professor is already assigned to this course") from exc
    return _course_professor_out(db, course_id, professor, assigned_at)


@router.delete(
    "/courses/{course_id}/professors/{professor_id}", status_code=status.HTTP_204_NO_CONTENT
)
def unassign_professor_from_course(
    course_id: str,
    professor_id: str,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> Response:
    course = _get_or_404(db, Course, course_id, "Course")
    _assert_department_access(actor, course.department_id)
    row = db.execute(
        select(course_professors).where(
            course_professors.c.course_id == course_id,
            course_professors.c.professor_id == professor_id,
        )
    ).first()
    if row is None:
        raise AppError(404, "not_found", "Course professor assignment not found")
    db.execute(
        course_professors.delete().where(
            course_professors.c.course_id == course_id,
            course_professors.c.professor_id == professor_id,
        )
    )
    write_audit_log(
        db,
        action="course_professor.unassign",
        entity_type="course_professor",
        entity_id=professor_id,
        actor=actor,
        before={"course_id": course_id, "professor_id": professor_id},
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/classes", response_model=Page[ClassOut])
def list_classes(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    course_id: str | None = None,
    professor_id: str | None = None,
    department_id: str | None = None,
    semester_id: str | None = None,
    is_active: bool | None = None,
    search: str | None = Query(None, max_length=100),
    sort_by: Literal["section", "term", "created_at"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> Page[ClassOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    department_id = _effective_department(actor, department_id)
    query = select(Class_)
    if course_id:
        query = query.where(Class_.course_id == course_id)
    if professor_id:
        query = query.where(Class_.professor_id == professor_id)
    if department_id:
        query = query.where(Class_.department_id == department_id)
    if semester_id:
        query = query.where(Class_.semester_id == semester_id)
    if is_active is not None:
        query = query.where(Class_.is_active == is_active)
    if search:
        pattern = f"%{search}%"
        query = query.outerjoin(Semester, Semester.id == Class_.semester_id).where(
            or_(
                Class_.section.ilike(pattern),
                Class_.term.ilike(pattern),
                Class_.name.ilike(pattern),
                Semester.name.ilike(pattern),
                Semester.code.ilike(pattern),
            )
        )
    query = apply_sort(query, getattr(Class_, sort_by), params)
    result = paginate(db, query, params)
    return Page[ClassOut](
        items=[class_service.class_to_out(db, class_) for class_ in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


def _validate_class_refs(
    db: Session,
    payload: Any,
    actor: User,
    existing_department_id: str | None = None,
) -> Semester | None:
    course = _get_or_404(db, Course, payload.course_id, "Course")
    department_id = _effective_department(actor, payload.department_id)
    if existing_department_id is not None:
        _assert_department_access(actor, existing_department_id)
        if department_id and department_id != existing_department_id:
            raise AppError(403, "forbidden", "You can only access your assigned department")
        department_id = existing_department_id
    if department_id and course.department_id != department_id:
        raise AppError(400, "bad_request", "Course belongs to a different department")
    if payload.professor_id:
        professor = _get_or_404(db, Professor, payload.professor_id, "Professor")
        _assert_department_access(actor, professor.department_id)
        if department_id and professor.department_id != department_id:
            raise AppError(400, "bad_request", "Professor belongs to a different department")
    if department_id:
        _get_or_404(db, Department, department_id, "Department")
    if getattr(payload, "semester_id", None):
        semester = _get_or_404(db, Semester, payload.semester_id, "Semester")
        _assert_department_access(actor, semester.department_id)
        if department_id and semester.department_id != department_id:
            raise AppError(400, "bad_request", "Semester belongs to a different department")
        return semester
    return None


@router.post("/classes", response_model=ClassOut, status_code=status.HTTP_201_CREATED)
def create_class(
    payload: ClassCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> ClassOut:
    semester = _validate_class_refs(db, payload, actor)
    course = _get_or_404(db, Course, payload.course_id, "Course")
    department_id = (
        _effective_department(actor, payload.department_id)
        or (semester.department_id if semester else None)
        or course.department_id
    )
    class_ = Class_(
        id=new_uuid(),
        course_id=payload.course_id,
        professor_id=payload.professor_id,
        department_id=department_id,
        semester_id=semester.id if semester else None,
        section=payload.section,
        term=payload.term or (semester.name if semester else ""),
        name=payload.name,
        capacity=payload.capacity,
        is_active=payload.is_active,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(class_)
    db.flush()
    write_audit_log(
        db,
        action="class.create",
        entity_type="class",
        entity_id=class_.id,
        actor=actor,
        after=_snapshot(class_, ["id", "course_id", "professor_id", "section", "term"]),
        request=request,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Class with this course, section, and term already exists") from exc
    db.refresh(class_)
    return class_service.class_to_out(db, class_)


@router.get("/classes/{class_id}", response_model=ClassOut)
def get_class(
    class_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> ClassOut:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    return class_service.class_to_out(db, class_)


@router.patch("/classes/{class_id}", response_model=ClassOut)
def update_class(
    class_id: str,
    payload: ClassUpdate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> ClassOut:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    if payload.department_id:
        department_id = _effective_department(actor, payload.department_id)
        if class_.department_id and department_id != class_.department_id:
            raise AppError(403, "forbidden", "Classes cannot be moved between departments")
    if payload.course_id:
        course = _get_or_404(db, Course, payload.course_id, "Course")
        if class_.department_id and course.department_id != class_.department_id:
            raise AppError(400, "bad_request", "Course belongs to a different department")
    if payload.professor_id:
        professor = _get_or_404(db, Professor, payload.professor_id, "Professor")
        _assert_department_access(actor, professor.department_id)
        if class_.department_id and professor.department_id != class_.department_id:
            raise AppError(400, "bad_request", "Professor belongs to a different department")
    semester = None
    if payload.semester_id:
        semester = _get_or_404(db, Semester, payload.semester_id, "Semester")
        _assert_department_access(actor, semester.department_id)
        if class_.department_id and semester.department_id != class_.department_id:
            raise AppError(400, "bad_request", "Semester belongs to a different department")
    before = _apply(class_, payload)
    if semester and "term" not in payload.model_fields_set:
        before["term"] = class_.term
        class_.term = semester.name
    class_.updated_at = utcnow()
    write_audit_log(
        db,
        action="class.update",
        entity_type="class",
        entity_id=class_.id,
        actor=actor,
        before=before,
        after=_snapshot(class_, ["id", "course_id", "professor_id", "section", "term", "capacity"]),
        request=request,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Class update conflicts with an existing class") from exc
    return class_service.class_to_out(db, class_)


@router.delete("/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(
    class_id: str, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Response:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    write_audit_log(
        db,
        action="class.delete",
        entity_type="class",
        entity_id=class_.id,
        actor=actor,
        before=_snapshot(class_, ["id", "course_id", "section", "term"]),
        request=request,
    )
    db.delete(class_)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/classes/{class_id}/professors", response_model=list[ClassProfessorOut])
def list_class_professors(
    class_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> list[ClassProfessorOut]:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    rows = db.execute(
        select(class_professors)
        .where(class_professors.c.class_id == class_id)
        .order_by(class_professors.c.created_at)
    ).mappings().all()
    result: list[ClassProfessorOut] = []
    for row in rows:
        professor = db.get(Professor, row["professor_id"])
        if professor:
            result.append(_class_professor_out(db, class_, professor, row["created_at"]))
    return result


@router.post(
    "/classes/{class_id}/professors/{professor_id}",
    response_model=ClassProfessorOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_professor_to_class(
    class_id: str,
    professor_id: str,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> ClassProfessorOut:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    professor = _get_or_404(db, Professor, professor_id, "Professor")
    _assert_department_access(actor, professor.department_id)
    if professor.department_id != class_.department_id:
        raise AppError(400, "bad_request", "Professor belongs to a different department")
    existing = db.execute(
        select(class_professors).where(
            class_professors.c.class_id == class_id,
            class_professors.c.professor_id == professor_id,
        )
    ).first()
    if existing:
        raise AppError(409, "conflict", "Professor is already assigned to this class")
    assigned_at = utcnow()
    db.execute(
        class_professors.insert().values(
            class_id=class_id, professor_id=professor_id, created_at=assigned_at
        )
    )
    primary_before = class_.professor_id
    if class_.professor_id is None:
        class_.professor_id = professor_id
        class_.updated_at = assigned_at
    write_audit_log(
        db,
        action="class_professor.assign",
        entity_type="class_professor",
        entity_id=professor_id,
        actor=actor,
        after={
            "class_id": class_id,
            "professor_id": professor_id,
            "primary_before": primary_before,
            "primary_after": class_.professor_id,
        },
        request=request,
    )
    db.commit()
    return _class_professor_out(db, class_, professor, assigned_at)


@router.delete(
    "/classes/{class_id}/professors/{professor_id}", status_code=status.HTTP_204_NO_CONTENT
)
def unassign_professor_from_class(
    class_id: str,
    professor_id: str,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> Response:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    row = db.execute(
        select(class_professors).where(
            class_professors.c.class_id == class_id,
            class_professors.c.professor_id == professor_id,
        )
    ).first()
    if row is None:
        raise AppError(404, "not_found", "Class professor assignment not found")
    db.execute(
        class_professors.delete().where(
            class_professors.c.class_id == class_id,
            class_professors.c.professor_id == professor_id,
        )
    )
    primary_before = class_.professor_id
    if class_.professor_id == professor_id:
        replacement = db.execute(
            select(class_professors.c.professor_id)
            .where(
                class_professors.c.class_id == class_id,
                class_professors.c.professor_id != professor_id,
            )
            .order_by(class_professors.c.created_at)
        ).scalar()
        class_.professor_id = replacement
        class_.updated_at = utcnow()
    write_audit_log(
        db,
        action="class_professor.unassign",
        entity_type="class_professor",
        entity_id=professor_id,
        actor=actor,
        before={
            "class_id": class_id,
            "professor_id": professor_id,
            "primary_before": primary_before,
            "primary_after": class_.professor_id,
        },
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/classes/{class_id}/enrollments", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED
)
def enroll_student(
    class_id: str,
    payload: EnrollmentCreate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> Enrollment:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    student = db.get(Student, payload.student_id)
    if student is None:
        raise AppError(404, "not_found", "Student not found")
    _assert_department_access(actor, student.department_id)
    if student.department_id != class_.department_id:
        raise AppError(400, "bad_request", "Student belongs to a different department")
    if db.scalar(
        select(Enrollment).where(Enrollment.class_id == class_id, Enrollment.student_id == student.id)
    ):
        raise AppError(409, "conflict", "Student is already enrolled in this class")
    enrollment = Enrollment(
        id=new_uuid(),
        class_id=class_id,
        student_id=student.id,
        status="enrolled",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(enrollment)
    db.flush()
    write_audit_log(
        db,
        action="enrollment.create",
        entity_type="enrollment",
        entity_id=enrollment.id,
        actor=actor,
        after={"class_id": class_id, "student_id": student.id},
        request=request,
    )
    db.commit()
    db.refresh(enrollment)
    return enrollment


@router.delete("/classes/{class_id}/enrollments/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def unenroll_student(
    class_id: str,
    student_id: str,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> Response:
    class_ = _get_or_404(db, Class_, class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    student = db.get(Student, student_id)
    if student is None:
        raise AppError(404, "not_found", "Student not found")
    _assert_department_access(actor, student.department_id)
    enrollment = db.scalar(
        select(Enrollment).where(Enrollment.class_id == class_id, Enrollment.student_id == student_id)
    )
    if enrollment is None:
        raise AppError(404, "not_found", "Enrollment not found")
    write_audit_log(
        db,
        action="enrollment.delete",
        entity_type="enrollment",
        entity_id=enrollment.id,
        actor=actor,
        before={"class_id": class_id, "student_id": student_id},
        request=request,
    )
    db.delete(enrollment)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/schedules", response_model=Page[ScheduleOut])
def list_schedules(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    class_id: str | None = None,
    classroom_id: str | None = None,
    day_of_week: int | None = Query(None, ge=0, le=6),
    sort_by: Literal["day_of_week", "start_time", "created_at"] = "day_of_week",
    sort_order: Literal["asc", "desc"] = "asc",
) -> Page[ScheduleOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(Schedule)
    if actor.department_id:
        query = query.join(Class_, Class_.id == Schedule.class_id).where(
            Class_.department_id == actor.department_id
        )
    if class_id:
        query = query.where(Schedule.class_id == class_id)
    if classroom_id:
        query = query.where(Schedule.classroom_id == classroom_id)
    if day_of_week is not None:
        query = query.where(Schedule.day_of_week == day_of_week)
    query = apply_sort(query, getattr(Schedule, sort_by), params)
    result = paginate(db, query, params)
    return Page[ScheduleOut](
        items=[class_service.schedule_to_out(db, schedule) for schedule in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        pages=result.pages,
    )


@router.post("/schedules", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduleCreate, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> ScheduleOut:
    class_ = _get_or_404(db, Class_, payload.class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    if payload.classroom_id:
        _get_or_404(db, Classroom, payload.classroom_id, "Classroom")
    schedule = Schedule(
        id=new_uuid(),
        class_id=payload.class_id,
        classroom_id=payload.classroom_id,
        day_of_week=payload.day_of_week,
        start_time=payload.start_time,
        end_time=payload.end_time,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    try:
        db.add(schedule)
        db.flush()
        write_audit_log(
            db,
            action="schedule.create",
            entity_type="schedule",
            entity_id=schedule.id,
            actor=actor,
            after=_snapshot(schedule, ["id", "class_id", "classroom_id", "day_of_week", "start_time", "end_time"]),
            request=request,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Schedule already exists for this class, day, and start time") from exc
    db.refresh(schedule)
    return class_service.schedule_to_out(db, schedule)


@router.get("/schedules/{schedule_id}", response_model=ScheduleOut)
def get_schedule(
    schedule_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> ScheduleOut:
    schedule = _get_or_404(db, Schedule, schedule_id, "Schedule")
    class_ = _get_or_404(db, Class_, schedule.class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    return class_service.schedule_to_out(db, schedule)


@router.patch("/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: str,
    payload: ScheduleUpdate,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> ScheduleOut:
    schedule = _get_or_404(db, Schedule, schedule_id, "Schedule")
    current_class = _get_or_404(db, Class_, schedule.class_id, "Class")
    _assert_department_access(actor, current_class.department_id)
    updates = payload.model_dump(exclude_unset=True)
    before = _snapshot(schedule, list(updates))
    for key, value in updates.items():
        setattr(schedule, key, value)
    class_ = _get_or_404(db, Class_, schedule.class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    if current_class.department_id != class_.department_id:
        raise AppError(403, "forbidden", "Schedules cannot be moved between departments")
    if schedule.classroom_id:
        _get_or_404(db, Classroom, schedule.classroom_id, "Classroom")
    if schedule.end_time <= schedule.start_time:
        raise AppError(422, "validation_error", "end_time must be later than start_time")
    schedule.updated_at = utcnow()
    write_audit_log(
        db,
        action="schedule.update",
        entity_type="schedule",
        entity_id=schedule.id,
        actor=actor,
        before=before,
        after=_snapshot(schedule, ["id", "class_id", "classroom_id", "day_of_week", "start_time", "end_time"]),
        request=request,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "conflict", "Schedule already exists for this class, day, and start time") from exc
    return class_service.schedule_to_out(db, schedule)


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: str, request: Request, db: DB_Dependency, actor: User = Depends(require_admin)
) -> Response:
    schedule = _get_or_404(db, Schedule, schedule_id, "Schedule")
    class_ = _get_or_404(db, Class_, schedule.class_id, "Class")
    _assert_department_access(actor, class_.department_id)
    write_audit_log(
        db,
        action="schedule.delete",
        entity_type="schedule",
        entity_id=schedule.id,
        actor=actor,
        before=_snapshot(schedule, ["id", "class_id", "classroom_id", "day_of_week", "start_time", "end_time"]),
        request=request,
    )
    db.delete(schedule)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/face/status/{student_id}", response_model=FaceStatusOut)
def admin_face_status(
    student_id: str, db: DB_Dependency, actor: User = Depends(require_admin)
) -> FaceStatusOut:
    student = _resolve_student(db, student_id)
    _assert_department_access(actor, student.department_id)
    consent = student.consent
    count = face_service.active_embedding_count(db, student)
    return FaceStatusOut(
        is_registered=count > 0,
        embedding_count=count,
        model_name=settings.face_model_name,
        consent_version=consent.consent_version if consent else None,
        consented_at=consent.consented_at if consent else None,
        requires_new_consent=consent is None
        or not consent.is_active
        or consent.consent_version != settings.biometric_consent_version,
        liveness_min_frames=settings.face_liveness_min_frames,
    )


@router.post("/face/register/{student_id}", response_model=FaceRegisterOut, status_code=status.HTTP_201_CREATED)
@face_register_limit
def admin_register_face(
    student_id: str,
    payload: AdminFaceRegisterIn,
    request: Request,
    db: DB_Dependency,
    actor: User = Depends(require_admin),
) -> FaceRegisterOut:
    if payload.consent_version != settings.biometric_consent_version:
        raise AppError(
            422,
            "validation_error",
            "Biometric consent version is outdated",
            {"expected_version": settings.biometric_consent_version},
        )
    student = _resolve_student(db, student_id)
    _assert_department_access(actor, student.department_id)
    analysis = face_service.analyze_client_frames(payload.descriptors, payload.centers)
    count = face_service.register_embeddings(db, student, analysis)
    face_service.set_consent(db, student, payload.consent_version)
    write_audit_log(
        db,
        action="face.register_admin",
        entity_type="student",
        entity_id=student.id,
        actor=actor,
        after={
            "embedding_count": count,
            "consent_version": payload.consent_version,
            "consent_reference": payload.consent_reference,
            "consent_confirmed_by": actor.id,
            "model": settings.face_model_name,
        },
        reason=f"Admin-recorded biometric consent: {payload.consent_reference}",
        request=request,
    )
    db.commit()
    return FaceRegisterOut(
        embedding_count=count,
        model_name=settings.face_model_name,
        consent_version=payload.consent_version,
        similarity_threshold=settings.face_match_threshold,
    )


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def list_audit_logs(
    db: DB_Dependency,
    actor: User = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    actor_id: str | None = None,
    action: str | None = Query(None, max_length=100),
    entity_type: str | None = Query(None, max_length=60),
    entity_id: str | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    sort_by: Literal["created_at", "action", "entity_type"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
) -> Page[AuditLogOut]:
    params = pagination(page, page_size, sort_by, sort_order)
    query = select(AuditLog)
    if actor.department_id:
        query = query.where(
            AuditLog.actor_user_id.in_(
                select(User.id).where(User.department_id == actor.department_id)
            )
        )
    if actor_id:
        query = query.where(AuditLog.actor_user_id == actor_id)
    if action:
        query = query.where(AuditLog.action.ilike(f"%{action}%"))
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    if entity_id:
        query = query.where(AuditLog.entity_id == entity_id)
    if from_date:
        query = query.where(AuditLog.created_at >= from_date)
    if to_date:
        query = query.where(AuditLog.created_at <= to_date)
    query = apply_sort(query, getattr(AuditLog, sort_by), params)
    return paginate(db, query, params)

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    AuditLog,
    Class_,
    Course,
    Department,
    RefreshToken,
    Semester,
    Student,
    User,
)
from app.utils.uuid import new_uuid, utcnow
from tests.conftest import (
    create_academic_data,
    create_session_record,
    create_user,
    login_headers,
)


def test_admin_creates_role_specific_accounts_and_options(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    headers = login_headers(client, "admin@university.edu", "Admin123!")
    department = client.post(
        "/api/v1/admin/departments",
        headers=headers,
        json={"name": "Engineering", "code": "ENG"},
    )
    assert department.status_code == 201
    department_id = department.json()["id"]

    professor = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "newprof@university.edu",
            "password": "Professor123!",
            "full_name": "New Professor",
            "role": "professor",
            "employee_id": "EMP-100",
            "department_id": department_id,
            "title": "Dr.",
            "office": "Room 12",
        },
    )
    assert professor.status_code == 201, professor.text
    assert professor.json()["employee_id"] == "EMP-100"
    assert professor.json()["title"] == "Dr."

    student = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "newstudent@university.edu",
            "password": "Student123!",
            "full_name": "New Student",
            "role": "student",
            "university_id": "STU-100",
            "department_id": department_id,
            "program": "Software Engineering",
            "year_level": 2,
        },
    )
    assert student.status_code == 201, student.text
    assert student.json()["university_id"] == "STU-100"
    assert student.json()["program"] == "Software Engineering"

    professor_options = client.get("/api/v1/admin/professors", headers=headers, params={"page_size": 100})
    assert professor_options.status_code == 200
    professor_option = next(
        item for item in professor_options.json()["items"] if item["employee_id"] == "EMP-100"
    )
    assert professor_option["id"] != professor_option["user_id"]

    student_options = client.get("/api/v1/admin/students", headers=headers, params={"page_size": 100})
    assert student_options.status_code == 200
    student_option = next(
        item for item in student_options.json()["items"] if item["university_id"] == "STU-100"
    )
    assert student_option["id"] != student_option["user_id"]


def test_admin_assigns_course_to_department_semesters(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    department = Department(
        id=new_uuid(), name="Engineering", code="ENG", created_at=utcnow(), updated_at=utcnow()
    )
    semester = Semester(
        id=new_uuid(),
        name="Engineering Semester 1",
        code="ENG-S1",
        number=1,
        academic_year="2026",
        department_id=department.id,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db_session.add_all([department, semester])
    db_session.flush()
    headers = login_headers(client, "admin@university.edu", "Admin123!")

    created = client.post(
        "/api/v1/admin/courses",
        headers=headers,
        json={
            "code": "ENG101",
            "name": "Engineering Fundamentals",
            "department_id": department.id,
            "semester_ids": [semester.id],
        },
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["id"]
    assert created.json()["semester_ids"] == [semester.id]

    updated = client.patch(
        f"/api/v1/admin/courses/{course_id}",
        headers=headers,
        json={"semester_ids": []},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["semester_ids"] == []


def test_admin_assigns_professor_to_course_and_creates_section_enrollment(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    data = create_academic_data(db_session)
    headers = login_headers(client, "admin@university.edu", "Admin123!")
    course_id = str(data["course"].id)
    professor_id = str(data["professor"].id)

    assigned = client.post(f"/api/v1/admin/courses/{course_id}/professors/{professor_id}", headers=headers)
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["professor_id"] == professor_id

    duplicate = client.post(f"/api/v1/admin/courses/{course_id}/professors/{professor_id}", headers=headers)
    assert duplicate.status_code == 409

    assign_log = (
        db_session.query(AuditLog).filter(AuditLog.action == "course_professor.assign").one()
    )
    assert assign_log.entity_id == professor_id
    assert len(assign_log.entity_id or "") <= 36
    assert assign_log.after_json["course_id"] == course_id

    listed = client.get(f"/api/v1/admin/courses/{course_id}/professors", headers=headers)
    assert listed.status_code == 200
    assert [item["professor_id"] for item in listed.json()] == [professor_id]

    section = client.post(
        "/api/v1/admin/classes",
        headers=headers,
        json={
            "course_id": course_id,
            "professor_id": professor_id,
            "department_id": str(data["department"].id),
            "section": "B",
            "term": "Spring-2027",
            "capacity": 40,
            "is_active": True,
        },
    )
    assert section.status_code == 201, section.text
    class_id = section.json()["id"]
    assert section.json()["professor_id"] == professor_id

    enrolled = client.post(
        f"/api/v1/admin/classes/{class_id}/enrollments",
        headers=headers,
        json={"student_id": str(data["other"].id)},
    )
    assert enrolled.status_code == 201, enrolled.text
    assert enrolled.json()["student_id"] == str(data["other"].id)

    unassigned = client.delete(f"/api/v1/admin/courses/{course_id}/professors/{professor_id}", headers=headers)
    assert unassigned.status_code == 204

    unassign_log = (
        db_session.query(AuditLog).filter(AuditLog.action == "course_professor.unassign").one()
    )
    assert unassign_log.entity_id == professor_id
    assert len(unassign_log.entity_id or "") <= 36


def test_admin_password_reset_revokes_refresh_sessions(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    create_user(
        db_session,
        email="target@university.edu",
        password="Student123!",
        role="student",
        full_name="Target Student",
        university_id="TGT-100",
    )
    admin_headers = login_headers(client, "admin@university.edu", "Admin123!")
    client.post("/api/v1/auth/login", json={"email": "target@university.edu", "password": "Student123!"})
    user = db_session.scalar(select(User).where(User.email == "target@university.edu"))
    assert user is not None

    response = client.post(
        f"/api/v1/admin/users/{user.id}/reset-password",
        headers=admin_headers,
        json={"password": "NewStudent123!"},
    )
    assert response.status_code == 200, response.text

    tokens = db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).all()
    assert tokens
    assert all(token.revoked_at is not None for token in tokens)

    old_login = client.post(
        "/api/v1/auth/login", json={"email": "target@university.edu", "password": "Student123!"}
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login", json={"email": "target@university.edu", "password": "NewStudent123!"}
    )
    assert new_login.status_code == 200

    admin_self = db_session.scalar(select(User).where(User.email == "admin@university.edu"))
    assert admin_self is not None
    blocked = client.post(
        f"/api/v1/admin/users/{admin_self.id}/reset-password",
        headers=admin_headers,
        json={"password": "AnotherAdmin123!"},
    )
    assert blocked.status_code == 409


def test_admin_user_update_supports_profile_fields(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    create_user(
        db_session,
        email="student@university.edu",
        password="Student123!",
        role="student",
        full_name="Student",
        university_id="STU-200",
    )
    headers = login_headers(client, "admin@university.edu", "Admin123!")
    user = db_session.scalar(select(User).where(User.email == "student@university.edu"))
    assert user is not None

    response = client.patch(
        f"/api/v1/admin/users/{user.id}",
        headers=headers,
        json={"program": "Data Science", "year_level": 3, "is_active": False},
    )
    assert response.status_code == 200, response.text
    assert response.json()["program"] == "Data Science"
    assert response.json()["year_level"] == 3
    assert response.json()["is_active"] is False

    student = db_session.scalar(select(Student).where(Student.user_id == user.id))
    assert student is not None
    assert student.program == "Data Science"
    assert student.year_level == 3


def test_admin_bulk_import_reports_row_errors(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    headers = login_headers(client, "admin@university.edu", "Admin123!")
    csv_text = (
        "role,full_name,email,password,university_id\n"
        "student,Bulk Student,bulk@university.edu,Student123!,STU-300\n"
        "student,Weak Password,weak@university.edu,short,STU-301\n"
    )

    response = client.post(
        "/api/v1/admin/users/bulk",
        headers=headers,
        files={"file": ("users.csv", csv_text, "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert body["created"] == 1
    assert body["failed"] == 1
    assert body["errors"][0]["row"] == 3


def test_admin_alerts_include_low_attendance_students(client: TestClient, db_session: Session) -> None:
    data = create_academic_data(db_session)
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    enrolled = data["enrolled"]
    for status in ("present", "absent", "absent"):
        session = create_session_record(db_session, data)
        db_session.add(
            AttendanceRecord(
                id=new_uuid(),
                session_id=session.id,
                student_id=enrolled.id,
                status=status,
                method="qr",
                marked_at=utcnow(),
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
    db_session.commit()
    headers = login_headers(client, "admin@university.edu", "Admin123!")

    response = client.get("/api/v1/admin/alerts", headers=headers)
    assert response.status_code == 200, response.text
    titles = [alert["title"] for alert in response.json()["items"]]
    assert any("Low attendance" in title for title in titles)


def test_department_admin_is_scoped_and_can_manage_sections(
    client: TestClient, db_session: Session
) -> None:
    data = create_academic_data(db_session)
    department_id = str(data["department"].id)
    other_department = Department(
        id=new_uuid(), name="Business", code="BUS", created_at=utcnow(), updated_at=utcnow()
    )
    db_session.add(other_department)
    db_session.flush()
    other_student = create_user(
        db_session,
        email="business.student@university.edu",
        password="Student123!",
        role="student",
        full_name="Business Student",
        university_id="BUS-001",
        department_id=other_department.id,
        section="C",
    )
    create_user(
        db_session,
        email="super@university.edu",
        password="Admin123!",
        role="admin",
        full_name="Super Admin",
    )
    super_headers = login_headers(client, "super@university.edu", "Admin123!")

    created_admin = client.post(
        "/api/v1/admin/users",
        headers=super_headers,
        json={
            "email": "dept.admin@university.edu",
            "password": "Admin123!",
            "full_name": "Department Admin",
            "role": "admin",
            "department_id": department_id,
        },
    )
    assert created_admin.status_code == 201, created_admin.text
    assert created_admin.json()["department_id"] == department_id
    unassign_department = client.patch(
        f"/api/v1/admin/users/{created_admin.json()['id']}",
        headers=super_headers,
        json={"department_id": None},
    )
    assert unassign_department.status_code == 422
    delete_department_with_admin = client.delete(
        f"/api/v1/admin/departments/{department_id}",
        headers=super_headers,
    )
    assert delete_department_with_admin.status_code == 409
    missing_admin_department = client.post(
        "/api/v1/admin/users",
        headers=super_headers,
        json={
            "email": "unscoped.admin@university.edu",
            "password": "Admin123!",
            "full_name": "Unscoped Admin",
            "role": "admin",
        },
    )
    assert missing_admin_department.status_code == 422

    headers = login_headers(client, "dept.admin@university.edu", "Admin123!")
    admin_profile = client.get("/api/v1/auth/me", headers=headers)
    assert admin_profile.status_code == 200
    assert admin_profile.json()["department_id"] == department_id
    departments = client.get("/api/v1/admin/departments", headers=headers)
    assert departments.status_code == 200
    assert [item["id"] for item in departments.json()["items"]] == [department_id]

    users = client.get("/api/v1/admin/users", headers=headers, params={"page_size": 100})
    assert users.status_code == 200
    assert other_student.id not in {item["id"] for item in users.json()["items"]}

    hidden_user = client.get(f"/api/v1/admin/users/{other_student.id}", headers=headers)
    assert hidden_user.status_code == 403

    cross_department = client.get(
        "/api/v1/admin/students",
        headers=headers,
        params={"department_id": str(other_department.id)},
    )
    assert cross_department.status_code == 403

    other_course = Course(
        id=new_uuid(),
        code="BUS101",
        name="Business",
        credits=3,
        department_id=other_department.id,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    other_class = Class_(
        id=new_uuid(),
        course_id=other_course.id,
        department_id=other_department.id,
        section="C",
        term="Fall-2026",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db_session.add_all([other_course, other_class])
    db_session.flush()
    subjects = client.get("/api/v1/admin/subjects", headers=headers, params={"page_size": 100})
    assert subjects.status_code == 200
    assert other_course.id not in {item["id"] for item in subjects.json()["items"]}
    hidden_subject = client.get(f"/api/v1/admin/subjects/{other_course.id}", headers=headers)
    assert hidden_subject.status_code == 403
    hidden_department_details = client.get(
        f"/api/v1/admin/departments/{other_department.id}/details", headers=headers
    )
    assert hidden_department_details.status_code == 403
    cross_department_timetable = client.get(
        "/api/v1/admin/timetable",
        headers=headers,
        params={"department_id": str(other_department.id)},
    )
    assert cross_department_timetable.status_code == 403
    cross_department_schedule = client.post(
        "/api/v1/admin/schedules/check-conflicts",
        headers=headers,
        json={
            "class_id": other_class.id,
            "days_of_week": [0],
            "start_time": "09:00",
            "end_time": "10:00",
        },
    )
    assert cross_department_schedule.status_code == 403
    global_classroom_update = client.patch(
        f"/api/v1/admin/classrooms/{data['classroom'].id}",
        headers=headers,
        json={"name": "Shared Room"},
    )
    assert global_classroom_update.status_code == 403

    forbidden_admin = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "another.admin@university.edu",
            "password": "Admin123!",
            "full_name": "Another Admin",
            "role": "admin",
            "department_id": department_id,
        },
    )
    assert forbidden_admin.status_code == 403

    student_response = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "scoped.student@university.edu",
            "password": "Student123!",
            "full_name": "Scoped Student",
            "role": "student",
            "university_id": "SCP-001",
            "year_level": 2,
            "section": "B",
        },
    )
    assert student_response.status_code == 201, student_response.text
    assert student_response.json()["department_id"] == department_id
    assert student_response.json()["section"] == "B"

    student_headers = login_headers(client, "scoped.student@university.edu", "Student123!")
    profile = client.get("/api/v1/me/profile", headers=student_headers)
    assert profile.status_code == 200
    assert profile.json()["section"] == "B"
    auth_profile = client.get("/api/v1/auth/me", headers=student_headers)
    assert auth_profile.status_code == 200
    assert auth_profile.json()["section"] == "B"

    cannot_change_section = client.patch(
        "/api/v1/me/profile",
        headers=student_headers,
        json={"section": "C"},
    )
    assert cannot_change_section.status_code == 422

    dashboard = client.get("/api/v1/admin/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["counts"]["departments"] == 1

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Professor, Student
from tests.conftest import create_user, login_headers


def _admin_headers(client: TestClient, db_session: Session) -> dict[str, str]:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin")
    return login_headers(client, "admin@university.edu", "Admin123!")


def test_department_program_has_eight_semesters_and_scoped_assignments(
    client: TestClient, db_session: Session
) -> None:
    headers = _admin_headers(client, db_session)
    created = client.post(
        "/api/v1/admin/departments",
        headers=headers,
        json={"name": "Software Engineering", "code": "SE"},
    )
    assert created.status_code == 201, created.text
    department_id = created.json()["id"]

    semesters = client.get(
        "/api/v1/admin/semesters",
        headers=headers,
        params={"department_id": department_id, "page_size": 100},
    )
    assert semesters.status_code == 200, semesters.text
    items = semesters.json()["items"]
    assert semesters.json()["total"] == 8
    assert sorted(item["number"] for item in items) == list(range(1, 9))
    assert all(item["department_id"] == department_id for item in items)

    semester_three = next(item for item in items if item["number"] == 3)
    blocked_delete = client.delete(
        f"/api/v1/admin/semesters/{semester_three['id']}", headers=headers
    )
    assert blocked_delete.status_code == 409

    professor_user = create_user(
        db_session,
        email="se-prof@university.edu",
        password="Professor123!",
        role="professor",
        full_name="Dr. SE",
        employee_id="SE-EMP-1",
        department_id=department_id,
    )
    professor = db_session.query(Professor).filter(Professor.user_id == professor_user.id).one()

    subject = client.post(
        "/api/v1/admin/subjects",
        headers=headers,
        json={
            "code": "SE301",
            "name": "Software Architecture",
            "credits": 3,
            "department_id": department_id,
            "course_type": "theoretical",
            "syllabus": "Architecture patterns and design.",
            "semester_ids": [semester_three["id"]],
            "eligible_professor_ids": [professor.id],
        },
    )
    assert subject.status_code == 201, subject.text
    assert subject.json()["syllabus"] == "Architecture patterns and design."
    subject_id = subject.json()["id"]

    assignment = client.put(
        f"/api/v1/admin/subjects/{subject_id}/assignments",
        headers=headers,
        json={
            "assignments": [
                {"semester_id": semester_three["id"], "professor_ids": [professor.id]}
            ]
        },
    )
    assert assignment.status_code == 200, assignment.text
    semester_assignment = next(
        item for item in assignment.json() if item["semester_id"] == semester_three["id"]
    )
    assert [teacher["id"] for teacher in semester_assignment["teachers"]] == [professor.id]

    other_department = client.post(
        "/api/v1/admin/departments",
        headers=headers,
        json={"name": "Mechanical Engineering", "code": "ME"},
    )
    assert other_department.status_code == 201, other_department.text
    other_subject = client.post(
        "/api/v1/admin/subjects",
        headers=headers,
        json={
            "code": "ME301",
            "name": "Thermodynamics",
            "credits": 3,
            "department_id": other_department.json()["id"],
            "course_type": "theoretical",
        },
    )
    assert other_subject.status_code == 201, other_subject.text

    student_user = create_user(
        db_session,
        email="se-student@university.edu",
        password="Student123!",
        role="student",
        full_name="SE Student",
        university_id="SE-STU-1",
        department_id=department_id,
    )
    student = db_session.query(Student).filter(Student.user_id == student_user.id).one()
    student.year_level = 3
    db_session.commit()

    student_headers = login_headers(client, "se-student@university.edu", "Student123!")
    program = client.get("/api/v1/student/program", headers=student_headers)
    assert program.status_code == 200, program.text
    payload = program.json()
    assert payload["department_id"] == department_id
    assert payload["current_semester"] == 3
    assert payload["semester"]["number"] == 3
    codes = {item["code"] for item in payload["subjects"]}
    assert codes == {"SE301"}
    se_subject = payload["subjects"][0]
    assert se_subject["syllabus"] == "Architecture patterns and design."
    assert [teacher["id"] for teacher in se_subject["teachers"]] == [professor.id]

    semester_students = client.get(
        "/api/v1/admin/students",
        headers=headers,
        params={"department_id": department_id, "semester_number": 3},
    )
    assert semester_students.status_code == 200, semester_students.text
    assert semester_students.json()["total"] == 1
    assert semester_students.json()["items"][0]["id"] == student.id

    other_semester_students = client.get(
        "/api/v1/admin/students",
        headers=headers,
        params={"department_id": department_id, "semester_number": 4},
    )
    assert other_semester_students.status_code == 200, other_semester_students.text
    assert other_semester_students.json()["total"] == 0

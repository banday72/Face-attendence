from __future__ import annotations

from typing import cast

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Class_, Student
from app.services.grade_service import components_for_credits
from tests.conftest import create_academic_data, login_headers


def test_credit_component_weights() -> None:
    three = components_for_credits(3)
    assert [item.key for item in three if item.key.startswith("assignment_")] == [
        "assignment_1",
        "assignment_2",
        "assignment_3",
        "assignment_4",
    ]
    assert sum(item.max_marks for item in three) == 100

    two = components_for_credits(2)
    assert [item.key for item in two if item.key.startswith("assignment_")] == [
        "assignment_1",
        "assignment_2",
        "assignment_3",
    ]
    assert sum(item.max_marks for item in two) == 100

    one = components_for_credits(1)
    assert [item.key for item in one if item.key.startswith("lab_report_")] == [
        "lab_report_1",
        "lab_report_2",
        "lab_report_3",
        "lab_report_4",
        "lab_report_5",
        "lab_report_6",
    ]
    assert sum(item.max_marks for item in one) == 100


def test_professor_gradebook_has_four_assignments_and_saves_them(
    client: TestClient, db_session: Session
) -> None:
    data = create_academic_data(db_session)
    class_id = cast(Class_, data["class"]).id
    student_id = cast(Student, data["enrolled"]).id
    headers = login_headers(client, "prof@university.edu", "Professor123!")

    response = client.get(f"/api/v1/professor/classes/{class_id}/grades", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["key"] for item in body["components"] if item["key"].startswith("assignment_")] == [
        "assignment_1",
        "assignment_2",
        "assignment_3",
        "assignment_4",
    ]
    assert body["components"][-1]["key"] == "final_term"
    assert sum(item["max_marks"] for item in body["components"]) == 100

    response = client.put(
        f"/api/v1/professor/classes/{class_id}/grades",
        headers=headers,
        json={"rows": [{"student_id": student_id, "assignment_4": 3}]},
    )
    assert response.status_code == 200, response.text
    row = next(item for item in response.json()["rows"] if item["student_id"] == student_id)
    assert row["assignment_4"] == 3
    assert row["total_obtained"] == 3
    assert row["total_max"] == 100


def test_student_can_read_own_grades(client: TestClient, db_session: Session) -> None:
    data = create_academic_data(db_session)
    class_id = cast(Class_, data["class"]).id
    student_id = cast(Student, data["enrolled"]).id

    professor_headers = login_headers(client, "prof@university.edu", "Professor123!")
    response = client.put(
        f"/api/v1/professor/classes/{class_id}/grades",
        headers=professor_headers,
        json={"rows": [{"student_id": student_id, "midterm": 25, "final_term": 35}]},
    )
    assert response.status_code == 200, response.text

    student_headers = login_headers(client, "enrolled@university.edu", "Student123!")
    response = client.get("/api/v1/student/grades/me", headers=student_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["class_id"] == class_id
    assert item["course_code"] == "CS101"
    assert item["row"] is not None
    assert item["row"]["midterm"] == 25
    assert item["row"]["final_term"] == 35
    assert item["row"]["total_obtained"] == 60

    other_headers = login_headers(client, "other@university.edu", "Student123!")
    response = client.get("/api/v1/student/grades/me", headers=other_headers)
    assert response.status_code == 200, response.text
    assert response.json()["items"] == []

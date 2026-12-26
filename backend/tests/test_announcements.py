from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Announcement
from tests.conftest import create_user, login_headers


def test_admin_can_publish_and_delete_announcement_for_all_roles(
    client: TestClient, db_session: Session
) -> None:
    admin = create_user(db_session, email="ann.admin@university.edu", password="Admin123!", role="admin")
    student = create_user(db_session, email="ann.student@university.edu", password="Student123!", role="student")
    professor = create_user(
        db_session, email="ann.prof@university.edu", password="Professor123!", role="professor"
    )
    db_session.commit()
    admin_headers = login_headers(client, admin.email, "Admin123!")
    student_headers = login_headers(client, student.email, "Student123!")
    professor_headers = login_headers(client, professor.email, "Professor123!")

    created = client.post(
        "/api/v1/admin/announcements",
        headers=admin_headers,
        json={"title": "Exam schedule", "message": "Exams start Monday", "severity": "warning"},
    )
    assert created.status_code == 201, created.text
    announcement_id = created.json()["id"]

    for headers in (admin_headers, student_headers, professor_headers):
        listed = client.get("/api/v1/announcements", headers=headers)
        assert listed.status_code == 200, listed.text
        items = listed.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == announcement_id
        assert items[0]["title"] == "Exam schedule"
        assert items[0]["message"] == "Exams start Monday"
        assert items[0]["severity"] == "warning"
        assert items[0]["target_role"] == "all"

    assert db_session.get(Announcement, announcement_id) is not None

    deleted = client.delete(f"/api/v1/admin/announcements/{announcement_id}", headers=admin_headers)
    assert deleted.status_code == 204, deleted.text
    assert db_session.get(Announcement, announcement_id) is None
    assert client.get("/api/v1/announcements", headers=student_headers).json()["items"] == []


def test_non_admin_cannot_manage_announcements(client: TestClient, db_session: Session) -> None:
    student = create_user(db_session, email="ann2.student@university.edu", password="Student123!", role="student")
    db_session.commit()
    headers = login_headers(client, student.email, "Student123!")

    assert client.get("/api/v1/admin/announcements", headers=headers).status_code == 403
    assert (
        client.post(
            "/api/v1/admin/announcements",
            headers=headers,
            json={"title": "Nope", "message": "Blocked"},
        ).status_code
        == 403
    )
    assert client.delete("/api/v1/admin/announcements/any-id", headers=headers).status_code == 403
    assert client.get("/api/v1/announcements").status_code == 401


def test_announcement_validation(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="ann3.admin@university.edu", password="Admin123!", role="admin")
    db_session.commit()
    headers = login_headers(client, admin.email, "Admin123!")

    assert (
        client.post(
            "/api/v1/admin/announcements",
            headers=headers,
            json={"title": "", "message": "Body", "severity": "info"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/admin/announcements",
            headers=headers,
            json={"title": "Title", "message": "Body", "severity": "critical"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/admin/announcements",
            headers=headers,
            json={"title": "Title", "message": "Body", "target_role": "everyone"},
        ).status_code
        == 422
    )
    assert (
        client.delete("/api/v1/admin/announcements/missing", headers=headers).status_code == 404
    )


def test_announcements_filtered_by_target_role(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="ann4.admin@university.edu", password="Admin123!", role="admin")
    student = create_user(db_session, email="ann4.student@university.edu", password="Student123!", role="student")
    professor = create_user(
        db_session, email="ann4.prof@university.edu", password="Professor123!", role="professor"
    )
    db_session.commit()
    admin_headers = login_headers(client, admin.email, "Admin123!")
    student_headers = login_headers(client, student.email, "Student123!")
    professor_headers = login_headers(client, professor.email, "Professor123!")

    for title, target in (
        ("For students", "student"),
        ("For professors", "professor"),
        ("For admins", "admin"),
        ("For everyone", "all"),
    ):
        response = client.post(
            "/api/v1/admin/announcements",
            headers=admin_headers,
            json={"title": title, "message": title, "target_role": target},
        )
        assert response.status_code == 201, response.text
        assert response.json()["target_role"] == target

    def titles(headers: dict[str, str]) -> set[str]:
        response = client.get("/api/v1/announcements", headers=headers)
        assert response.status_code == 200, response.text
        return {item["title"] for item in response.json()["items"]}

    assert titles(student_headers) == {"For students", "For everyone"}
    assert titles(professor_headers) == {"For professors", "For everyone"}
    assert titles(admin_headers) == {"For admins", "For everyone"}
    assert len(client.get("/api/v1/admin/announcements", headers=admin_headers).json()["items"]) == 4

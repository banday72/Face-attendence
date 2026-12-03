from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bootstrap_admin import bootstrap_admin
from app.core.config import (
    DEFAULT_FACE_ENCRYPTION_KEY,
    DEFAULT_JWT_SECRET,
    Settings,
    settings,
)
from app.core.security import hash_token
from app.models import Department, Professor, RefreshToken, Student, User
from app.seed import _get_or_create_user, disable_demo_accounts
from app.utils.uuid import new_uuid, utcnow
from tests.conftest import (
    create_user,
    login_headers,
)


def test_public_health_and_auth_flow(client: TestClient, db_session: Session) -> None:
    assert client.get("/api/v1/health").json()["status"] == "ok"

    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.student@university.edu",
            "password": "Student123!",
            "full_name": "New Student",
            "university_id": "STU-NEW",
            "program": "BSc CS",
            "year_level": 1,
        },
    )
    assert registration.status_code == 201, registration.text
    assert registration.json()["role"] == "student"

    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.student@university.edu",
            "password": "Student123!",
            "full_name": "New Student",
            "university_id": "STU-OTHER",
        },
    )
    assert duplicate.status_code == 409

    bad_login = client.post(
        "/api/v1/auth/login", json={"email": "new.student@university.edu", "password": "Wrong123!"}
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "unauthenticated"

    login = client.post(
        "/api/v1/auth/login", json={"email": "new.student@university.edu", "password": "Student123!"}
    )
    assert login.status_code == 200
    assert "refresh_token" not in login.json()
    assert "refresh_token" in login.cookies
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "new.student@university.edu"
    assert me.json()["university_id"] == "STU-NEW"


def test_successful_logins_are_audited_for_all_roles(
    client: TestClient, db_session: Session
) -> None:
    users = [
        create_user(
            db_session,
            email=f"{role}.login@university.edu",
            password="Login123!",
            role=role,
            full_name=f"{role.title()} Login",
        )
        for role in ("admin", "professor", "student")
    ]
    admin_headers: dict[str, str] = {}
    for user in users:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "Login123!"},
        )
        assert response.status_code == 200, response.text
        if user.role == "admin":
            admin_headers = {
                "Authorization": f"Bearer {response.json()['access_token']}"
            }

    logs = client.get(
        "/api/v1/admin/audit-logs",
        headers=admin_headers,
        params={"action": "auth.login"},
    )
    assert logs.status_code == 200, logs.text
    events = {item["actor_user_id"]: item for item in logs.json()["items"]}
    for user in users:
        event = events[user.id]
        assert event["action"] == "auth.login"
        assert event["entity_type"] == "user"
        assert event["entity_id"] == user.id
        assert event["actor"]["full_name"] == user.full_name
        assert event["after_json"]["role"] == user.role


def test_change_password_revokes_sessions_and_requires_current(
    client: TestClient, db_session: Session
) -> None:
    email = "change.password@university.edu"
    create_user(db_session, email=email, password="Admin123!", role="admin", full_name="Admin")
    headers = login_headers(client, email, "Admin123!")

    wrong = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "Wrong123!", "new_password": "Admin456!"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "unauthenticated"

    same = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "Admin123!", "new_password": "Admin123!"},
    )
    assert same.status_code == 422

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "Admin123!", "new_password": "Admin456!"},
    )
    assert changed.status_code == 204, changed.text
    assert "refresh_token" not in changed.cookies

    remaining = db_session.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == db_session.scalars(
                select(User.id).where(User.email == email)
            ).one(),
            RefreshToken.revoked_at.is_(None),
        )
    ).all()
    assert remaining == []

    old_login = client.post("/api/v1/auth/login", json={"email": email, "password": "Admin123!"})
    assert old_login.status_code == 401
    new_login = client.post("/api/v1/auth/login", json={"email": email, "password": "Admin456!"})
    assert new_login.status_code == 200


def test_change_password_rejects_weak_new_password(
    client: TestClient, db_session: Session
) -> None:
    email = "weak.password@university.edu"
    create_user(db_session, email=email, password="Admin123!", role="admin", full_name="Admin")
    headers = login_headers(client, email, "Admin123!")

    response = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "Admin123!", "new_password": "weak"},
    )
    assert response.status_code == 422


def test_public_demo_accounts_are_blocked_when_deployed(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = "admin@university.edu"
    user = create_user(db_session, email=email, password="Admin123!", role="admin", full_name="Admin")
    headers = login_headers(client, email, "Admin123!")
    monkeypatch.setattr(settings, "environment", "production")

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "Admin123!"})
    assert login.status_code == 403
    assert login.json()["error"]["code"] == "forbidden"

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 401
    assert me.json()["error"]["code"] == "unauthenticated"

    refresh = client.post("/api/v1/auth/refresh")
    assert refresh.status_code == 401
    assert "refresh_token" not in refresh.cookies

    active_tokens = db_session.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
        )
    ).all()
    assert active_tokens == []


def test_regular_accounts_still_login_when_demo_accounts_are_blocked(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = "real.admin@university.edu"
    create_user(db_session, email=email, password="RealAdmin123!", role="admin", full_name="Real Admin")
    monkeypatch.setattr(settings, "environment", "production")

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "RealAdmin123!"})
    assert login.status_code == 200, login.text


def test_demo_account_helpers_deactivate_when_deployed(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    email = "student@university.edu"
    user = _get_or_create_user(
        db_session, email=email, password="Student123!", full_name="Demo Student", role="student"
    )
    assert user.is_active is False

    user.is_active = True
    db_session.commit()
    assert disable_demo_accounts(db_session) == 1
    db_session.commit()
    db_session.refresh(user)
    assert user.is_active is False


def test_bootstrap_admin_must_change_temporary_password(
    client: TestClient, db_session: Session
) -> None:
    email = "bootstrap.admin@university.edu"
    user, temporary_password = bootstrap_admin(
        db_session, email=email, full_name="Bootstrap Admin"
    )
    db_session.commit()
    assert user.must_change_password is True

    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": temporary_password}
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    blocked = client.get("/api/v1/auth/me", headers=headers)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "password_change_required"

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": temporary_password,
            "new_password": "PermanentAdmin123!",
        },
    )
    assert changed.status_code == 204, changed.text
    db_session.refresh(user)
    assert user.must_change_password is False

    allowed = client.get("/api/v1/auth/me", headers=headers)
    assert allowed.status_code == 200, allowed.text


def test_role_guards_on_admin_endpoints(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="guard.student@university.edu", password="Student123!", role="student")
    student_headers = login_headers(client, "guard.student@university.edu", "Student123!")

    denied = client.get("/api/v1/admin/departments", headers=student_headers)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "forbidden"

    create_user(db_session, email="guard.admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    admin_headers = login_headers(client, "guard.admin@university.edu", "Admin123!")
    allowed = client.get("/api/v1/admin/departments", headers=admin_headers)
    assert allowed.status_code == 200
    assert allowed.json()["page"] == 1
    assert "items" in allowed.json()

    unauthenticated = client.get("/api/v1/admin/dashboard")
    assert unauthenticated.status_code == 401


def test_refresh_replay_revokes_user_tokens(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="refresh@university.edu", password="Student123!", role="student", university_id="REF-1")
    login = client.post("/api/v1/auth/login", json={"email": "refresh@university.edu", "password": "Student123!"})
    assert login.status_code == 200
    old_cookie = login.cookies.get("refresh_token")
    assert old_cookie

    first_refresh = client.post("/api/v1/auth/refresh")
    assert first_refresh.status_code == 200
    assert "refresh_token" not in first_refresh.json()
    new_cookie = first_refresh.cookies.get("refresh_token")
    assert new_cookie and new_cookie != old_cookie

    client.cookies.set("refresh_token", old_cookie, path="/api/v1/auth")
    replay = client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401

    client.cookies.set("refresh_token", new_cookie, path="/api/v1/auth")
    after_replay = client.post("/api/v1/auth/refresh")
    assert after_replay.status_code == 401

    tokens = db_session.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_(None))).all()
    assert tokens == []


def test_refresh_rotation_is_atomic_under_race(client: TestClient, db_session: Session) -> None:
    user = create_user(
        db_session, email="race@university.edu", password="Student123!", role="student", university_id="RACE-1"
    )
    login = client.post("/api/v1/auth/login", json={"email": "race@university.edu", "password": "Student123!"})
    assert login.status_code == 200
    token = login.cookies.get("refresh_token")
    assert token
    token_hash = hash_token(token)

    first = db_session.execute(
        RefreshToken.__table__.update()
        .where(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    assert first.rowcount == 1
    db_session.commit()

    client.cookies.set("refresh_token", token, path="/api/v1/auth")
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 401

    active = db_session.scalars(
        select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
    ).all()
    assert active == []


def test_academic_endpoints_require_authentication(client: TestClient) -> None:
    for path in ["/api/v1/departments", "/api/v1/courses", "/api/v1/classrooms"]:
        response = client.get(path)
        assert response.status_code == 401


def test_secret_validation_allows_dev_defaults_only_with_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("FACE_ENCRYPTION_KEY", raising=False)
    with pytest.raises(ValueError):
        Settings(environment="development", allow_dev_secrets=False, _env_file=None)
    allowed = Settings(environment="development", allow_dev_secrets=True, _env_file=None)
    assert allowed.allow_dev_secrets is True
    with pytest.raises(ValueError):
        Settings(
            environment="staging",
            allow_dev_secrets=True,
            jwt_secret=DEFAULT_JWT_SECRET,
            face_encryption_key=DEFAULT_FACE_ENCRYPTION_KEY,
            _env_file=None,
        )


def test_password_validation_utf8_bytes_and_user_update_noop(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="admin@university.edu", password="Admin123!", role="admin", full_name="Admin")
    admin_headers = login_headers(client, "admin@university.edu", "Admin123!")
    create_user(db_session, email="target@university.edu", password="Student123!", role="student", university_id="TGT-1")
    user = db_session.scalar(select(User).where(User.email == "target@university.edu"))
    assert user is not None

    too_long = "A" * 69 + "a1😀"
    assert len(too_long.encode("utf-8")) > 72
    bad = client.post(
        "/api/v1/auth/register",
        json={
            "email": "bytes@university.edu",
            "password": too_long,
            "full_name": "Bytes User",
            "university_id": "STU-BYTES",
        },
    )
    assert bad.status_code == 422

    before = user.hashed_password
    updated = client.patch(f"/api/v1/admin/users/{user.id}", headers=admin_headers, json={"password": None, "full_name": "Target Name"})
    assert updated.status_code == 200
    db_session.refresh(user)
    assert user.hashed_password == before
    assert user.full_name == "Target Name"


def test_audit_ip_uses_proxy_header_only_for_trusted_proxy(client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    create_user(db_session, email="adminip@university.edu", password="Admin123!", role="admin", full_name="Admin")
    headers = login_headers(client, "adminip@university.edu", "Admin123!")

    monkeypatch.setattr("app.core.config.settings.trusted_proxy_ip_set", set(), raising=False)
    dept = client.post(
        "/api/v1/admin/departments",
        headers={**headers, "x-forwarded-for": "203.0.113.9"},
        json={"name": "IP Dept", "code": "IPD"},
    )
    assert dept.status_code == 201
    db_session.expire_all()
    from app.models import AuditLog

    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "department.create").order_by(AuditLog.created_at.desc()))
    assert log is not None
    assert log.ip_address != "203.0.113.9"

    monkeypatch.setattr("app.core.config.settings.trusted_proxy_ip_set", {"testclient"}, raising=False)
    dept2 = client.post(
        "/api/v1/admin/departments",
        headers={**headers, "x-forwarded-for": "203.0.113.10"},
        json={"name": "IP Dept2", "code": "IPD2"},
    )
    assert dept2.status_code == 201
    db_session.expire_all()
    log2 = db_session.scalar(select(AuditLog).where(AuditLog.action == "department.create", AuditLog.entity_id == dept2.json()["id"]))
    assert log2 is not None
    assert log2.ip_address == "203.0.113.10"


def test_shared_registration_link_creates_independent_students(client, db_session) -> None:
    department = Department(
        id=new_uuid(),
        name="Computer Science",
        code="CS",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db_session.add(department)
    db_session.commit()

    options = client.get("/api/v1/auth/registration-options")
    assert options.status_code == 200
    assert any(item["id"] == department.id for item in options.json()["departments"])

    emails = ["student.one@university.edu", "student.two@university.edu"]
    university_ids = ["STU-SHARED-1", "STU-SHARED-2"]
    for email, university_id in zip(emails, university_ids):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "Student123!",
                "full_name": email.split("@")[0].replace(".", " ").title(),
                "university_id": university_id,
                "department_id": department.id,
                "program": "BSc CS",
                "year_level": 1,
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["role"] == "student"

    users = db_session.scalars(select(User).where(User.email.in_(emails))).all()
    students = db_session.scalars(select(Student).where(Student.university_id.in_(university_ids))).all()
    assert len(users) == 2
    assert len(students) == 2
    assert {student.user_id for student in students} == {user.id for user in users}
    assert all(student.department_id == department.id for student in students)


def test_shared_professor_registration_link_creates_independent_professors(client, db_session) -> None:
    department = Department(
        id=new_uuid(),
        name="Mathematics",
        code="MATH",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db_session.add(department)
    db_session.commit()

    emails = ["professor.one@university.edu", "professor.two@university.edu"]
    employee_ids = ["EMP-SHARED-1", "EMP-SHARED-2"]
    for email, employee_id in zip(emails, employee_ids):
        response = client.post(
            "/api/v1/auth/register-professor",
            json={
                "email": email,
                "password": "Professor123!",
                "full_name": email.split("@")[0].replace(".", " ").title(),
                "employee_id": employee_id,
                "department_id": department.id,
                "title": "Assistant Professor",
                "office": "Block A, Room 204",
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["role"] == "professor"

    users = db_session.scalars(select(User).where(User.email.in_(emails))).all()
    professors = db_session.scalars(select(Professor).where(Professor.employee_id.in_(employee_ids))).all()
    assert len(users) == 2
    assert len(professors) == 2
    assert {professor.user_id for professor in professors} == {user.id for user in users}
    assert all(professor.department_id == department.id for professor in professors)
    assert all(professor.title == "Assistant Professor" for professor in professors)

    duplicate = client.post(
        "/api/v1/auth/register-professor",
        json={
            "email": "professor.three@university.edu",
            "password": "Professor123!",
            "full_name": "Professor Three",
            "employee_id": employee_ids[0],
        },
    )
    assert duplicate.status_code == 409

    login = client.post(
        "/api/v1/auth/login",
        json={"email": emails[0], "password": "Professor123!"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "professor"

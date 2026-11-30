from __future__ import annotations

import argparse
import secrets
import string

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import is_demo_account_email
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import RefreshToken, User
from app.schemas.auth import validate_password
from app.utils.uuid import new_uuid, utcnow


def generate_temporary_password() -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(18))
        try:
            return validate_password(password)
        except ValueError:
            continue


def bootstrap_admin(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str | None = None,
    reset: bool = False,
) -> tuple[User, str]:
    normalized = email.strip().lower()
    if is_demo_account_email(normalized):
        raise ValueError("public demo accounts cannot be bootstrapped")
    temporary_password = password or generate_temporary_password()
    validate_password(temporary_password)

    user = db.scalar(select(User).where(User.email == normalized))
    if user is not None and user.role != "admin":
        raise ValueError("an account with this email already exists and is not an admin")
    if user is not None and not reset:
        raise ValueError("admin already exists; pass --reset to rotate its password")

    now = utcnow()
    if user is None:
        user = User(
            id=new_uuid(),
            email=normalized,
            hashed_password=hash_password(temporary_password),
            full_name=full_name,
            role="admin",
            is_active=True,
            must_change_password=True,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
    else:
        user.hashed_password = hash_password(temporary_password)
        user.full_name = full_name
        user.role = "admin"
        user.is_active = True
        user.must_change_password = True
        user.updated_at = now
    db.flush()

    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return user, temporary_password


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Create or rotate a bootstrap admin account")
    parser.add_argument("--email", required=True, help="new admin email")
    parser.add_argument("--full-name", default="Bootstrap Administrator", help="admin display name")
    parser.add_argument("--password", help="temporary password; generated when omitted")
    parser.add_argument("--reset", action="store_true", help="rotate an existing admin password")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        user, temporary_password = bootstrap_admin(
            db,
            email=args.email,
            full_name=args.full_name,
            password=args.password,
            reset=args.reset,
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        raise SystemExit(str(exc)) from exc
    finally:
        db.close()

    print("Bootstrap admin ready")
    print(f"Email: {user.email}")
    print(f"Temporary password: {temporary_password}")
    print("Sign in and change the password before using the admin panel.")


if __name__ == "__main__":
    main()

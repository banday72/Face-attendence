from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import or_

from app.core.audit import write_audit_log
from app.core.deps import CurrentUser, DB_Dependency, get_current_user, require_admin
from app.core.errors import AppError
from app.models import Announcement
from app.schemas.admin import (
    AnnouncementCreate,
    AnnouncementOut,
    AnnouncementsOut,
)
from app.utils.uuid import new_uuid, utcnow

router = APIRouter(
    prefix="/announcements",
    tags=["announcements"],
    dependencies=[Depends(get_current_user)],
)
admin_router = APIRouter(
    prefix="/admin/announcements",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def _announcements_out(items: list[Announcement]) -> AnnouncementsOut:
    return AnnouncementsOut(items=[AnnouncementOut.model_validate(item) for item in items])


@router.get("", response_model=AnnouncementsOut)
def list_announcements(db: DB_Dependency, user: CurrentUser) -> AnnouncementsOut:
    items = (
        db.query(Announcement)
        .filter(or_(Announcement.target_role == "all", Announcement.target_role == user.role))
        .order_by(Announcement.created_at.desc())
        .all()
    )
    return _announcements_out(items)


@admin_router.get("", response_model=AnnouncementsOut)
def admin_list_announcements(db: DB_Dependency) -> AnnouncementsOut:
    items = db.query(Announcement).order_by(Announcement.created_at.desc()).all()
    return _announcements_out(items)


@admin_router.post("", response_model=AnnouncementOut, status_code=201)
def create_announcement(
    payload: AnnouncementCreate,
    db: DB_Dependency,
    actor: CurrentUser,
    request: Request,
) -> AnnouncementOut:
    announcement = Announcement(
        id=new_uuid(),
        title=payload.title,
        message=payload.message,
        severity=payload.severity,
        target_role=payload.target_role,
        created_by_user_id=actor.id,
        created_at=utcnow(),
    )
    db.add(announcement)
    write_audit_log(
        db,
        action="announcement.create",
        entity_type="announcement",
        entity_id=announcement.id,
        actor=actor,
        after={
            "title": announcement.title,
            "message": announcement.message,
            "severity": announcement.severity,
            "target_role": announcement.target_role,
        },
        request=request,
    )
    db.commit()
    db.refresh(announcement)
    return AnnouncementOut.model_validate(announcement)


@admin_router.delete("/{announcement_id}", status_code=204)
def delete_announcement(
    announcement_id: str,
    db: DB_Dependency,
    actor: CurrentUser,
    request: Request,
) -> Response:
    announcement = db.get(Announcement, announcement_id)
    if announcement is None:
        raise AppError(404, "not_found", "Announcement not found")
    before = {
        "title": announcement.title,
        "message": announcement.message,
        "severity": announcement.severity,
        "target_role": announcement.target_role,
    }
    db.delete(announcement)
    write_audit_log(
        db,
        action="announcement.delete",
        entity_type="announcement",
        entity_id=announcement_id,
        actor=actor,
        before=before,
        request=request,
    )
    db.commit()
    return Response(status_code=204)

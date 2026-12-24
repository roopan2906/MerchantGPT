"""In-app notification service (notification_events table)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NotificationEvent


def notify(
    db: Session,
    title: str,
    body: str | None = None,
    *,
    level: str = "info",
    session_id: str | None = None,
    commit: bool = False,
) -> NotificationEvent:
    event = NotificationEvent(title=title[:255], body=body, level=level, session_id=session_id)
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)
    return event


def list_notifications(db: Session, session_id: str | None = None, unread_only: bool = False, limit: int = 50) -> list[NotificationEvent]:
    stmt = select(NotificationEvent).order_by(NotificationEvent.created_at.desc()).limit(limit)
    if session_id:
        stmt = stmt.where(NotificationEvent.session_id == session_id)
    if unread_only:
        stmt = stmt.where(NotificationEvent.read.is_(False))
    return list(db.scalars(stmt))


def mark_read(db: Session, notification_id: int) -> bool:
    event = db.get(NotificationEvent, notification_id)
    if not event:
        return False
    event.read = True
    db.commit()
    return True


def unread_count(db: Session, session_id: str | None = None) -> int:
    stmt = select(NotificationEvent).where(NotificationEvent.read.is_(False))
    if session_id:
        stmt = stmt.where(NotificationEvent.session_id == session_id)
    return len(list(db.scalars(stmt)))


def to_dict(event: NotificationEvent) -> dict:
    return {
        "id": event.id,
        "level": event.level,
        "title": event.title,
        "body": event.body,
        "read": event.read,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }

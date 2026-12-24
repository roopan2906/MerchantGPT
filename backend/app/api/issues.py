"""Issue Centre ('What Broke') endpoints — filtering, search, resolution."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.error_service import list_errors, record_error, set_resolution, to_dict

router = APIRouter(prefix="/api/issues", tags=["issues"])


class IssueResolveRequest(BaseModel):
    resolution_status: str = Field(pattern="^(open|in_review|resolved|dismissed)$")
    note: str | None = Field(default=None, max_length=1000)


class IssueCreateRequest(BaseModel):
    session_id: str | None = None
    category: str
    message: str
    technical: str | None = None
    agent: str | None = None


@router.get("")
def issues(
    db: Session = Depends(get_db),
    session_id: str | None = None,
    category: str | None = None,
    status: str | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    rows = list_errors(db, session_id=session_id, category=category, status=status,
                       search=search, limit=min(limit, 500), offset=offset)
    return {"issues": [to_dict(r) for r in rows], "count": len(rows)}


@router.post("", status_code=201)
def create_issue(body: IssueCreateRequest, db: Session = Depends(get_db)):
    """Client-side (browser/network) error reporting with safe payloads only."""
    event = record_error(db, category=body.category, message=body.message,
                         technical=body.technical, agent=body.agent or "client",
                         session_id=body.session_id, commit=True)
    return to_dict(event)


@router.patch("/{issue_id}/resolution")
def resolve(issue_id: int, body: IssueResolveRequest, db: Session = Depends(get_db)):
    ok = set_resolution(db, issue_id, body.resolution_status, body.note)
    if not ok:
        raise HTTPException(status_code=404, detail="Issue not found or invalid status.")
    return {"id": issue_id, "resolution_status": body.resolution_status}

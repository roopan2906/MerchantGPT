"""Report generation & download endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.database import get_db
from app.models import OnboardingReport
from app.schemas.api import ReportRequest
from app.services.report_service import generate_report
from app.utils.file_security import resolve_stored_path

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("/generate")
def create_report(body: ReportRequest, db: Session = Depends(get_db)):
    get_session_or_404(db, body.session_id)
    if body.include_sensitive and not body.confirm_detailed_export:
        raise HTTPException(status_code=400, detail=(
            "Detailed export includes sensitive values. Pass confirm_detailed_export=true "
            "to acknowledge authorised export."
        ))
    try:
        report, content = generate_report(db, body.session_id, fmt=body.format,
                                          include_sensitive=body.include_sensitive and body.confirm_detailed_export)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "report_id": report.id,
        "format": report.format,
        "size_bytes": len(content),
        "summary": report.summary,
        "download_url": f"/api/reports/{report.id}",
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }


@router.get("")
def list_reports(db: Session = Depends(get_db), session_id: str | None = None, limit: int = 50):
    stmt = select(OnboardingReport).order_by(OnboardingReport.created_at.desc()).limit(min(limit, 200))
    if session_id:
        stmt = stmt.where(OnboardingReport.session_id == session_id)
    rows = list(db.scalars(stmt))
    return {
        "reports": [
            {
                "id": r.id, "session_id": r.session_id, "format": r.format,
                "summary": r.summary, "created_at": r.created_at.isoformat() if r.created_at else None,
                "download_url": f"/api/reports/{r.id}",
            }
            for r in rows
        ]
    }


@router.get("/{report_id}")
def download_report(report_id: str, db: Session = Depends(get_db)):
    report = db.get(OnboardingReport, report_id)
    if report is None or not report.path:
        raise HTTPException(status_code=404, detail="Report not found.")
    from app.config import get_settings

    path = get_settings().reports_dir / report.path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Report file missing.")
    media = {"json": "application/json", "txt": "text/plain", "pdf": "application/pdf"}.get(report.format, "application/octet-stream")
    return Response(
        content=path.read_bytes(),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{path.name}"'},
    )

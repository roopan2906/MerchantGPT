"""Onboarding report generator — JSON / TXT / PDF.

Sensitive values are masked by default. Detailed (unmasked) export requires an
explicit `include_sensitive=True` flag which the API only honours with an
explicit confirmation flag from the merchant.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AuditEvent,
    BusinessProfile,
    DocumentChecklistItem,
    DocumentNameMatch,
    DocumentValidation,
    MerchantFormData,
    OnboardingReport,
    SubmissionAttempt,
    UploadedDocument,
)
from app.services.readiness_service import compute_readiness
from app.utils.masking import sanitize_mapping


def build_summary(db: Session, session_id: str) -> dict:
    profile = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    checklist = list(db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session_id)))
    documents = list(db.scalars(select(UploadedDocument).where(UploadedDocument.session_id == session_id)))
    matches = list(db.scalars(select(DocumentNameMatch).where(DocumentNameMatch.session_id == session_id)))
    validations = list(db.scalars(select(DocumentValidation).where(DocumentValidation.session_id == session_id)))
    form = db.scalars(select(MerchantFormData).where(MerchantFormData.session_id == session_id)).first()
    submissions = list(db.scalars(select(SubmissionAttempt).where(SubmissionAttempt.session_id == session_id)))
    readiness = compute_readiness(db, session_id)
    audit_count = db.scalar(
        select(func.count()).select_from(AuditEvent).where(AuditEvent.session_id == session_id)
    ) or 0

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "test_mode": True,
        "business_profile": {
            "business_name": profile.business_name if profile else None,
            "legal_name": profile.legal_name if profile else None,
            "category": profile.category if profile else None,
            "entity_type": profile.entity_type if profile else None,
            "city": profile.city if profile else None,
            "state": profile.state if profile else None,
            "monthly_revenue": profile.monthly_revenue if profile else None,
            "annual_revenue": profile.annual_revenue if profile else None,
            "mcc_recommendation": profile.mcc_recommendation if profile else None,
            "gst_guidance": profile.gst_guidance if profile else None,
            "classification_confidence": profile.confidence if profile else None,
        },
        "document_checklist": [
            {
                "document": item.document_name,
                "status": item.status,
                "upload_status": item.upload_status,
                "reason": item.reason,
                "rule_source": item.rule_source,
                "rule_version": item.rule_version,
            }
            for item in checklist
        ],
        "documents_uploaded": len(documents),
        "extraction_results": [
            {
                "document_key": d.document_key,
                "status": d.status,
            }
            for d in documents
        ],
        "name_matches": [
            {
                "left": m.left_label,
                "right": m.right_label,
                "status": m.status,
                "score": m.score,
                "resolution": m.resolution_status,
            }
            for m in matches
        ],
        "validation_issues": [
            {
                "document_id": v.document_id,
                "rule": v.rule_key,
                "status": v.status,
                "severity": v.severity,
                "resolution": v.resolution_status,
            }
            for v in validations
        ],
        "merchant_form": {
            "status": form.status if form else "absent",
            "confirmed": bool(form and form.confirmed),
            "validation": (form.validation if form else {}) or {},
        },
        "readiness_score": readiness,
        "submissions": [
            {
                "id": s.id,
                "mode": s.mode,
                "status": s.status,
                "error_category": s.error_category,
                "simulated": s.simulated,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in submissions
        ],
        "audit_summary": {"events": audit_count},
        "disclaimer": (
            "TEST MODE report — no real payment-provider submission occurred. "
            "Sensitive values are masked by default."
        ),
    }
    return summary


def generate_report(
    db: Session,
    session_id: str,
    fmt: str = "json",
    include_sensitive: bool = False,
) -> tuple[OnboardingReport, bytes]:
    settings = get_settings()
    summary = build_summary(db, session_id)
    if include_sensitive:
        summary["export_mode"] = "detailed (sensitive values included — authorised export)"
    else:
        summary = sanitize_mapping(summary)
        summary["export_mode"] = "masked (default)"

    fmt = fmt.lower()
    if fmt == "json":
        content = json.dumps(summary, indent=2, ensure_ascii=False).encode("utf-8")
        filename = f"onboarding_report_{session_id[:8]}_{_ts()}.json"
    elif fmt == "txt":
        content = _render_txt(summary).encode("utf-8")
        filename = f"onboarding_report_{session_id[:8]}_{_ts()}.txt"
    elif fmt == "pdf":
        content = _render_pdf(summary)
        filename = f"onboarding_report_{session_id[:8]}_{_ts()}.pdf"
    else:
        raise ValueError(f"Unsupported report format: {fmt}")

    path = settings.reports_dir / filename
    path.write_bytes(content)

    report = OnboardingReport(
        id=__import__("uuid").uuid4().hex,
        session_id=session_id,
        format=fmt,
        path=filename,
        summary={"readiness": summary.get("readiness_score", {}).get("overall"), "export_mode": summary.get("export_mode")},
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report, content


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _render_txt(s: dict) -> str:
    lines: list[str] = []
    lines.append("=" * 70)
    lines.append("MERCHANTGPT ONBOARDING REPORT (TEST MODE)")
    lines.append("=" * 70)
    lines.append(f"Generated: {s['generated_at']}")
    lines.append(f"Session:   {s['session_id']}")
    lines.append("")
    bp = s["business_profile"]
    lines.append("-- BUSINESS PROFILE " + "-" * 48)
    for key in ("business_name", "legal_name", "category", "entity_type", "city", "state",
                "monthly_revenue", "annual_revenue"):
        lines.append(f"  {key:22}: {bp.get(key)}")
    mcc = bp.get("mcc_recommendation") or {}
    lines.append(f"  {'MCC recommendation':22}: {mcc.get('recommended')} ({mcc.get('description')})")
    gst = bp.get("gst_guidance") or {}
    lines.append(f"  {'GST guidance':22}: {gst.get('status')} — {gst.get('disclaimer', '')}")
    lines.append("")
    lines.append("-- DOCUMENT CHECKLIST " + "-" * 46)
    for item in s["document_checklist"]:
        lines.append(f"  [{item['upload_status']:>14}] {item['document']} ({item['status']})")
    lines.append("")
    lines.append("-- NAME MATCHES " + "-" * 52)
    for m in s["name_matches"] or [{"left": "-", "right": "-", "status": "none", "score": 0}]:
        lines.append(f"  {m['left']} ↔ {m['right']}: {m['status']} (score {m.get('score', 0)})")
    lines.append("")
    rs = s["readiness_score"]
    lines.append("-- READINESS " + "-" * 55)
    lines.append(f"  Overall: {rs['overall']}/100")
    for key, cat in rs["categories"].items():
        lines.append(f"  {key:24}: {cat['score']}")
    lines.append(f"  Next action: {rs['next_action']}")
    lines.append("")
    lines.append("-- SUBMISSIONS (TEST MODE) " + "-" * 40)
    for sub in s["submissions"] or []:
        lines.append(f"  {sub['created_at']} {sub['mode']} {sub['status']} {sub.get('error_category') or ''}")
    lines.append("")
    lines.append(f"Audit events: {s['audit_summary']['events']}")
    lines.append("")
    lines.append("DISCLAIMER: " + s["disclaimer"])
    return "\n".join(lines)


def _render_pdf(s: dict) -> bytes:
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="MerchantGPT Onboarding Report")
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph("MerchantGPT Onboarding Report", styles["Title"]))
    story.append(Paragraph("TEST MODE — simulated submission only", styles["Heading2"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"Session: {s['session_id']} &nbsp;&nbsp; Generated: {s['generated_at']}", styles["Normal"]))
    story.append(Spacer(1, 10))

    bp = s["business_profile"]
    rows = [
        ["Field", "Value"],
        ["Business name", str(bp.get("business_name"))],
        ["Category", str(bp.get("category"))],
        ["Entity type", str(bp.get("entity_type"))],
        ["Location", f"{bp.get('city')}, {bp.get('state')}"],
        ["MCC (recommended)", str((bp.get("mcc_recommendation") or {}).get("recommended"))],
    ]
    t = Table(rows, colWidths=[45 * mm, 115 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B2545")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.Color(0.93, 0.95, 0.98)]),
    ]))
    story.append(t)
    story.append(Spacer(1, 12))

    story.append(Paragraph("Document Checklist", styles["Heading2"]))
    doc_rows = [["Document", "Required?", "Upload status"]]
    for item in s["document_checklist"]:
        doc_rows.append([item["document"], item["status"], item["upload_status"]])
    if len(doc_rows) == 1:
        doc_rows.append(["(checklist not generated yet)", "-", "-"])
    t2 = Table(doc_rows, colWidths=[85 * mm, 35 * mm, 40 * mm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B2545")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    story.append(t2)
    story.append(Spacer(1, 12))

    rs = s["readiness_score"]
    story.append(Paragraph(f"Onboarding Readiness: {rs['overall']} / 100", styles["Heading2"]))
    story.append(Paragraph(f"Next action: {rs['next_action']}", styles["Normal"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"<b>Disclaimer:</b> {s['disclaimer']}", styles["Italic"]))

    doc.build(story)
    return buf.getvalue()

"""Document Intelligence page — extraction review, quality, tamper screening,
field confirmation."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def render() -> None:
    sid = st.session_state.get("sid")
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"🔍 Document Intelligence</div>",
        unsafe_allow_html=True,
    )
    design.muted(
        "OCR results, quality checks, integrity screening and merchant confirmation — "
        "one place. OCR is a reading aid, never proof of authenticity."
    )
    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        return

    # Collect processed documents from checklist
    try:
        checklist = api_client.get(f"/api/documents/checklist/{sid}",
                                   params={"language": st.session_state.get("language", "en")})
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    docs = [i for i in checklist.get("items", []) if i.get("document_id")]
    if not docs:
        design.empty_state(
            "No documents processed yet",
            "Upload documents in the Document Upload page, then process them to see "
            "extraction, quality and integrity results here.",
        )
        return

    doc_names = {i["document_id"]: f"{i['document_name']} ({i['upload_status'].replace('_', ' ')})"
                 for i in docs}
    selected = st.selectbox("Select a document", list(doc_names.values()),
                            key="intel_select")
    doc_id = next(k for k, v in doc_names.items() if v == selected)

    try:
        detail = api_client.get(f"/api/documents/{doc_id}", params={"session_id": sid})
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    doc = detail["document"]
    extraction = detail.get("extraction")
    quality = detail.get("quality")
    anomaly = detail.get("anomaly")

    # ---- status strip ----
    s1, s2, s3, s4 = st.columns(4)
    s1.markdown(f"**Status**<br/>{design.status_badge(doc['status'])}", unsafe_allow_html=True)
    if extraction:
        s2.markdown(
            f"**OCR**<br/>{design.status_badge('validated' if extraction['status'] == 'ok' else 'needs_review')}"
            f" <span class='mgpt-muted'>{extraction.get('engine')}</span>",
            unsafe_allow_html=True,
        )
        s3.metric("Confidence", f"{(extraction.get('confidence') or 0) * 100:.0f}%")
    if quality:
        s4.metric("Quality score", f"{quality.get('score', '—')}/100")

    st.markdown("")

    tab_ext, tab_qual, tab_anom, tab_match = st.tabs(
        ["🧾 Extraction", "📷 Quality", "🛡️ Integrity", "🧩 Name matching"]
    )

    with tab_ext:
        if not extraction:
            st.info("This document hasn't been processed yet.")
        else:
            st.markdown("**Extracted fields** (review & correct)")
            fields = dict(extraction.get("fields") or {})
            with st.form("confirm_fields"):
                edited = {}
                cols = st.columns(2)
                for idx, (key, value) in enumerate(fields.items()):
                    col = cols[idx % 2]
                    display = value if not isinstance(value, (dict, list)) else str(value)
                    edited[key] = col.text_input(key, value=str(display if display is not None else ""),
                                                 key=f"f_{doc_id}_{key}")
                cc1, cc2 = st.columns([3, 1])
                confirmed = cc1.checkbox("I have reviewed these details — they are correct",
                                         value=bool(extraction.get("confirmed")))
                if cc2.form_submit_button("💾 Confirm details", type="primary"):
                    cleaned = {k: v for k, v in edited.items()}
                    try:
                        api_client.post(f"/api/documents/{doc_id}/confirm",
                                        {"fields": cleaned, "confirmed": confirmed})
                        st.success("Confirmed ✓")
                        st.rerun()
                    except api_client.ApiError as exc:
                        st.error(exc.message)

            if extraction.get("errors"):
                st.markdown("**Validation errors**")
                friendly_map = {
                    "pan_format": "The PAN number doesn't match the standard format (5 letters, 4 digits, 1 letter).",
                    "ifsc_format": "The IFSC should be 11 characters: 4 bank letters + '0' + 6 branch characters.",
                    "gstin_format": "The GSTIN should be 15 characters with a valid structure.",
                    "ocr_failure": "We couldn't read this document automatically — enter the details manually or upload a clearer photo.",
                    "pan_missing": "No PAN number was found on the document.",
                }
                for err in extraction["errors"]:
                    st.error(f"`{err.get('code')}` — {err.get('detail')}")
                    hint = friendly_map.get(err.get("code", ""), "Please check the document and correct the entry.")
                    st.caption(f"💡 {hint}")
            if extraction.get("warnings"):
                st.markdown("**Warnings**")
                for w in extraction["warnings"]:
                    st.warning(f"`{w.get('code')}` — {w.get('detail')}")

            with st.expander("Raw OCR text (first 2000 chars)"):
                st.text(extraction.get("raw_text") or "(empty)")

            if extraction.get("engine", "").startswith("unavailable") or extraction.get("status") == "failed":
                st.info(
                    "⚙️ Automatic OCR isn't available on this server (Tesseract not installed). "
                    "Enter the details manually above — every field is validated deterministically "
                    "either way."
                )

    with tab_qual:
        if not quality:
            st.info("No quality analysis (PDF or not processed).")
        else:
            design.progress_bar(quality.get("score", 0), "Image legibility score")
            if quality.get("problems"):
                st.markdown("**Detected problems**")
                for p in quality["problems"]:
                    st.warning(p)
                st.markdown("**How to improve**")
                for i in quality.get("instructions", []):
                    st.success(i)
            else:
                st.success("No quality issues detected ✓")
            with st.expander("Metrics"):
                st.json(quality.get("metrics") or {})
            st.caption("ℹ️ This score reflects image legibility only — it is not proof of "
                       "document authenticity.")

    with tab_anom:
        if not anomaly:
            st.info("No screening result yet.")
        else:
            if anomaly["status"] == "no_issue":
                st.success("No obvious issue detected.")
            elif anomaly["status"] == "potential_anomaly":
                st.warning("Potential anomaly — please double-check this document.")
            else:
                st.error("Manual review required.")
            for ind in anomaly.get("indicators", []):
                st.markdown(f"- **{ind.get('code')}** ({ind.get('severity')}): {ind.get('detail')}")
            st.caption(f"ℹ️ {anomaly.get('disclaimer', '')}")

    with tab_match:
        matches = detail.get("name_matches") or []
        if not matches:
            st.info("No cross-document name comparisons yet — process at least two documents "
                    "that contain names (e.g. PAN + bank proof).")
        for m in matches:
            st.markdown(
                f'<div class="mgpt-card">'
                f'<div style="display:flex;justify-content:space-between;">'
                f'<b>{m["left_label"]} ↔ {m["right_label"]}</b>'
                f'{design.status_badge(m["status"])}</div>'
                f'<p class="mgpt-muted" style="margin:8px 0 0 0;">Score: {m.get("score", 0):.2f} · '
                f'Resolution: {m.get("resolution_status")}</p></div>',
                unsafe_allow_html=True,
            )

    # Document image preview
    st.markdown("")
    with st.expander("🖼️ View original document"):
        try:
            raw = api_client.download(f"/api/documents/{doc_id}/file", params={"session_id": sid})
            if doc["file_type"] == "pdf":
                st.download_button("Download PDF", raw, file_name=doc["filename"])
            else:
                st.image(raw, width=420)
        except api_client.ApiError as exc:
            st.warning(exc.message)

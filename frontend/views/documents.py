"""Document Upload page — interactive checklist, drag-drop, replacement."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def _load_checklist(sid: str, language: str) -> dict:
    return api_client.get(
        f"/api/documents/checklist/{sid}", params={"language": language, "regenerate": "false"}
    )


def render() -> None:
    sid = st.session_state.get("sid")
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"📤 Document Upload</div>",
        unsafe_allow_html=True,
    )
    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        return

    language = st.session_state.get("language", "en")

    try:
        data = _load_checklist(sid, language)
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    items = data.get("items", [])
    summary = data.get("summary", {})

    if not items:
        design.empty_state(
            "Checklist not generated yet",
            "Describe your business in the AI Chat — once your entity type is known, "
            "your personal document checklist appears here.",
        )
        if st.button("💬 Go to Chat"):
            st.session_state.page = "AI Chat"
            st.rerun()
        return

    # Progress header
    total = summary.get("required_total", 0)
    done = summary.get("required_done", 0)
    pct = (100.0 * done / total) if total else 0.0
    design.progress_bar(pct, f"Required documents: {done}/{total} uploaded")
    st.markdown("")

    # Group filters
    f1, f2 = st.columns([3, 1])
    show = f1.radio(
        "Filter",
        ["All", "Required", "Conditional", "Optional", "Pending", "Not needed"],
        horizontal=True,
        key="doc_filter",
    )
    if f2.button("🔄 Refresh checklist", width="stretch"):
        try:
            api_client.get(f"/api/documents/checklist/{sid}", params={"regenerate": "true"})
        except api_client.ApiError:
            pass
        st.rerun()

    status_filter = {
        "Required": "required", "Conditional": "conditional", "Optional": "optional",
        "Pending": "pending_confirmation", "Not needed": "not_needed",
    }.get(show)

    for item in items:
        if status_filter and item["status"] != status_filter:
            continue
        if item["status"] == "not_needed" and show == "All":
            continue  # keep the main list focused; shown under the filter

        with st.container():
            badge = design.status_badge(item["status"])
            upload_badge = design.status_badge(item["upload_status"])
            st.markdown(
                f'<div class="mgpt-card">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f'<h4 style="margin:0;color:{design.NAVY};">{item["document_name"]}</h4>'
                f"<div>{badge} {upload_badge}</div></div>"
                f'<p class="mgpt-muted" style="margin:8px 0 4px 0;">{item.get("reason") or ""}</p>'
                f'<p style="margin:0;font-size:0.86rem;">{item.get("explanation") or ""}</p>'
                f'<div class="mgpt-muted" style="margin-top:8px;">'
                f'Rule: <b>{item.get("rule_source") or "internal"}</b> · '
                f'Version: <b>{item.get("rule_version") or "—"}</b> · '
                f'Validation: <b>{", ".join(item.get("validation_requirements") or []) or "—"}</b>'
                f"</div></div>",
                unsafe_allow_html=True,
            )

            if item["status"] in {"not_needed"}:
                st.markdown("")
                continue

            up1, up2, up3 = st.columns([5, 3, 3])
            uploaded_file = up1.file_uploader(
                f"Upload {item['document_name']}",
                type=["png", "jpg", "jpeg", "webp", "pdf"],
                key=f"up_{item['document_key']}",
                label_visibility="collapsed",
                accept_multiple_files=False,
            )
            has_doc = bool(item.get("document_id"))
            process_btn = up2.button(
                "⚙️ Process", key=f"proc_{item['document_key']}",
                disabled=not has_doc,
                help="Run OCR, quality checks and validation" if has_doc else "Upload a file first",
                width="stretch",
            )
            if has_doc:
                up3.caption(f"📄 {item['upload_status'].replace('_', ' ')}")
                if up3.button("🗑️ Remove", key=f"del_{item['document_key']}", width="stretch"):
                    try:
                        api_client.delete(f"/api/documents/{item['document_id']}",
                                          params={"session_id": sid})
                        st.rerun()
                    except api_client.ApiError as exc:
                        st.error(exc.message)
            else:
                up3.caption("—")

            if uploaded_file is not None:
                if st.button(f"⬆️ Upload “{item['document_name']}”",
                             key=f"upload_btn_{item['document_key']}", type="primary"):
                    with st.spinner("Uploading securely…"):
                        try:
                            resp = api_client.post(
                                "/api/documents/upload",
                                data={"session_id": sid, "document_key": item["document_key"],
                                      "language": language},
                                files={"file": (uploaded_file.name, uploaded_file.getvalue(),
                                                uploaded_file.type or "application/octet-stream")},
                            )
                            st.session_state[f"last_upload_{item['document_key']}"] = resp["document_id"]
                            st.success("Uploaded ✓ — now click Process.")
                            st.rerun()
                        except api_client.ApiError as exc:
                            st.error(f"Upload failed: {exc.message}")

            doc_id = item.get("document_id") or st.session_state.get(f"last_upload_{item['document_key']}")
            if process_btn and doc_id:
                with st.spinner("Running document intelligence pipeline…"):
                    try:
                        result = api_client.post(f"/api/documents/{doc_id}/process", {"language": language})
                        st.session_state[f"last_result_{item['document_key']}"] = result
                        st.rerun()
                    except api_client.ApiError as exc:
                        st.error(f"Processing failed: {exc.message}")

            last_result = st.session_state.get(f"last_result_{item['document_key']}")
            if last_result and last_result.get("document_id") == doc_id:
                with st.expander("📊 Processing result — view details"):
                    r1, r2, r3 = st.columns(3)
                    r1.metric("Status", last_result["status"].replace("_", " ").title())
                    r2.metric("OCR confidence", f"{(last_result.get('confidence') or 0) * 100:.0f}%")
                    q = last_result.get("quality") or {}
                    r3.metric("Image quality", f"{q.get('score', '—')}/100")
                    if last_result.get("ocr_error"):
                        st.warning(f"OCR: {last_result['ocr_error']}")
                        st.caption("Tip: you can confirm the extracted details manually below, "
                                   "or install Tesseract for automatic extraction.")
                    if q.get("problems"):
                        st.info("📷 " + " ".join(q.get("problems", [])) +
                                " → " + " ".join(q.get("instructions", [])))
                    anomaly = last_result.get("anomaly") or {}
                    if anomaly.get("status") != "no_issue":
                        st.warning(f"🛡️ Screening: {anomaly.get('status')} — "
                                   f"{', '.join(i.get('detail', '') for i in anomaly.get('indicators', []))}")
                        st.caption(anomaly.get("disclaimer", ""))
                    if last_result.get("fields"):
                        st.json(last_result["fields"])

        st.markdown("")

    # Notifications about completion
    if pct >= 100 and total:
        st.balloons()
        st.success("All required documents are in! Head to Review & Submit.")
        if st.button("➡️ Go to Review & Submit"):
            st.session_state.page = "Review & Submit"
            st.rerun()

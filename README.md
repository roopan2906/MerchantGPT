# MerchantGPT — AI Merchant Onboarding Agent

> **Simplifying Merchant Onboarding, One Conversation at a Time.**
> A multilingual (Tamil · Hindi · English · Hinglish · Telugu · Kannada) voice & chat assistant
> that guides small Indian businesses from “I want to accept payments” to a fully validated,
> review-ready merchant application — with a versioned rules engine, a document intelligence
> pipeline, and a **Test Mode only** simulated submission flow.

---

## 📌 Contents

- [Why MerchantGPT](#-why-merchantgpt)
- [Highlights](#-highlights)
- [Architecture](#-architecture)
- [Tech stack](#-tech-stack)
- [Quick start](#-quick-start)
- [API surface](#-api-surface)
- [Buildathon demo guide](#-buildathon-demo-guide)
- [Test Mode & compliance](#-test-mode--compliance)
- [Privacy & security](#-privacy--security)
- [Testing](#-testing)
- [Project structure](#-project-structure)
- [Troubleshooting (What Broke)](#-troubleshooting-what-broke)
- [Limitations & disclaimers](#-limitations--disclaimers)

---

## ❓ Why merchant onboarding is painful

A shop owner in Madurai who wants to accept UPI payments today faces:

1. **Jargon** — PAN, GSTIN, IFSC, MCC, CKYC, KYC, settlement bank…
2. **Uncertainty** — *which* documents does **my** business type actually need?
3. **Silent failures** — a name mismatch (“ANNA TIFFIN CENTER” vs “A. TIFFIN CENTER”)
   gets an application rejected days later with no explanation.
4. **Language barriers** — the whole flow is in English on a phone built for Tamil.

MerchantGPT solves all four: a conversational agent that **asks**, a rules engine that
**decides deterministically**, a document pipeline that **checks and explains**, and a
review screen where **the merchant confirms everything before anything happens**.

---

## ✨ Highlights

| Area | What you get |
|---|---|
| **4-agent architecture** | Business Identification · Document Requirement Advisor · Document OCR & Validation · Merchant Form Compiler (+ a conversational orchestrator) |
| **6 languages** | Tamil, Hindi, English, Hinglish, Telugu, Kannada — auto-detected per message, manual override available |
| **Voice** | Speech-to-text in, text-to-speech out, with mandatory text fallback and no voice storage |
| **Versioned rules engine** | 97-category Indian business taxonomy, 14 document rules with per-entity status maps, GST guidance (with disclaimers), MCC recommendation (manual review required) — LLM **cannot** override any of it |
| **Document intelligence** | Upload validation (magic-byte sniffing, size limits, traversal guard), OCR (Tesseract when available, graceful manual path otherwise), regex validation (PAN/IFSC/GSTIN/Aadhaar), name matching with scores, image quality scoring, tamper/anomaly screening |
| **Mismatch Resolution Centre** | Every cross-document inconsistency with original values, suggested correction, and tracked resolution status |
| **Readiness score 0–100** | Live gauge with concrete outstanding actions and a disclaimer |
| **Test Mode submission** | Simulated payload build → validate → submit with retry (3 attempts, exponential backoff, only retryable categories) — **never creates a real merchant account** |
| **Reports** | JSON, TXT and PDF (reportlab) — masked by default |
| **Audit & Issue Centre** | Append-only `data/audit_log.jsonl` + DB table; `data/issues_log.jsonl` + DB; everything redacted for display |
| **Education centre** | 10 plain-language topics, translated into all 6 languages, with official links |
| **Streamlit dashboard** | Navy/teal fintech UI: 13 pages — chat, voice, profile, upload, intelligence, review, dashboard, audit, issues, mismatches, education, settings |

---

## 🏗 Architecture

```
            ┌──────────────────────────────────────────────────────────┐
            │                 Streamlit frontend (:8501)               │
            │  sidebar nav · session · language · notifications        │
            └────────────────────────┬─────────────────────────────────┘
                                     │ HTTP (httpx) — REST/JSON
            ┌────────────────────────▼─────────────────────────────────┐
            │                  FastAPI backend (:8000)                 │
            │  /api/chat  /api/voice  /api/business  /api/documents    │
            │  /api/onboarding  /api/submission  /api/validation       │
            │  /api/dashboard  /api/audit  /api/reports  /api/issues   │
            │  /api/rules  /api/sessions  /health  /docs               │
            ├──────────────────────────────────────────────────────────┤
            │  Agents                        │  Services               │
            │  1. Business Identification   │  rules / GST / MCC       │
            │  2. Document Requirement       │  OCR · quality · anomaly │
            │     Advisor                    │  name matching           │
            │  3. Document OCR & Validation  │  readiness · razorpay    │
            │  4. Form Compiler              │  report · speech · audit │
            │  + Conversational orchestrator │  error · translation     │
            ├──────────────────────────────────────────────────────────┤
            │  SQLite + SQLAlchemy  ·  Alembic migrations              │
            │  backend/data/default.db (20 tables)                     │
            │  backend/data/audit_log.jsonl  ·  issues_log.jsonl       │
            │  backend/uploads/<session>/<random-id>.png               │
            └──────────────────────────────────────────────────────────┘
```

**Determinism boundary:** the LLM (optional, disabled by default) may only *phrase* replies
and may only propose business categories that **already exist** in the taxonomy. Checklists,
validations, retries, readiness and payloads are computed by pure code. Every rule change
bumps a version that is stamped onto checklist items and audit events.

---

## 🧰 Tech stack

- **Backend:** Python 3.11 · FastAPI · SQLAlchemy 2 · Pydantic v2 · Alembic · Uvicorn
- **Frontend:** Streamlit 1.68 · Plotly · streamlit-mic-recorder
- **Document pipeline:** Pillow (quality metrics) · Tesseract/pytesseract (optional) · reportlab (PDF)
- **Reliability:** tenacity (submission retries) · deterministic offline fallbacks everywhere
- **Storage:** SQLite (single-file, zero-ops)

---

## 🚀 Quick start

```bash
# 1. clone & enter
git clone <repo-url> && cd MerchantGPT

# 2. backend venv
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/pip install -r frontend/requirements.txt

# 3. configure (optional — sensible defaults work out of the box)
cp backend/.env.example backend/.env
#    ENABLE_EXTERNAL_AI=false   (LLM optional; keyword rules always work)
#    ENABLE_VOICE=true          (voice UI; text always available)

# 4. database: migrate (or let the app auto-create + seed on first run)
cd backend && ../.venv/bin/alembic upgrade head && cd ..

# 5. run both apps
cd backend && ../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000   # API
cd frontend && ../.venv/bin/streamlit run app.py --server.port 8501           # UI
```

- API docs: `http://localhost:8000/docs`
- UI: `http://localhost:8501`

> **Optional OCR:** install Tesseract (`tesseract-ocr` + `tesseract-ocr-eng` and your
> language packs). Without it the app still works — merchants confirm fields manually and
> every validation remains deterministic.

---

## 📡 API surface (selected)

| Method & path | Purpose |
|---|---|
| `POST /api/sessions` · `GET /api/sessions/{id}` | session lifecycle |
| `POST /api/chat` · `GET /api/chat/{id}` | conversational flow (category → profile → checklist) |
| `POST /api/voice/transcribe` · `POST /api/voice/synthesize` · `GET /api/voice/status` | voice in/out |
| `GET/POST/PATCH /api/business/...` | profile, classification, GST + MCC guidance |
| `GET /api/documents/checklist/{sid}` | versioned, entity-aware checklist |
| `POST /api/documents/upload` · `POST /api/documents/{id}/process` | secure upload + pipeline |
| `POST /api/documents/{id}/confirm` | merchant confirms/corrects extracted fields |
| `POST /api/validation/name-match` · `GET /api/validation/issues/{sid}` | mismatch centre |
| `GET /api/validation/readiness/{sid}` | readiness 0–100 + outstanding actions |
| `POST /api/onboarding/{sid}/review` · `POST /api/onboarding/{sid}/confirm` | form compile & confirm |
| `POST /api/submission/test` · `GET /api/submission/history` | **simulated** submission + retry |
| `GET /api/dashboard/overview` · `GET /api/dashboard/analytics` | KPIs & charts |
| `GET /api/audit` · `GET /api/issues` · `PATCH /api/issues/{id}/resolution` | audit & What-Broke |
| `POST /api/reports/generate` | JSON / TXT / PDF reports |
| `GET /api/rules` · `PATCH /api/rules/{id}` · `GET /api/rules/reference/*` | versioned rules admin, taxonomy, education |

---

## 🎬 Buildathon demo guide

**Setup before the judges walk up (2 minutes):**

1. Both commands from [Quick start](#-quick-start) running; open `http://localhost:8501`.
2. Keep `/tmp/testdocs/` synthetic images handy (or click through with any PNGs you generate) —
   **never use real IDs in a demo.**
3. Optional: open `backend/data/audit_log.jsonl` in a terminal to show the live append log.

**Script (~7 minutes):**

| # | Act | Say |
|---|---|---|
| 1 | **Welcome page** → *Start onboarding* | “This is a full onboarding flow, not a chatbot demo.” |
| 2 | **AI Chat** — type: `I run a tiffin service in Chennai and make about 2 lakh a month` | Agent 1 classifies it (show the badge chips) and **asks for confirmation** — the merchant is always in charge. |
| 3 | Reply **`Got it`** → profile summary → checklist appears | “Agent 2 built a *personal* checklist from versioned rules — PAN required, GST conditional, shop licence not needed.” |
| 4 | Switch language in the sidebar (தமிழ் / हिन्दी) and ask `GST பத்தி சொல்லு` | “Six languages, auto-detected. GST guidance is *indicative* — it never claims exemption, look at the disclaimer.” |
| 5 | **Document Upload** — upload 2–3 synthetic PNGs → *Process* | “Agent 3: quality scoring, tamper screening, regex validation. OCR unavailable? It degrades gracefully — the merchant confirms fields manually.” |
| 6 | **Document Intelligence** — confirm PAN fields (`ABCDE1234F`), then open **Mismatch Centre** | “Name matching across documents — 0.76 ‘possible match’ is explained, not silently accepted. Every issue is tracked to resolution.” |
| 7 | **Review & Submit** → *Compile form* → confirm → **Submit** with scenario `Inject: rate limit` | “Watch the retry: 3 attempts, exponential backoff — and the payload preview is masked.” Point at the **TEST MODE** badges. |
| 8 | **Reports** → download PDF | “Auditable, masked, generated on demand.” |
| 9 | **Dashboard** | “Every chart comes from real records — agent performance shows OCR honestly at 45% because Tesseract isn’t installed here.” |
| 10 | **Audit History** + **What Broke** + **Education Centre** (pick தமிழ்) | “Append-only audit, an Issue Centre with suggested fixes, and education in the merchant’s own language.” |

**Killer one-liners:**

- *“The LLM can’t override the rules engine — I’ll prove it: (show `test_llm_cannot_invent_category`)”*
- *“Aadhaar is masked to the last four digits **everywhere** — API, logs, reports: (show `test_aadhaar_always_masks_to_last4`)”*
- *“155 tests, 10 seconds: `cd backend && ../.venv/bin/python -m pytest`”*

---

## 🧪 Test Mode & compliance

- MerchantGPT runs **Test Mode only**. Submission builds and validates a realistic payload,
  then executes a **locally simulated** submission with retry behaviour. **No real Razorpay
  merchant account is ever created, no live API keys are used, and no application is sent to
  any payment provider.**
- For context, per [Razorpay’s official docs](https://razorpay.com/docs/payments/set-up):
  Test Mode is a sandbox available after signup that uses dummy data and no real money
  (keys prefixed `rzp_test_`), while **Live Mode requires KYC/activation** (statuses such as
  `under_review`, `needs_clarification`, `activated`) and separate `rzp_live_` keys. A passing
  test is *not* evidence of merchant approval.
- GST guidance and MCC recommendations in this app are **indicative, versioned, and
  disclaimed** — they never declare GST exemption, never assign an MCC authoritatively, and
  are not legal or tax advice. Confirm regulatory questions with an authorized professional
  and the provider’s current official documentation.

## 🔒 Privacy & security

- **Aadhaar:** always rendered as `XXXX-XXXX-1234` — in API responses, confirmations, logs
  and reports (tested).
- **PAN / account numbers:** masked in logs, audit events, reports and dashboard payloads;
  the raw account number exists only inside the compiled form required for the simulated
  submission.
- **Uploads:** magic-byte sniffing (extension alone is never trusted), size limits,
  traversal-proof randomised storage paths, original filenames never used on disk.
- **No unnecessary accounts** — sessions are local, documents stay on the server.
- **Audit:** append-only JSONL + DB; every significant agent action carries method,
  confidence, status and rule version.

---

## ✅ Testing

```bash
cd backend && ../.venv/bin/python -m pytest
# 155 passed in ~10s
```

Coverage includes: multilingual classification (5 languages + Hinglish), LLM-cannot-invent-
category guard, checklist generation & rule versioning, GST/MCC disclaimers, masking
(PAN/Aadhaar/account/GSTIN/IFSC + redact_text), name matching thresholds, quality & anomaly
screening, upload security (bad extension, oversize, magic-byte mismatch, traversal,
cross-session access), full chat journey, form compile → confirm → submission (success,
transient retry, forced error), report formats & masking, dashboard/audit/issues endpoints,
and the 6-language friendly-error matrix.

---

## 📂 Project structure

```
MerchantGPT/
├── README.md
├── .gitignore                  # .env, *.db, *.jsonl, uploads/, reports/ excluded
├── backend/
│   ├── alembic/                # migrations (initial schema: 20 tables)
│   ├── app/
│   │   ├── api/                # 13 routers
│   │   ├── agents/             # 4 agents + conversational orchestrator
│   │   ├── data/               # taxonomy (97), rules (14), messages (6 langs)
│   │   ├── models/             # 20 SQLAlchemy models
│   │   ├── schemas/            # Pydantic contracts
│   │   ├── services/           # 18 modules (OCR, readiness, razorpay, audit…)
│   │   └── utils/              # masking, errors, file security
│   ├── tests/                  # 155 pytest tests
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── app.py                  # shell: sidebar, routing, notifications
    ├── api_client.py           # httpx wrapper
    ├── components/             # design system (navy/teal) + Plotly charts
    ├── views/                  # 13 page modules
    └── requirements.txt
```

---

## 🛠 Troubleshooting (What Broke)

The in-app **What Broke** page (and `GET /api/issues`) is the primary tool: every error is
recorded with category, friendly message, technical detail, suggested fix and resolution
status — redacted and safe to show a judge.

| Symptom | Fix |
|---|---|
| UI shows “Backend offline” | Start the API: `uvicorn app.main:app --port 8000` |
| Checklist empty | Complete the category confirmation **and** set an entity type (chat will ask) |
| OCR “unavailable” | Install Tesseract, or confirm fields manually — validation is identical |
| Changes to backend code “don’t apply” | Restart uvicorn (no hot reload by default) |
| Port already in use | `pkill -f "[u]vicorn app.main"` then restart |
| DB out of date | `cd backend && ../.venv/bin/alembic upgrade head` |

---

## ⚠️ Limitations & disclaimers

- Simulated Test Mode only — **not** a payment provider integration; no real merchant
  creation, no live transactions.
- GST/MCC/education content is general information with explicit disclaimers; it is **not**
  legal, tax, or regulatory advice and makes no exemption or approval claims.
- OCR accuracy depends on image quality and the installed engine; flagged extractions always
  require merchant confirmation before use.
- External LLM features are optional and disabled by default; deterministic rules always win.

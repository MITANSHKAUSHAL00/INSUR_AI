# InsurAI — Multi-Agent AI Insurance Claim Assistant

An offline-capable **Multi-Agent Insurance Claim Processing & Verification System** built with **React + Vite**, **Python Flask**, **SQLite**, a **locally trained Scikit-learn NLP classifier**, **PyMuPDF / optional Tesseract OCR document extraction**, and a **deterministic `Decimal`/paise financial rules engine**.



---

## Key Capabilities

- **Works 100% Independently Without Gemini**: Local supervised TF-IDF models handle insurance-type and claim-category classification, while deterministic Python rules and `Decimal`/paise math calculate payouts. Google Gemini (`google-genai`) is strictly optional for narrative phrasing only and never overrides coverage or payout figures.
- **Coordinated 7-Agent Architecture**: Every claim runs sequentially through Classification, Document Verification, Policy Eligibility, Domain Underwriting Rules, Deterministic Billing, Anomaly Detection, and Final Claim Assessment via `ClaimController` (`backend/controller.py`).
- **Real Document Reading & Invoice Reconciliation**: Extracts text directly from uploaded PDFs via **PyMuPDF** (`pymupdf` with `PyPDF2` fallback) and scanned images/PDFs via **Tesseract OCR** (`pytesseract` + Pillow when `tesseract` is installed on the OS). Parses invoice numbers, dates, itemized expenses, and totals with verbatim line evidence while preventing double-counting of `Subtotal` + `Grand Total`, duplicate file hashes, duplicate invoice numbers, and carrier refunds.
- **Precision Insurance Mathematics (`Decimal` + Integer Paise)**: Eliminates floating-point drift using `ROUND_HALF_UP` and integer paise storage across Health, Motor, Travel, and Property claims — enforcing room-rent caps, part depreciation, total-loss IDV & salvage, travel carrier refunds & flight-delay benefits, property underinsurance (average clause), deductibles, co-payments, and category sublimits.
- **Atomic SQLite Settlements & Non-Stale Audits**: Uses `BEGIN IMMEDIATE` SQLite transactions with idempotency keys (`settlement_reference`), claim policy-version checking, automatic `is_outdated` invalidation when claims or policies change, formal reopen & controlled settlement reversal, edit audit logs, and archived analysis snapshots.

---

## Architecture Overview

| Layer | Technology | Responsibility |
|---|---|---|
| **Frontend UI** | React 19 + Vite 8 | Single-workspace portal: Dashboard, New Claim (auto-extraction & confirmation), All Claims, Claim Detail (payout breakdown, expandable 7-agent/audit logs, demo operator actions), Policies, AI Model Dashboard, Multi-Agent System, and SQLite Database Inspector |
| **REST Backend** | Python Flask 3.1.3 + Flask-CORS | Input validation, multipart file staging & extraction, CORS for localhost Vite origins, analysis orchestration, and strict-auth/localhost-demo routing |
| **Persistence** | SQLite 3 (`WAL`, Foreign Keys `ON`) | Tables: `claims`, `documents`, `policies`, `policy_history`, `settlements`, `human_reviews`, `claim_audits`, `analysis_history`, `users`, `policy_assignments`, `app_settings` |
| **Local ML Engine** | Scikit-learn 1.8.0 (TF-IDF + `MultinomialNB` / `LogisticRegression`) | Offline classification across 4 insurance lines and 21 canonical categories |
| **Financial & Policy Engines** | Python `Decimal`, `engines/financial_engine.py`, `engines/domain_rules.py` | Authoritative eligibility verification, itemized payout ledgers, and coverage calculations |
| **Document Extractor** | PyMuPDF (`pymupdf`), Pillow, `pytesseract` | Binary signature verification, SHA-256 deduplication, structured invoice extraction, and reconciliation |

---

## Seven-Agent Pipeline (`backend/agents/`)

1. **Classification Agent** (`classification_agent.py`): Evaluates claim descriptions using locally saved Scikit-learn artifacts (`claim_classifier.joblib`, `category_classifier.joblib`), flags mismatches against the selected insurance line, and requests confirmation on low-margin inputs.
2. **Document Agent** (`document_agent.py`): Validates file extensions, magic bytes, PDF readability, SHA-256 uniqueness, structured extracted fields, and required document checklists per insurance category.
3. **Policy Agent** (`policy_agent.py`): Queries live SQLite policy records (with no hardcoded fallback policies), checks policy validity **on the incident date**, evaluates waiting periods & emergency overrides, performs negation-aware exclusion detection, and returns `COVERED`, `PARTIALLY COVERED`, `NOT COVERED`, or `NEEDS MORE INFORMATION`.
4. **Domain Agent** (`domain_agent.py`): Runs line-specific demonstration rules (room rent caps for Health, depreciation & IDV for Motor, refund status & delay hours for Travel, average clause & valuation checks for Property).
5. **Billing Agent** (`billing_agent.py`): Computes exact payouts, claimant responsibility, and step-by-step calculation ledgers via `calculate_claim_payout` in `Decimal`/paise precision.
6. **Anomaly Agent** (`anomaly_agent.py`): Checks future/stale incident dates, duplicate document hashes across or within claims, duplicate invoice numbers, divergence between documented and claimed amounts, and claim frequency patterns.
7. **Assessment Agent** (`assessment_agent.py`): Synthesizes findings from all 6 upstream agents, blocks approval recommendations if any essential agent fails or coverage is denied, and assigns an explicit `decision_label`.

---

## Local Machine Learning Pipeline (`backend/ml/`)

- **Synthetic Dataset (`backend/ml/dataset.csv`)**: `3,021` unique labelled demonstration examples grouped across `210` scenario families (`backend/ml/dataset_documentation.md`).
- **Leak-Free Evaluation**: Stratified grouped split by `group_id` into Train (`1,808`), Validation (`605`), and untouched Test (`608`) with zero scenario-group overlap across splits.
- **Measured Untouched Test Metrics (`backend/ml/metrics.json`)**:
  - **Insurance Type (`4` classes — `Health`, `Motor`, `Travel`, `Property`)**: `MultinomialNB (alpha=0.1)` — **91.28% Test Accuracy**, Macro Precision **0.9096**, Macro Recall **0.9103**, Macro F1 **0.9099**.
  - **Within-Type Categories (`21` canonical categories)**:
    - **Health** (`LogisticRegression C=1.0`): **97.11%** Accuracy · **0.9706** Macro F1
    - **Motor** (`LogisticRegression C=2.0`): **88.19%** Accuracy · **0.8836** Macro F1
    - **Property** (`LogisticRegression C=2.0`): **90.41%** Accuracy · **0.9032** Macro F1
    - **Travel** (`LogisticRegression C=1.0`): **92.41%** Accuracy · **0.9221** Macro F1

Re-train models and regenerate `confusion_matrix.png` and `metrics.json` anytime with:

```powershell
.\backend\.venv\Scripts\python.exe backend\ml\train_model.py
```

---

## Quick Start

### Prerequisites
- **Python 3.10+** (verified with Python 3.12)
- **Node.js 18+** and `npm`
- *(Optional)* **Tesseract OCR** (`winget install UB-Mannheim.TesseractOCR` on Windows) for OCR on scanned PDFs/images. Text-based PDFs work without Tesseract via PyMuPDF.

### Option A — Windows Batch Scripts
1. Run [`start_backend.bat`](start_backend.bat) to set up `backend\.venv`, install Python packages, verify ML artifacts, and start Flask on `http://127.0.0.1:5000`.
2. Run [`start_frontend.bat`](start_frontend.bat) to install npm dependencies and start Vite on `http://localhost:5173`.

### Option B — Manual Terminal Setup

```powershell
# 1. Backend setup & launch
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe app.py

# 2. Frontend setup & launch (new terminal)
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173/** in your browser.

---

## Configuration & Environment Variables (`backend/.env`)

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | *(optional)* | Enables Gemini narrative phrasing when set; core workflow operates identically if omitted |
| `INSURAI_DISABLE_GEMINI` | `0` | Set to `1` to force 100% offline local operation even if a key is present |
| `INSURAI_LOCAL_DEMO_MODE` | `1` | Allows login-free localhost workspace access when running locally |
| `INSURAI_REQUIRE_AUTH` | `0` | Set to `1` (or `INSURAI_PRODUCTION=1`) to enforce bearer token & Customer/Officer RBAC on every API endpoint |
| `INSURAI_OPERATOR_KEY` | *(recommended on Vercel)* | Server-side passcode required in hosted deployments for administrative actions (`X-Operator-Key` header) |

---

## Deploying as a Vercel Multi-Service Project (`vercel.json`)

The root [`vercel.json`](vercel.json) configures both services in a single Vercel project using [Vercel Services](https://vercel.com/docs/services):

- **`frontend`** (`root: "frontend"`, `framework: "vite"`, public route `/`, SPA `index.html` fallback rewrite)
- **`backend`** (`root: "backend"`, `framework: "flask"`, `entrypoint: "app.py"`, public route `/api/*`)
- **Runtime Option A (Standard `<500 MB` Python Bundle)**: [`backend/requirements.txt`](backend/requirements.txt) includes lightweight `PyPDF2` + Scikit-learn runtime inference (`ml/preprocess.py` decouples inference from `pandas`/`matplotlib`), while training/test/PyMuPDF packages live in [`backend/requirements-dev.txt`](backend/requirements-dev.txt).

### Vercel Dashboard Setup
1. **Import GitHub Repository**: `MITANSHKAUSHAL00/INSUR_AI` (root directory: repository root `.`).
2. **Environment Variables**:
   - `INSURAI_OPERATOR_KEY`: *(set a secret passcode)* — protects Policy updates, Claim approvals/rejections, Settlements, Reopens, and SQLite Database inspection in hosted mode.
   - `GEMINI_API_KEY`: *(optional)* — or set `INSURAI_DISABLE_GEMINI=1` for 100% offline ML + rules mode.
3. **Important Cloud Storage Note**:
   - Vercel Serverless Functions have a read-only code directory and a `4.5 MB` request payload limit (`app.py` caps Vercel uploads at `4 MB` and logs to `stdout`).
   - By default on Vercel (`VERCEL=1`), SQLite runs in `/tmp/insurai_demo.db` (**volatile temporary demonstration mode** — claims and uploads do not reliably persist across cold starts or instances).
   - For permanent cloud persistence, migrate `backend/database.py` transactions (`BEGIN IMMEDIATE`) to a hosted transactional database (e.g. Neon PostgreSQL with `SELECT ... FOR UPDATE` or Turso over WebSocket/Hrana `libsql://` — HTTP endpoints do not support `BEGIN IMMEDIATE`) and store uploaded documents in **Vercel Blob** (`BLOB_READ_WRITE_TOKEN`).

---

## Testing & Verification

Run the automated backend test suite (Pytest + Hypothesis property tests, running completely offline with `INSURAI_DISABLE_GEMINI=1` against isolated temporary SQLite databases):

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

Run frontend linting and production bundle build:

```powershell
npm --prefix frontend run lint
npm --prefix frontend run build
```

---

## Demonstration Policy Registry (Seeded on First Run)

| Policy Number | Type | Sum Insured | Deductible | Co-Pay | Demonstration Purpose |
|---|---|---|---|---|---|
| `POL-HEALTH-DEMO-2026` | Health | ₹5,00,000 | ₹5,000 | 10% | Inpatient room-rent cap (₹5,000/day) & standard deduction (`₹1,00,000 → ₹85,500`) |
| `POL-MOTOR-DEMO-2026` | Motor | ₹8,00,000 | ₹5,000 | 0% | Parts depreciation (10%) + labour (`₹80k parts + ₹20k labour → ₹87,000`) |
| `POL-TRAVEL-DEMO-2026` | Travel | ₹2,00,000 | ₹2,000 | 0% | Confirmed airline refund deduction (`₹60,000 - ₹20,000 - ₹2,000 → ₹38,000`) |
| `POL-PROP-DEMO-2026` | Property | ₹10,00,000 | ₹10,000 | 0% | Property average clause proportional underinsurance (`₹2,00,000 * 0.8 - ₹10,000 → ₹1,50,000`) |
| `POL-EXPIRED-999` | Health | ₹2,00,000 | ₹5,000 | 10% | Expired policy validation test (`2022–2023`) |
| `POL-HEALTH-WAIT-2026` | Health | ₹4,00,000 | ₹4,000 | 10% | Waiting period boundary validation test |

---

## Project Structure

```text
├── backend/
│   ├── agents/                 # 7 specialized Python agents
│   ├── engines/                # Taxonomy, validation, financial math, domain rules, document OCR/reconciliation
│   ├── ml/                     # Dataset generator, synthetic dataset CSV, training script, saved models & metrics
│   ├── tests/                  # Pytest & Hypothesis automated test suite (55 test cases)
│   ├── app.py                  # Flask REST API & localhost demo/strict-auth endpoints
│   ├── auth.py                 # Password hashing, HMAC bearer tokens & RBAC guards
│   ├── controller.py           # Central ClaimController orchestrating all 7 agents
│   ├── database.py             # SQLite schema, migrations & atomic settlement transactions
│   ├── gemini_service.py       # Optional Gemini narrative wrapper
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/         # Dashboard, NewClaimForm, ClaimsList, ClaimDetail, PoliciesView, MlModelDashboard, MultiAgentEngine, DatabaseView
│   │   ├── services/api.js     # Flask API client
│   │   ├── utils/helpers.js    # Currency, date, and badge formatting utilities
│   │   └── App.jsx
│   └── package.json
├── start_backend.bat
├── start_frontend.bat
├── .gitignore
└── README.md
```

---

## Known Limitations

- **Scanned Document OCR Requires OS Tesseract Binary**: `PyMuPDF` parses text-based PDFs directly out of the box. For image uploads or scanned PDFs without a text layer, `pytesseract` requires Tesseract OCR installed on the host OS; otherwise InsurAI flags the document honestly for manual confirmation rather than fabricating extracted text.
- **Synthetic Training Data**: Classifier accuracy metrics are measured on held-out scenario groups from our synthetic demonstration dataset (`dataset.csv`), not proprietary insurer claim corpora.

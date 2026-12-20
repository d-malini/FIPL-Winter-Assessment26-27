# AI-Powered ERP Ticket Support Portal

An API-first, lightweight **Django + Django REST Framework** ERP Ticket Support Portal paired with an independent Python AI engine (`solution/`) powered by **BM25 retrieval** (`rank-bm25`) and **Google Gemini** (`google-genai`).

Built for the **FIPL Winter Assessment 2026–27** assignment.

> **Note:** Detailed assignment specs remain untouched in [`docs/BUILD.md`](docs/BUILD.md), [`docs/REPORT.md`](docs/REPORT.md), [`data/README.md`](data/README.md), and [`validation/VALIDATION.md`](validation/VALIDATION.md).

---

## 1. Key Features

- **API-First Backend (`/api/v1/`):** Versioned DRF endpoints power both the web UI (via Vanilla JavaScript `fetch`) and future mobile clients (Flutter / React Native) using JWT authentication.
- **Role-Based Dashboards (Bootstrap 5):** Responsive enterprise light UI for **Client**, **Support**, **Functional**, **Developer**, and **Admin** roles.
- **Independent AI Engine (`solution/`):** Zero Django dependency — shared identically by REST APIs and all 4 required CLI commands.
- **Grounded RAG Pipeline:** Deterministic BM25 (`rank-bm25`) search over `data/tickets/past_tickets.json` (60 historical tickets) and the 5 module notes (`data/modules/*.txt`), with exact ERP error-code boosting and automatic module-note inclusion. `practice_tickets.json` is strictly excluded from indexing.
- **Ticket Intelligence:** Module classification (`finance`, `inventory`, `sales`, `procurement`, `hr_payroll`, `other`), solvability detection, clarity checks with missing-info lists and suggested rewrites, technical routing, grounded citations, and calibrated confidence scores (`[0, 1]`).
- **Strict Developer Privacy (R5):** Application-level enforcement across DRF permissions, querysets, serializers, comments, notifications, and CLI `view`. **Only the exact developer assigned to a ticket can view `technical_solution`.** Clients, support, functional staff, unassigned developers, and admins never receive private technical fixes.
- **Controlled Escalation Workflow:** Support review always precedes developer escalation. Clients can reply to clarification requests, confirm resolution, or reopen unresolved tickets.
- **In-App Notifications:** Notification bell, unread count badge, notification center, and read/unread toggles. Messages never expose private developer fixes.
- **Telemetry & Schema Validation:** Tracks real `latency_ms`, provider `input_tokens`, `output_tokens`, `cost_usd`, and `model`. Every prediction is validated against [`data/schema/prediction.schema.json`](data/schema/prediction.schema.json) using Pydantic and `jsonschema`.
- **Resilient Retries & Honest Fallback:** Exponential backoff on transient Gemini `503`/`429` errors; honest `manual` fallback when `GEMINI_API_KEY` is missing or an API call fails (never fabricates solutions, citations, token counts, or costs).

---

## 2. Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.10+ (tested on 3.13.15), Django 5.1+, Django REST Framework, `djangorestframework-simplejwt`, `drf-spectacular`, `django-filter`, `django-cors-headers`, SQLite |
| **Frontend** | Django Templates, Bootstrap 5, Bootstrap Icons, HTML5, CSS3, Vanilla JavaScript |
| **AI Engine** | `google-genai` (`gemini-3.5-flash-lite`), `rank-bm25`, `pydantic`, `jsonschema`, `numpy` (optional) |
| **Utilities & Testing** | `python-dotenv`, `argparse`, `pytest`, `pytest-django` |

No React, Node.js, PyTorch, Sentence Transformers, LangChain/LangGraph, Redis, Celery, or external vector databases are used.

---

## 3. Project Structure

```text
FIPL-Winter-Assessment26-27/
├── config/                    # Django settings, root URLs, WSGI/ASGI
├── apps/
│   ├── accounts/              # CustomUser (5 roles), session & JWT auth, admin user CRUD
│   ├── tickets/               # Models, DRF serializers, permissions, services, viewsets, seed command
│   ├── notifications/         # In-app Notification model, services, API endpoints
│   └── portal/                # Thin Django template views (presentation only)
├── solution/                  # Independent AI engine (zero Django dependency)
│   ├── config.py              # Env config, paths, default model pricing
│   ├── retriever.py           # Deterministic BM25 index & error-code-boosted search
│   ├── analyzer.py            # Gemini API call, grounding, calibration, retry & fallback
│   ├── schemas.py             # Pydantic models + JSON Schema validator
│   ├── security.py            # Role-based projection filter (shared with DRF & CLI)
│   ├── telemetry.py           # Latency, real token usage, USD cost calculation
│   ├── evaluator.py           # Exact 5 assignment evaluation metrics
│   └── __main__.py            # argparse CLI: index, predict, evaluate, view
├── templates/                 # Base layout & role-specific Bootstrap 5 pages
├── static/                    # portal.css & api.js fetch client
├── tests/                     # pytest + pytest-django suite (23 tests)
├── submission/                # Final submission artifacts: report.md & metrics.json
├── data/                      # Supplied read-only datasets, module notes & JSON schemas
├── docs/                      # Supplied BUILD.md & REPORT.md
├── examples/                  # Supplied prediction.example.json
├── submission_templates/      # Supplied report & metrics templates
├── validation/                # Supplied validate_submission.py & VALIDATION.md
├── .env.example               # Environment variable template
├── pytest.ini                 # Pytest configuration
├── requirements.txt           # Minimal Python dependencies
└── manage.py                  # Django CLI entry point
```

---

## 4. Setup Instructions (From a Fresh Clone)

### 4.1 Prerequisites
- **Python 3.10+**
- A **Google Gemini API key** (for live AI predictions; portal & fallback mode still run without one)

### 4.2 Create and activate a virtual environment

**Windows PowerShell:**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 4.3 Install dependencies

```bash
pip install -r requirements.txt
```

### 4.4 Configure environment variables

Copy `.env.example` to `.env` and fill in your values:

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

| Variable | Description | Default |
| --- | --- | --- |
| `GEMINI_API_KEY` | Your Google Gemini API key (**never commit `.env`**) | *(empty)* |
| `GEMINI_MODEL` | Gemini model ID supported by your API key | `gemini-3.5-flash-lite` |
| `GEMINI_INPUT_PRICE_PER_1M` | Input token price (USD per 1M tokens) | `0.30` |
| `GEMINI_OUTPUT_PRICE_PER_1M` | Output token price (USD per 1M tokens) | `2.50` |
| `DJANGO_SECRET_KEY` | Django cryptographic secret key | local dev placeholder |
| `DEBUG` | Enable debug mode for local development | `True` |
| `ALLOWED_HOSTS` | Comma-separated allowed hosts | `127.0.0.1,localhost` |
| `CANDIDATE_NAME` | Name written to `submission/metrics.json` | `Your Name` |

### 4.5 Build the BM25 knowledge-base index

```bash
python -m solution index --tickets data/tickets/past_tickets.json
```

This creates `index/bm25_index.json` with **65 records** (60 historical tickets + 5 ERP module notes). It is deterministic and refuses to index `practice_tickets.json`.

### 4.6 Run database migrations & seed demo data

```bash
python manage.py migrate
python manage.py seed_demo_data
```

Optionally create your own superuser:

```bash
python manage.py createsuperuser
```

### 4.7 Start the web portal

```bash
python manage.py runserver
```

Open **`http://127.0.0.1:8000/`** in your browser.

---

## 5. Seeded Demo Accounts

All seeded demo accounts use the password **`Password123!`**:

| Username | Role | Code | Landing Dashboard |
| --- | --- | --- | --- |
| `client1` | Client | `C-014` | `/dashboard/client/` |
| `client2` | Client | `C-022` | `/dashboard/client/` |
| `support1` | Support | — | `/dashboard/support/` |
| `functional1` | Functional | — | `/dashboard/functional/` |
| `dev_17` | Developer | `dev_17` | `/dashboard/developer/` |
| `dev_24` | Developer | `dev_24` | `/dashboard/developer/` |
| `admin` | Admin | — | `/dashboard/admin/` |

You can also create new users and assign roles from the **Admin Dashboard** (`/dashboard/admin/`) or via `POST /api/v1/auth/users/`.

---

## 6. REST API & Documentation

- **Swagger UI:** `http://127.0.0.1:8000/api/v1/docs/`
- **ReDoc:** `http://127.0.0.1:8000/api/v1/redoc/`
- **OpenAPI Schema:** `http://127.0.0.1:8000/api/v1/schema/`

Authentication supports **Session Auth** (browser portal) and **JWT Bearer Tokens** (`Authorization: Bearer <access>` for external/mobile clients).

### Main `/api/v1/` Endpoints

- **Auth & Users:** `POST /auth/register/`, `POST /auth/login/`, `POST /auth/logout/`, `GET /auth/me/`, `POST /auth/token/`, `POST /auth/token/refresh/`, `GET /auth/assignable/`, CRUD `/auth/users/` (admin)
- **Tickets:** `GET/POST /tickets/`, `GET/PATCH/DELETE /tickets/{ticket_id}/`
- **AI & Solutions:** `POST /tickets/{ticket_id}/analyze/`, `GET /tickets/{ticket_id}/solution/` *(strictly omits `technical_solution` unless exact assigned developer)*
- **Workflow & Escalation:** `POST /tickets/{ticket_id}/assign/`, `POST/PATCH /tickets/{ticket_id}/status/`, `POST /tickets/{ticket_id}/escalate/`, `POST /tickets/{ticket_id}/support-action/`, `POST /tickets/{ticket_id}/developer-action/`
- **Collaboration & History:** `GET/POST /tickets/{ticket_id}/comments/`, `GET /tickets/{ticket_id}/history/`
- **Notifications:** `GET /notifications/`, `GET /notifications/unread-count/`, `POST /notifications/{id}/read/`, `POST /notifications/mark-all-read/`
- **Analytics & KB:** `GET /dashboard/stats/`, `GET /knowledge-sources/`

---

## 7. Ticket Lifecycle & Privacy

1. Client logs in and submits a ticket (`open`); unique `T-XXXXXX` ID is generated.
2. AI engine retrieves BM25 evidence and calls Gemini (prompt-injection fenced).
3. Routing decision:
   - Out-of-scope (`solvable_by_ai = false`), low confidence (`< 0.45`), fallback, or `requires_technical_team = true` → **`in_support_review`**.
   - Incomplete ticket (`is_clear = false`) → **`awaiting_client_info`** (lists missing details and suggested rewrite).
   - Clear, non-technical, confident (`>= 0.45`) → **`suggested_to_client`**.
4. Support staff can accept, edit, or reject AI suggestions, ask for more info, resolve, or escalate to a specific developer (`escalated_to_developer`).
5. Only the **exact assigned developer** can view/update `technical_solution` and private developer notes, then mark work completed (`tech_completed`).
6. Support posts a client-safe update (`awaiting_client_confirmation`).
7. Client confirms resolution (`resolved` / `closed`) or reopens (`reopened`).

---

## 8. Required Four CLI Commands

All four commands run standalone from the repository root without starting the Django server:

```bash
# 1. Build deterministic BM25 index (past_tickets.json + 5 module notes)
python -m solution index --tickets data/tickets/past_tickets.json

# 2. Generate predictions JSONL (one schema-valid prediction per input ticket)
python -m solution predict --input my_tickets.jsonl --output predictions.jsonl

# 3. Evaluate against gold dataset and write submission/metrics.json
python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json

# 4. View one ticket filtered strictly by viewer role
python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role client
python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role developer --user dev_17 --assigned-to dev_17
```

To build `my_tickets.jsonl` from the `input` field of `data/tickets/practice_tickets.json` (PowerShell/Python):

```bash
python -c "import json, pathlib; p=json.loads(pathlib.Path('data/tickets/practice_tickets.json').read_text(encoding='utf-8')); pathlib.Path('my_tickets.jsonl').write_text('\n'.join(json.dumps(x['input'], ensure_ascii=False) for x in p)+'\n', encoding='utf-8')"
```

---

## 9. Evaluation Metrics

`evaluate` runs predictions strictly on the `input` portion of `practice_tickets.json` (never passing `gold` labels to the AI engine) and calculates the five required metrics rounded to 4 decimal places:

| Metric | Definition | Current `submission/metrics.json` |
| --- | --- | --- |
| `solvability_accuracy` | Fraction where `solvable_by_ai.value == gold.solvable_by_ai` | `0.95` |
| `clarity_f1` | F1 score (positive class = unclear, `is_clear == false`) | `0.5` |
| `technical_routing_f1` | F1 score (positive class = `requires_technical_team == true`) | `1.0` |
| `citation_hit_rate` | Eligible tickets (non-empty `gold.relevant_source_ids`) with ≥1 matching citation ID | `1.0` |
| `avg_cost_usd_per_ticket` | Mean `telemetry.cost_usd` across all evaluated tickets | `0.0015` |

F1 edge cases: if both predicted and gold positives are 0, F1 = `1.0`; if gold positives exist and predicted positives are 0, F1 = `0.0`.

---

## 10. Testing & Submission Validation

Run the full automated test suite (auth, JWT, strict developer privacy, cross-client isolation, escalation workflow, notifications, BM25 determinism, citation grounding, calibrated confidence, mocked Gemini telemetry, all 5 metrics, and all 4 CLI commands):

```bash
python -m pytest
```

Run the original supplied submission validator:

```bash
python validation/validate_submission.py --submission submission/
python validation/validate_submission.py --submission submission/ --predictions predictions.jsonl
```

---

## 11. Known Limitations

- **API Key Dependency:** Live AI analysis requires a valid `GEMINI_API_KEY` in `.env` and a model supported by your key (default `gemini-3.5-flash-lite`; `gemini-2.5-flash` may return `404` for newer keys). Without a key, predictions honestly fall back to `manual` mode with `0` tokens and `0.0` cost.
- **Clarity Detection:** The model can still mark incomplete tickets as clear when a matching KB ticket or error code is found (current `clarity_f1 = 0.5`).
- **Lexical Retrieval:** BM25 relies on token/error-code overlap without dense vector embeddings to keep dependencies lightweight.
- **Local Development Defaults:** Uses SQLite and in-app notifications only. For production, switch to PostgreSQL, configure HTTPS, set `DEBUG=False`, and supply a strong `DJANGO_SECRET_KEY`.

# AI-Powered ERP Ticket Support Portal — Documentation

This document explains how to set up, run, test, and use the Django + DRF ERP Ticket Support Portal and its independent `solution/` AI Engine CLI.

> **Note:** The original supplied assignment instructions remain untouched in [README.md](README.md).

---

## 1. Overview & Features

- **API-First Backend (`/api/v1/`):** Versioned Django REST Framework backend powering both the web portal (via JavaScript `fetch`) and future mobile apps (Flutter / React Native) via JWT authentication.
- **Professional Enterprise SaaS UI:** Lightweight, responsive Bootstrap 5 + Bootstrap Icons dashboards tailored for 5 roles (`client`, `support`, `functional`, `developer`, `admin`).
- **Independent AI Engine (`solution/`):** Decoupled from Django so the web APIs and all 4 required CLI commands share the exact same retrieval, Gemini analysis, confidence calibration, validation, and telemetry pipeline.
- **Grounded RAG Pipeline:** Deterministic BM25 (`rank-bm25`) retrieval over `data/tickets/past_tickets.json` and the 5 module notes (`data/modules/*.txt`), with exact ERP error-code boosting. `practice_tickets.json` is strictly excluded from indexing.
- **Strict Developer Privacy (R5):** Application-level access control enforced across DRF querysets, permissions, serializers, comments, notifications, and the CLI `view` command. Only the exact developer assigned to a ticket receives `technical_solution`.
- **Workflow & Escalation:** Support review always precedes developer escalation. Clients can raise tickets, reply to clarification requests, confirm resolution, or reopen unresolved tickets.
- **In-App Notifications:** Unread count badge, notification center, read/unread toggles, and safe messages that never leak private developer fixes.
- **Telemetry & Schema Validation:** Tracks real `latency_ms`, provider `input_tokens`, `output_tokens`, `cost_usd`, and `model`. Every prediction is validated against `data/schema/prediction.schema.json`.
- **Honest Fallback:** When `GEMINI_API_KEY` is missing or an API call fails, the engine clearly marks the prediction as a safe `manual` fallback without fabricating solutions, citations, token usage, or costs.

---

## 2. Technology Stack

- **Backend:** Python 3.10+, Django 5.1+ (tested on 6.1.1), Django REST Framework, `djangorestframework-simplejwt`, `drf-spectacular`, `django-filter`, `django-cors-headers`, SQLite.
- **Frontend:** Django Templates, Bootstrap 5, Bootstrap Icons, HTML5, CSS3, Vanilla JavaScript.
- **AI Engine:** `google-genai`, `rank-bm25`, `pydantic`, `jsonschema`, `python-dotenv`, `argparse`.
- **Testing:** `pytest`, `pytest-django`.

---

## 3. Architecture

```text
config/                  # Django project settings, URLs, WSGI/ASGI
apps/
  accounts/              # CustomUser (5 roles), session auth, JWT, admin user CRUD
  tickets/               # Models, DRF serializers, permissions, services, viewsets
  notifications/         # Notification model, services, API endpoints
  portal/                # Thin template views (presentation only)
solution/                # Independent AI engine (zero Django dependency)
  config.py              # Environment config & model pricing
  retriever.py           # Deterministic BM25 index & error-code-boosted search
  analyzer.py            # Gemini SDK + grounding + calibration + safe fallback
  schemas.py             # Pydantic output schema + JSON Schema validator
  security.py            # Role-based projection filter (shared with DRF)
  telemetry.py           # Latency, real token usage, USD cost calculation
  evaluator.py           # Exact 5 assignment metrics
  __main__.py            # argparse CLI: index, predict, evaluate, view
templates/               # Responsive enterprise SaaS templates
static/                  # portal.css and api.js fetch client
tests/                   # pytest + pytest-django test suite
```

---

## 4. Setup Instructions (Fresh Clone)

### 4.1 Create and activate a virtual environment (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 4.2 Install dependencies

```powershell
pip install -r requirements.txt
```

### 4.3 Configure environment variables

Copy `.env.example` to `.env` and fill in your values:

```powershell
Copy-Item .env.example .env
```

Variables in `.env.example`:

- `GEMINI_API_KEY` — Your Google Gemini API key (leave empty to test safe fallback mode).
- `GEMINI_MODEL` — Default `gemini-3.5-flash-lite`.
- `GEMINI_INPUT_PRICE_PER_1M` — Optional override (USD per 1M input tokens).
- `GEMINI_OUTPUT_PRICE_PER_1M` — Optional override (USD per 1M output tokens).
- `DJANGO_SECRET_KEY` — Secret key for local Django.
- `DEBUG` — `True` for local development.
- `ALLOWED_HOSTS` — `127.0.0.1,localhost`.
- `CANDIDATE_NAME` — Name written to `submission/metrics.json`.

> Never commit `.env` or API keys.

### 4.4 Run migrations & seed demo data

```powershell
python manage.py migrate
python manage.py seed_demo_data
```

Optionally create your own superuser:

```powershell
python manage.py createsuperuser
```

### 4.5 Start the portal

```powershell
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

---

## 5. Seeded Demo Accounts

All seeded demo accounts use password: **`Password123!`**

| Username | Role | Dashboard |
| --- | --- | --- |
| `client1` | Client (`C-014`) | `/dashboard/client/` |
| `client2` | Client (`C-022`) | `/dashboard/client/` |
| `support1` | Support | `/dashboard/support/` |
| `functional1` | Functional | `/dashboard/functional/` |
| `dev_17` | Developer (`dev_17`) | `/dashboard/developer/` |
| `dev_24` | Developer (`dev_24`) | `/dashboard/developer/` |
| `admin` | Admin | `/dashboard/admin/` |

---

## 6. API Documentation & Key Endpoints

- **Swagger UI:** `http://127.0.0.1:8000/api/v1/docs/`
- **ReDoc:** `http://127.0.0.1:8000/api/v1/redoc/`
- **OpenAPI Schema:** `http://127.0.0.1:8000/api/v1/schema/`

Key `/api/v1/` routes:

- Auth & Users: `register/`, `login/`, `logout/`, `me/`, `token/`, `token/refresh/`, `assignable/`, `users/`
- Tickets: `tickets/`, `tickets/{id}/`, `tickets/{id}/analyze/`, `tickets/{id}/solution/`, `tickets/{id}/assign/`, `tickets/{id}/status/`, `tickets/{id}/escalate/`, `tickets/{id}/support-action/`, `tickets/{id}/developer-action/`, `tickets/{id}/comments/`, `tickets/{id}/history/`
- Notifications: `notifications/`, `notifications/unread-count/`, `notifications/{id}/read/`, `notifications/mark-all-read/`
- Stats & KB: `dashboard/stats/`, `knowledge-sources/`

---

## 7. Required Four CLI Commands

All four commands run standalone from the repository root without starting Django:

```powershell
# 1. Build deterministic BM25 index (past_tickets.json + 5 module notes)
python -m solution index --tickets data/tickets/past_tickets.json

# 2. Predict on JSONL input tickets (one schema-valid prediction per line)
python -m solution predict --input my_tickets.jsonl --output predictions.jsonl

# 3. Evaluate on practice_tickets.json (gold data is never sent to the AI engine)
python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json

# 4. View one ticket filtered strictly by role
python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role client
python -m solution view --predictions predictions.jsonl --ticket-id T-90001 --role developer --user dev_17 --assigned-to dev_17
```

---

## 8. Evaluation Metrics

`evaluate` calculates exactly five metrics rounded to 4 decimal places:

1. `solvability_accuracy` — fraction where `solvable_by_ai.value == gold.solvable_by_ai`.
2. `clarity_f1` — F1 with positive class = unclear ticket (`is_clear == false`).
3. `technical_routing_f1` — F1 with positive class = developer required (`requires_technical_team == true`).
4. `citation_hit_rate` — among tickets with non-empty `gold.relevant_source_ids`, fraction with ≥1 matching citation ID.
5. `avg_cost_usd_per_ticket` — mean `telemetry.cost_usd` across all evaluated tickets.

F1 edge cases: if both predicted and gold positives are 0, F1 = `1.0`; if gold positives exist and predicted positives are 0, F1 = `0.0`.

---

## 9. Testing & Submission Validation

Run the automated test suite:

```powershell
python -m pytest
```

Run the original supplied validator:

```powershell
python validation/validate_submission.py --submission submission/
python validation/validate_submission.py --submission submission/ --predictions predictions.jsonl
```

> **Note:** Per [docs/REPORT.md](docs/REPORT.md), `submission/report.md` must be written entirely by the student without AI assistance. Once you place your completed `submission/report.md` alongside `submission/metrics.json`, run the validator above to confirm `OK`.

---

## 10. Known Limitations

- Requires a valid `GEMINI_API_KEY` in `.env` for live LLM predictions; without it, predictions honestly run in safe `manual` fallback mode (`0` tokens, `0.0` cost).
- BM25 retrieval uses lexical matching plus error-code/config-key boosting (no dense vector embeddings, keeping the app lightweight without PyTorch or vector DBs).
- SQLite is configured for local academic development; production deployments should switch `DATABASES` to PostgreSQL and set `DEBUG=False`.
- Notifications are in-app only (email delivery is not enabled).

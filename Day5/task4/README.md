# Integrated AI Assistant

A FastAPI assistant that answers questions from uploaded documents,
calls tools for customer and order data, refuses questions it cannot
ground, and drafts summary emails — behind a simple chat web page.

**Repository:** <https://github.com/vishwavs-eng/week4-assessment>
**Demo:** 5-minute script in [`docs/demo_script.md`](docs/demo_script.md),
2-minute captioned backup video in `demo/backup_demo.mp4`.
**Test evidence:** [`reports/test_report.md`](reports/test_report.md)
(58 tests passed, 10/10 end-to-end scenarios).

## Purpose and features

- **Document Q&A (RAG):** upload PDF/Word files; answers are grounded
  in the retrieved chunks and cite sources (file + page). Unanswerable
  questions return exactly `I don't know`.
- **CRM tool:** `get_customer_details(customer_id)` against a mock CRM
  API, with retries, timeout and clean error messages.
- **Order tools:** `get_order_status(order_id)` and
  `get_customer_orders(customer_id)` against PostgreSQL, using
  parameterised queries and a SELECT-only database user. Another
  customer's orders are refused when a logged-in customer is set.
- **Email draft:** `POST /draft-email` turns a conversation into a
  polite structured draft (`subject` + `body`, formal/friendly tone).
  Draft only — the email is never sent.
- **Chat UI:** message list/box, file upload, sources under answers,
  Draft email text area, loading indicator, friendly errors, and a
  collapsible **How I got this** panel showing the tool calls used.
- **Works without an API key:** an offline extractive/routing fallback
  keeps the demo running; with `OPENAI_API_KEY` set, an
  OpenAI-compatible model generates grounded answers, chooses tools and
  writes the structured email draft.

## Architecture

![Architecture diagram](docs/architecture.svg)

```mermaid
flowchart LR
    User["User"] --> UI["Chat UI<br/>HTML + CSS + JS"]
    UI -->|"fetch API"| API["FastAPI Assistant :8000<br/>/documents · /chat · /draft-email"]
    API --> Chroma[("Chroma Vector Store<br/>chunks + file/page metadata")]
    API -->|"get_customer_details"| CRM["Mock CRM API :8001"]
    API -->|"order tools, parameterised SQL"| PG[("PostgreSQL<br/>SELECT-only user")]
    API -.->|"optional"| LLM["LLM<br/>grounded answers · tool choice"]
```

Full notes: [`docs/architecture.md`](docs/architecture.md). The LLM
never writes SQL and never sends email.

## Tech stack

Python 3.12 · FastAPI · Pydantic · Chroma · PyMuPDF · python-docx ·
SQLAlchemy + psycopg · PostgreSQL 16 (Docker) · plain HTML/CSS/JS ·
pytest

## Project structure

```text
app/            FastAPI assistant (routers, services, tools, static UI)
crm_app/        Mock CRM API (5 customers)
db/             PostgreSQL schema, seed data, read-only user SQL
docs/           Architecture diagram/notes, demo script, PR preparation
demo/           Backup demo video
examples/       policy.pdf sample document
reports/        Scenario results table + test report
scripts/        run_scenarios.py, check_secrets.py, seed_orders.py
tests/          Unit/integration/mocked-tool/secrets tests
docker-compose.yml
```

## Prerequisites

- **Python 3.12** (use the 3.12 interpreter; newer versions such as
  3.15 may not have compatible Chroma dependencies yet)
- **Docker** (for PostgreSQL) — optional for document-only demo
- Git

## Setup

Windows PowerShell:

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r requirements.txt
```

macOS/Linux:

```bash
python3.12 -m venv .venv312
./.venv312/bin/python -m pip install -r requirements.txt
```

Copy `.env.example` values into your shell environment if you want to
override defaults (the app reads environment variables; it does not
load a `.env` file by itself). Never commit a real `.env`.

## Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPENAI_API_KEY` | *(empty)* | Enables LLM answers/tool choice/email draft. Empty = offline fallback. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model name. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible API base URL. |
| `CHROMA_PATH` | `./data/chroma` | Chroma storage folder. |
| `CHROMA_COLLECTION` | `documents` | Chroma collection name. |
| `EMBEDDING_PROVIDER` | `chroma` | Embedding provider. |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `150` | Document chunking. |
| `TOP_K` | `4` | Chunks retrieved per question. |
| `RELEVANCE_THRESHOLD` | `0.8` | Max distance for a chunk to count as relevant. |
| `CRM_BASE_URL` | `http://127.0.0.1:8001` | Mock CRM address. |
| `CRM_TIMEOUT` | `5` | CRM request timeout (seconds). |
| `DATABASE_URL` | local read-only demo user | PostgreSQL connection for order tools. |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | demo values | Docker Compose database settings. |
| `CORS_ORIGINS` | localhost dev origins | Comma-separated browser origins allowed. Set to your real frontend origin in production; `*` is rejected. |

> The database passwords in `docker-compose.yml`,
> `db/03_readonly_user.sql` and the default `DATABASE_URL` are
> **local-demo values only**. Set real values via the environment
> anywhere else and never commit a real `.env` file.

## How to run

Start in this order (separate terminals for CRM and assistant):

```powershell
docker compose up -d
.\.venv312\Scripts\python.exe -m uvicorn crm_app.main:app --port 8001 --reload
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

Then open:

- Chat UI: <http://127.0.0.1:8000/>
- API docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>

PostgreSQL schema, 20 sample orders (1023–1042) and the read-only user
are created on first database start. First document upload may download
the default embedding model.

## Example questions

Upload `examples/policy.pdf` first (Choose file → Upload).

| Ask | Expected |
|-----|----------|
| How many casual leave days do employees receive? | 12 days, source policy.pdf page 1 |
| Do they carry forward to the next year? | No (follow-up uses session history) |
| Which plan is customer 3 on? | Customer 3 (Rahul) is on the Standard plan. (`get_customer_details`) |
| Where is order 1042? | Shipped on 12 March, out for delivery. (`get_order_status`) |
| What items are in order 1042 and when will it arrive? | Items + estimated delivery 14 March |
| What is the office Wi-Fi password? | `I don't know` (refusal, no sources) |
| Show orders for customer 1 *(logged in as customer 3)* | Refused: only your own orders |
| **Draft email** button (formal) after the order chat | Subject "Summary of your order query", body "Dear Rahul, ..." |

## API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/` | Chat web page |
| `GET` | `/health` | Health check |
| `POST` | `/documents` | Upload PDF/Word (other types → `415`); returns id + chunk count |
| `GET` | `/documents` | List uploaded documents |
| `POST` | `/chat` | `{message, session_id, logged_in_customer_id?}` → `{answer, sources, tool_calls}` |
| `POST` | `/chat/stream` | Same, streamed as Server-Sent Events |
| `POST` | `/draft-email` | `{session_id, tone, recipient_name?}` → `{subject, body}` draft only; unknown session → `404`, bad tone → `422` |
| `GET` | `/customers/{id}` | Mock CRM customer (CRM app, port 8001) |

## Testing

```powershell
.\.venv312\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv312\Scripts\python.exe -m pytest
.\.venv312\Scripts\python.exe scripts\run_scenarios.py
.\.venv312\Scripts\python.exe scripts\check_secrets.py
```

- `pytest` — 58 tests, including mocked CRM/order tool tests.
- `run_scenarios.py` — 10 end-to-end scenarios (3 document,
  2 unanswerable, 2 CRM, 2 order, 1 email draft) with pass/fail,
  response time and tools used; writes `reports/scenario_results.md`
  and `.csv`. Runs offline, no Docker/API key needed.
- `check_secrets.py` — scans for hardcoded secrets and a real `.env`.

## Security notes

- Read-only DB user (`SELECT` only); parameterised queries; the LLM
  only chooses a tool and numeric parameters, never SQL.
- `logged_in_customer_id` is a demo stand-in — in production take the
  customer ID from the auth token/session, never the request body.
- CORS allowlist only; wildcard rejected at startup.
- Email is draft-only; no SMTP/sending code exists in the project.
- Secrets via environment variables; `.env` gitignored; chat text
  rendered with `textContent` (no HTML injection).

## Troubleshooting

- **`pip install` fails / `uvicorn` not recognised:** you are probably
  not on Python 3.12. Create `.venv312` with `py -3.12` and install
  with that venv's Python (commands above).
- **Port already in use:** stop the old server or change `--port`
  (keep CRM on 8001 / assistant on 8000, or update `CRM_BASE_URL`).
- **Order questions fail:** is PostgreSQL up (`docker compose up -d`)?
  First start creates schema/seed/read-only user; an old volume keeps
  old data — `docker compose down -v` resets it.
- **CRM questions fail:** is the mock CRM running on port 8001?
- **Email draft says no conversation:** chat first in the same
  session; history is in memory and is lost when the server restarts.
- **Sources missing page numbers:** re-upload documents ingested with
  the earliest version so page metadata is stored.
- **Document answers say "I don't know":** upload the document first
  and ask about its actual contents.

## Demo and pull request

- 5-minute demo script + 2-minute version + backup plan:
  [`docs/demo_script.md`](docs/demo_script.md)
- Backup demo video: `demo/backup_demo.mp4`
- Pull request title/description/checklists and merge steps:
  [`docs/pull_request.md`](docs/pull_request.md)

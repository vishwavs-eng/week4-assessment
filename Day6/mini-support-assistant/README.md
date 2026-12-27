# Mini Support Assistant — Week 4 Assessment (Day 6)

A support assistant for a software company that classifies tickets, extracts
validated JSON, calls tools for customer/order data, and answers product
questions from a PDF manual without hallucinating.

| Task | What it does | Where |
|---|---|---|
| Task 1 — Prompt Engineering and Golden Dataset | `classifier_v1` vs `classifier_v2` prompts evaluated on a 12-ticket golden set | `prompts/`, `golden.jsonl`, `app/classifier.py`, `scripts/run_eval.py` |
| Task 2 — Structured Output with Validation | Pydantic `TicketInfo` extraction, JSON mode, retry-with-feedback up to 3 attempts | `app/extraction.py`, `scripts/demo_extraction.py` |
| Task 3 — Tool Calling | `get_customer` (dictionary) + `get_order_status` (SQLite), model decides | `app/tools.py`, `scripts/demo_tools.py` |
| Task 4 — RAG Assistant API | Manual PDF → `RecursiveCharacterTextSplitter(512, 50)` → Chroma → `POST /ask`, plus `/classify` and `/chat` | `app/rag.py`, `app/main.py`, `reports/` |

## Decisions (read this first)

- **With `OPENAI_API_KEY` set** every task uses the real LLM: classification
  at temperature 0 with the prompt files as the system prompt, extraction in
  JSON mode with `TicketInfo.model_validate_json`, tool calling via function
  schemas (the model chooses the tools), and RAG answers generated only from
  retrieved context with an anti-hallucination prompt.
- **Without a key** the project still runs end-to-end offline through
  transparent deterministic fallbacks (documented in each module): a naive
  keyword classifier for v1 vs richer weighted rules for v2, a regex
  extractor, deterministic tool routing, and extractive RAG answers with
  hashing embeddings. **Offline accuracy numbers are from that deterministic
  fallback, not from an LLM** — they demonstrate the prompt-quality gap the
  assessment expects; run with a key for real LLM numbers.
- **Sample manual:** no product manual PDF was provided with the assessment,
  so `examples/product_manual.pdf` is a generated 9-page sample manual for a
  fictional product ("TaskFlow Pro", generator:
  `examples/make_manual_pdf.py`). Replace it with the provided manual (or set
  `MANUAL_PATH`) and the same pipeline works unchanged.
- **"I don't know"** is returned exactly like that (no full stop) for
  unanswerable questions, matching the requirement text; the expected-output
  line shows `"I don't know."` — one variant had to be chosen.
- Secrets: the key is read only from `.env`/environment. `.env` is
  gitignored, `.env.example` contains placeholders only. Never commit `.env`.

## Setup (Python 3.12)

Windows PowerShell:

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env   # then put your OPENAI_API_KEY in .env (optional)
```

macOS/Linux: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`

### Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | *(empty)* | LLM key; empty = offline fallback mode |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible base URL |
| `EMBEDDING_PROVIDER` | `chroma` | `chroma` = default embedding model (downloads once); `hashing` = fully offline |
| `CHROMA_PATH` | `./data/chroma` | Vector store folder (gitignored) |
| `MANUAL_PATH` | `./examples/product_manual.pdf` | Product manual PDF |
| `SQLITE_PATH` | `./data/orders.db` | Orders SQLite file (auto-created + seeded) |
| `RELEVANCE_THRESHOLD` | `0.8` | Max cosine distance for a chunk to count as relevant |

For a fully offline demo set `EMBEDDING_PROVIDER=hashing` in `.env`.

## Run / demo, task by task

```powershell
# Task 1 — golden-dataset evaluation, v1 vs v2
.\.venv312\Scripts\python.exe scripts\run_eval.py
# Expected (offline fallback): v1: 8/12 (66.7%) | v2: 11/12 (91.7%)

# Task 2 — 5 extractions + simulated validation-retry demo
.\.venv312\Scripts\python.exe scripts\demo_extraction.py
# Attempt 1: validation error (urgency must be 1-5) -> Attempt 2: success

# Task 3 — two tool calls in one question
.\.venv312\Scripts\python.exe scripts\demo_tools.py
# Answer: Customer 2 is on the Premium plan and order 1042 is out for delivery.

# Task 4 — 6 answerable + 4 unanswerable RAG questions
.\.venv312\Scripts\python.exe scripts\run_rag_tests.py
# Writes reports/rag_test_results.md (10/10 offline)

# API server, then open http://127.0.0.1:8000/docs
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

API demo questions:

```text
POST /ask      {"question": "How much RAM does my computer need to run TaskFlow Pro?"}
               -> {"answer": "...at least 8 GB of RAM...", "sources": [{"page": 1}]}
POST /ask      {"question": "What is the stock price of TaskFlow Pro today?"}
               -> {"answer": "I don't know", "sources": []}
POST /classify {"ticket": "I was charged twice for my subscription"}
               -> {"category": "Billing", "prompt_version": "v2"}
POST /chat     {"message": "Which plan is customer 2 on and where is order 1042?"}
               -> exact Premium/out-for-delivery answer + two tool_calls
POST /chat     {"message": "How often does the GitHub integration sync?"}
               -> RAG answer with sources [{"page": 5}], tool_calls []
GET  /health   -> {"status": "ok", "llm_configured": false}
```

## Tests

```powershell
.\.venv312\Scripts\python.exe -m pytest
```

76 tests, all offline/mocked (no network, no key): golden-set balance and
exact v1/v2 accuracies, prompt six-parts check, extraction retry/failure
paths with mocked model responses, tool calling incl. unknown id/tool and a
mocked model requesting both tools, RAG chunking/retrieval/anti-hallucination,
and API integration for `/health`, `/ask`, `/classify`, `/extract`, `/chat`.

Failure analysis for the RAG questions (first run 6/10 → one IDF-weighting
fix → 10/10) is in `reports/failure_analysis.md`; full results table in
`reports/rag_test_results.md`.

## Git: commit each prompt version separately

From the repo root (`C:\Work\week4-assessment`), with this project placed
under `Day6\` — stage only `Day6`, never `git add .`, and never commit `.env`:

```powershell
git add Day6/mini-support-assistant/prompts/classifier_v1.txt
git commit -m "Task 1: add classifier prompt v1 (simple)"
git add Day6/mini-support-assistant/prompts/classifier_v2.txt
git commit -m "Task 1: add classifier prompt v2 (six-part prompt, 11/12 vs 8/12)"
git add Day6
git commit -m "Add Day6 Mini Support Assistant assessment"
git push
```

(Adjust the inner folder name if you extract the zip differently; the two
separate prompt commits are what Task 1 asks to show.)

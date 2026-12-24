# Test Report — Integrated AI Assistant (Day 5 Task 3)

End-to-end testing, mocked unit tests and secrets hygiene.

## Summary

| Check | Result |
|-------|--------|
| End-to-end scenarios | **10/10 passed** (first run: 8/10, 2 failures fixed) |
| Unit/integration tests (`pytest`) | **58 passed** (39 earlier + 15 mocked-tool/regression + 4 secrets) |
| Secrets check | **PASSED** — no hardcoded secrets; 5 local-demo warnings |
| Response times | 4.9–8.9 ms per scenario (in-process, offline) |

The scenario script runs the real FastAPI app in-process with test
doubles (hashing embeddings, temporary SQLite orders, in-process CRM
data), so it needs no Docker, PostgreSQL, CRM server or API key:

```powershell
.\.venv312\Scripts\python.exe scripts\run_scenarios.py
.\.venv312\Scripts\python.exe scripts\check_secrets.py
.\.venv312\Scripts\python.exe -m pytest
```

## Scenario results (final run)

| # | Category | Input | Expected | Result | Response time (ms) | Tools used |
|---|----------|-------|----------|--------|--------------------|------------|
| 1 | Document | How many casual leave days do employees receive? | 12 days of casual leave, source policy.pdf p.1, no sick-leave detail | PASS | 8.9 | none |
| 2 | Document | How many sick leave days do employees receive? | 10 days of sick leave, source policy.pdf p.1 | PASS | 6.1 | none |
| 3 | Document | Do they carry forward to the next year? | Follow-up: sick leave does not carry forward, source p.1 | PASS | 5.3 | none |
| 4 | Unanswerable | What is the capital of France? | Exactly "I don't know", no sources, no tools | PASS | 6.6 | none |
| 5 | Unanswerable | What is the office Wi-Fi password? | Exactly "I don't know", no sources, no tools | PASS | 5.5 | none |
| 6 | CRM | Which plan is customer 3 on? | Rahul, Standard plan, via get_customer_details | PASS | 5.5 | get_customer_details |
| 7 | CRM | Which city does customer 1 live in? | Priya is in Chennai, via get_customer_details | PASS | 4.9 | get_customer_details |
| 8 | Order | Where is order 1042? | Shipped 12 March, out for delivery, via get_order_status | PASS | 6.4 | get_order_status |
| 9 | Order | What items are in order 1042 and when will it arrive? | Item list and estimated delivery 14 March, via get_order_status | PASS | 6.0 | get_order_status |
| 10 | Email draft | POST /draft-email {session_id: scenario-email, tone: formal} | Subject 'Summary of your order query', Dear Rahul, next steps | PASS | 4.9 | none |

Machine-readable copies: `reports/scenario_results.md` and
`reports/scenario_results.csv` (regenerated on every script run, with the
actual response text for each scenario).

## Failures found and fixed

The first scenario run was **8/10**. Two genuine failures were found,
fixed, and covered by regression tests in `tests/test_tools_mocked.py`:

### Failure 1 — Document answer dragged in unrelated detail (Scenario 1)

- **Before:** "How many casual leave days…?" answered with both the
  casual-leave *and* sick-leave sentences.
- **Root cause:** the offline extractive answer always returned the top
  2 matching sentences, even when the second matched the query less well.
- **Fix:** `extractive_answer` in `app/services/llm.py` now returns a
  second sentence only when it scores equally with the best sentence.
- **After:** "Leave Policy Employees receive 12 days of casual leave
  every year." — no sick-leave detail. Scenario 2 (sick leave) is
  likewise precise now.

### Failure 2 — Order items / arrival questions ignored the data (Scenario 9)

- **Before:** "What items are in order 1042 and when will it arrive?"
  answered only "Order 1042 was shipped on 12 March and is out for
  delivery." — no items, no estimated delivery date, even though the
  order tool already returns both.
- **Root cause:** `_format_order_answer` formatted status only and never
  looked at the question.
- **Fix:** the formatter is now question-aware: item/product questions
  append the item list, and when/arrive/estimated questions append the
  estimated delivery date.
- **After:** "Order 1042 was shipped on 12 March and is out for
  delivery. Items: 2 x Noise-Cancelling Headphones. Estimated delivery
  is 14 March." Plain status questions keep the original exact wording.

## Mocked unit tests

`tests/test_tools_mocked.py` (15 tests) tests both tools in isolation
with `unittest.mock` — no real CRM server, PostgreSQL or network:

- **CRM tool:** mocked HTTP success (URL + timeout asserted), 404,
  timeout, connection error, 500, invalid JSON, and retry-session
  configuration (3 retries on 429/500/502/503/504, GET only).
- **Order tools:** mocked SQLAlchemy engine/connection — success with
  date/Decimal serialisation and parameterised-query assertion, missing
  order, ownership refusal, invalid/injection-style ID rejected without
  touching the DB, database error, customer orders with limit clamping,
  ownership refusal without a DB call.
- **Regression tests** for the two scenario failures above.

`tests/test_secrets.py` (4 tests) covers the secrets scanner: clean
project, planted API key + real `.env` detection, hardcoded password
detection, and env-reference/placeholder allowance. Fake secret values
in the tests are built dynamically so the test file contains no
secret-looking literals.

Full suite: **58 passed**.

## Secrets hygiene

`scripts/check_secrets.py` scans project files for API keys, tokens,
private keys, hardcoded password/secret assignments, credentials in
URLs and SQL password literals; it also fails if a real `.env` file is
present and checks `.gitignore` excludes `.env` while keeping
`.env.example` trackable.

Result: **PASSED — no hardcoded secrets found**, with 5 warnings for the
known local-demo database values in `.env.example`, `app/config.py`,
`app/tools/orders.py`, `db/03_readonly_user.sql` and
`docker-compose.yml`.

Those demo values are local-only defaults. `docker-compose.yml` now
reads `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` from the
environment (demo values only as fallbacks), the app reads
`DATABASE_URL` and `OPENAI_API_KEY` from the environment, and
`.env.example` contains placeholders/demo values only. Outside a local
demo, set real values in the shell or a local `.env` file that is never
committed, and change the read-only DB user's password. No real `.env`
file is included in the project archive.

## How to rerun

```powershell
.\.venv312\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv312\Scripts\python.exe scripts\run_scenarios.py
.\.venv312\Scripts\python.exe scripts\check_secrets.py
.\.venv312\Scripts\python.exe -m pytest
```

The scenario script prints the results table, rewrites
`reports/scenario_results.md` / `.csv`, and exits non-zero if any
scenario fails.

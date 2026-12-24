# Integrated AI Assistant

FastAPI backend with RAG over uploaded PDF and Word files.

## Task 1 — Document ingestion

- `POST /documents` accepts `.pdf` and `.docx` files and rejects other types
  with HTTP `415`.
- Text is extracted with PyMuPDF for PDF and python-docx for Word.
- Text is chunked, embedded, and stored in Chroma with file name and page
  metadata.
- The response contains the document ID and number of chunks.
- `GET /documents` lists uploaded documents.

## Task 2 — Question answering

- `POST /chat` accepts:

```json
{"message": "How many casual leave days do employees receive?", "session_id": "demo-1"}
```

- The top chunks are retrieved from Chroma and used to build a grounded
  prompt.
- The response contains the answer and sources with file name and page:

```json
{
  "answer": "Employees receive 12 days of casual leave every year.",
  "sources": [{"file": "policy.pdf", "page": 1}]
}
```

- The last 5 messages of each session are kept in memory, so follow-up
  questions can use the previous question as context.
- If no relevant chunk is found, the answer is `I don't know` and sources are
  empty.
- Request and response bodies are validated with Pydantic models.

### Bonus — Streaming

`POST /chat/stream` accepts the same request body and streams the answer with
Server-Sent Events:

```text
event: token
data: {"token": "Employees "}

event: sources
data: {"sources": [{"file": "policy.pdf", "page": 1}]}

event: done
data: {}
```

## Task 3 — Mock CRM tool

A second FastAPI app, `crm_app`, serves five mock customers:

```text
GET /customers/{id}
```

It returns `id`, `name`, `plan`, `email`, and `city`, or HTTP `404` for an
unknown customer.

The assistant defines `get_customer_details(customer_id)` in
`app/tools/customer.py`. It calls the CRM with `requests`, a retry session
(3 retries for temporary HTTP errors), and a timeout. CRM `404`, timeout, and
connection errors are returned to the model as clean error messages instead
of exceptions.

The tool is part of the same `POST /chat` flow. When an LLM API key is
configured, the model receives the tool definition and decides whether to
call it. Without an API key, clear customer questions are routed to the same
tool by an offline fallback, so the demo still works.

Example:

```text
User: Which plan is customer 3 on?
Tool: get_customer_details(3)
Assistant: Customer 3 (Rahul) is on the Standard plan.
```

Run the mock CRM on port 8001 in one terminal:

```powershell
.\.venv312\Scripts\python.exe -m uvicorn crm_app.main:app --port 8001 --reload
```

Then run the assistant on port 8000 in a second terminal:

```powershell
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

The assistant reads the CRM address from `CRM_BASE_URL`, which defaults to
`http://127.0.0.1:8001`.

## Task 4 — PostgreSQL order database tool

PostgreSQL tables `orders` and `order_items` are defined in
`db/01_schema.sql`, loaded with 20 sample orders (IDs 1023–1042) by
`db/02_seed.sql`, and exposed to the assistant through the read-only
`assistant_readonly` user created by `db/03_readonly_user.sql`. That user has
`SELECT` permission only.

Safe tools in `app/tools/orders.py`:

- `get_order_status(order_id)`
- `get_customer_orders(customer_id)`

Both use parameterised SQLAlchemy queries. The LLM may only choose a tool
and its numeric parameters; it never writes SQL. The tools are part of the
same `POST /chat` flow as the document RAG and CRM tool.

Example:

```text
User: Where is order 1042?
Tool: get_order_status(1042)
Assistant: Order 1042 was shipped on 12 March and is out for delivery.
```

### Bonus — ownership rule

When `logged_in_customer_id` is present, the assistant refuses to reveal
another customer's orders. Ownership is also enforced inside the
`get_order_status` query. The request field is a demo stand-in for an
authenticated user; in production, take the customer ID from the auth token
or session, never from the request body.

### Run PostgreSQL

Start the database (schema, seed data and read-only user are created on first
start):

```powershell
docker compose up -d
```

Then run the mock CRM on port 8001 and the assistant on port 8000 as in
Task 3. The assistant connects with `DATABASE_URL`, which defaults to the
read-only user.

Five test questions for `/chat`:

```text
Where is order 1042?
What is the status of order 1023?
Show orders for customer 3
Show my orders            (with logged_in_customer_id: 3)
Show orders for customer 1 (with logged_in_customer_id: 3 — refused)
```

## Day 5 Task 1 — Email draft feature

`POST /draft-email` reads the conversation history of a session and returns
a polite summary email **draft** as structured JSON validated by Pydantic:

```json
{"subject": "Summary of your order query", "body": "Dear Rahul, ..."}
```

The body greets the recipient, lists the key points from the conversation,
and ends with next steps. The recipient name is inferred from the
conversation when possible, or can be given explicitly with
`recipient_name`.

**Draft-only safety:** the email is never sent. There is no SMTP or
mail-sending code in the project; the endpoint only returns the draft text.

Request fields:

- `session_id` (required) — a session with existing `/chat` history.
  Unknown or empty sessions return HTTP `404`.
- `tone` — `formal` (default) or `friendly`. Any other value returns
  HTTP `422`.
- `recipient_name` (optional) — overrides the inferred recipient.

With `OPENAI_API_KEY` set, the draft is generated as structured JSON
(`response_format` JSON schema) and validated with Pydantic; invalid model
output falls back to the offline summariser. Without a key, a deterministic
offline summariser builds the draft from the session history.

### Example 1 — order conversation, formal tone

First chat in a session:

```text
POST /chat  {"message": "Hi, I am Rahul. Where is order 1042?", "session_id": "order-session"}
POST /chat  {"message": "When will it arrive?", "session_id": "order-session"}
```

Then request the draft:

```json
{"session_id": "order-session", "tone": "formal"}
```

Response:

```json
{
  "subject": "Summary of your order query",
  "body": "Dear Rahul,\n\nThank you for contacting us. Here is a summary of our conversation:\n\n- Order 1042 was shipped on 12 March and is out for delivery.\n- Order 1042 is estimated to be delivered on 14 March.\n\nNext steps: Please let us know if the order has not arrived by the estimated delivery date, or if you need any further help with it.\n\nKind regards,\nCustomer Support Team"
}
```

### Example 2 — leave conversation, friendly tone

First chat in a different session (after uploading `examples/policy.pdf`):

```text
POST /chat  {"message": "How many casual leave days do employees receive?", "session_id": "leave-session"}
POST /chat  {"message": "Do they carry forward to the next year?", "session_id": "leave-session"}
```

Then request the draft:

```json
{"session_id": "leave-session", "tone": "friendly", "recipient_name": "Meera"}
```

Response:

```json
{
  "subject": "Summary of your leave query",
  "body": "Hi Meera,\n\nThanks for chatting with us! Here's a quick recap of what we covered:\n\n- Employees receive 12 days of casual leave every year.\n- Casual leave does not carry forward to the next year.\n\nNext steps: Please let us know if you would like any help planning or applying for your leave.\n\nThanks again, and just reply here if you need anything else.\n\nBest wishes,\nCustomer Support Team"
}
```

## Day 5 Task 2 — HTML / React frontend

A plain HTML + CSS + JavaScript chat page (no build step) is served by
FastAPI from `app/static/`:

- `GET /` returns the chat page; `GET /health` still returns
  `{"status": "ok"}` and the API docs remain at `/docs`.
- Message box and message list, with example question chips.
- **Choose file / Upload** button uploads a PDF or Word file with
  `fetch` + `FormData` to `POST /documents` and shows the upload status
  (file name and chunk count). Wrong file types show a friendly error.
- Answers show their **Sources** (file and page) underneath.
- **Draft email** button (with a formal/friendly tone selector) calls
  `POST /draft-email` for the current session and shows the subject and
  body in an editable text area. It is a draft only — there is no send
  button and the email is never sent. A Copy draft button is included.
- A loading spinner with disabled buttons is shown while requests run,
  and network/server errors appear in a friendly error banner.
- Message text is rendered with `textContent`, never `innerHTML`, so
  chat text cannot inject HTML into the page.
- The browser keeps a stable `session_id` in `localStorage`, so the
  chat history and the email draft refer to the same conversation.
  History is in memory on the server and is lost when it restarts.

### Bonus — "How I got this" panel

`POST /chat` now also returns `tool_calls`, for example:

```json
{
  "answer": "Order 1042 was shipped on 12 March and is out for delivery.",
  "sources": [],
  "tool_calls": [
    {
      "name": "get_order_status",
      "arguments": {"order_id": 1042},
      "status": "ok",
      "result_summary": "Order 1042 is out for delivery."
    }
  ]
}
```

Document answers return an empty `tool_calls` list. Only the tool name,
its numeric arguments and a short result summary are exposed — never raw
database rows. In the chat page, each tool answer has a collapsible
**How I got this** panel listing the tool calls used. The streaming
endpoint includes `tool_calls` in its final `sources` event too.

### CORS

CORS is enabled with an explicit origin list from the `CORS_ORIGINS`
environment variable (comma-separated). When it is unset, only local
development origins are allowed:

```text
http://localhost:8000, http://127.0.0.1:8000,
http://localhost:5173, http://127.0.0.1:5173,
http://localhost:3000, http://127.0.0.1:3000
```

In production, set `CORS_ORIGINS` to your real frontend origin only,
for example `CORS_ORIGINS=https://app.example.com`. Never allow every
origin (`*`) in production; the app rejects a wildcard value at startup.

### Run and screenshot flow

Start PostgreSQL, the mock CRM and the assistant (see Task 3/4 above):

```powershell
docker compose up -d
.\.venv312\Scripts\python.exe -m uvicorn crm_app.main:app --port 8001 --reload
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

Then open <http://127.0.0.1:8000/> in the browser and:

1. **Upload screen:** click **Choose file**, select
   `examples/policy.pdf`, click **Upload**, and screenshot the
   "Uploaded policy.pdf (... chunks)" status.
2. **Chat screen:** ask `How many casual leave days do employees
   receive?` (answer shows Sources: policy.pdf, page 1), then ask
   `Where is order 1042?` and open the **How I got this** panel under
   the answer. Screenshot the chat.
3. **Email draft screen:** choose a tone and click **Draft email**;
   screenshot the draft subject and body in the text area.

## Day 5 Task 3 — End-to-end testing

Scenario script with 10 scenarios (3 document, 2 unanswerable, 2 CRM,
2 order, 1 email draft). It runs the app in-process with test doubles,
so no Docker, PostgreSQL, CRM server or API key is needed. It records
pass/fail, response time and tools used, prints a results table, writes
`reports/scenario_results.md` and `reports/scenario_results.csv`, and
exits non-zero on failure:

```powershell
.\.venv312\Scripts\python.exe scripts\run_scenarios.py
```

Mocked unit tests for the CRM and order tools live in
`tests/test_tools_mocked.py` (no real HTTP or PostgreSQL), and the
secrets hygiene check scans for hardcoded keys/passwords and a real
`.env` file:

```powershell
.\.venv312\Scripts\python.exe scripts\check_secrets.py
.\.venv312\Scripts\python.exe -m pytest
```

Full results, including the 2 failures found by the first scenario run
(8/10) and their fixes, are in `reports/test_report.md`. The database
passwords in `docker-compose.yml`, `db/03_readonly_user.sql` and the
default `DATABASE_URL` are local-demo values only — set
`POSTGRES_PASSWORD` / `DATABASE_URL` in the environment anywhere else,
and never commit a real `.env` file.

## LLM configuration

If `OPENAI_API_KEY` is set, answers are generated with the configured
OpenAI-compatible chat model using the grounded prompt. Without an API key,
the app uses an extractive fallback from the retrieved chunks, so the demo
still runs offline after the embedding model has been downloaded.

See `.env.example` for the available settings. Load the variables in your
shell before starting Uvicorn.

## Setup

Use Python 3.12 for this project.

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r requirements.txt
.\.venv312\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

If you already ingested documents with the Task 1 version, upload them again
with this version so page metadata is stored for sources. For the sample
below, use a fresh `data/chroma` folder or re-upload `examples/policy.pdf`.

## Screenshot demo

1. In `/docs`, use `POST /documents` to upload `examples/policy.pdf`.
2. Use `POST /chat` with session ID `demo-1` for these three questions:

```text
How many casual leave days do employees receive?
How many sick leave days do employees receive?
Do they carry forward to the next year?
```

The third question is the follow-up question. Take the submission screenshot
showing the three questions and responses in `/docs`.

## Tests

```powershell
.\.venv312\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv312\Scripts\python.exe -m pytest
```

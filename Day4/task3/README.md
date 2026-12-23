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

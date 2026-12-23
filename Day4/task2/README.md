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

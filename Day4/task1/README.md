# Integrated AI Assistant

Weekly Project — Part 1: a FastAPI backend with RAG document ingestion over
uploaded PDF and Word files.

Task 1 implements the upload and ingestion pipeline:

1. Accept a PDF (`.pdf`) or Word (`.docx`) upload.
2. Reject every other file type with HTTP `415`.
3. Extract text with PyMuPDF for PDF and python-docx for Word.
4. Split the text into overlapping chunks.
5. Embed the chunks and store them in Chroma with the file name in metadata.
6. Return the document ID and the number of chunks created.
7. List uploaded documents.

## Project structure

```text
integrated-ai-assistant/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── schemas.py
│   ├── routers/
│   │   └── documents.py
│   └── services/
│       ├── chunking.py
│       ├── document_parser.py
│       ├── embeddings.py
│       └── vector_store.py
├── tests/
│   └── test_documents.py
├── .env.example
├── requirements.txt
└── requirements-dev.txt
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

On Windows, activate the virtual environment with:

```powershell
.venv\Scripts\Activate.ps1
```

The API documentation is available at `http://127.0.0.1:8000/docs`.

By default, Chroma data is stored in `./data/chroma`, and Chroma's default
MiniLM embedding model is used. The model is downloaded on first use. Copy
`.env.example` to `.env` if you want to change the storage path, collection,
embedding provider, or chunk settings, then load those variables in your shell
before starting Uvicorn.

## API

### Upload a document

```bash
curl -X POST http://127.0.0.1:8000/documents \
  -F "file=@policy.pdf"
```

Example response (`201 Created`):

```json
{"id": "d1", "chunks": 64}
```

The real ID is a UUID, and the chunk count depends on the document length.

Uploading an unsupported file, such as `image.png`, returns `415`.

### List documents

```bash
curl http://127.0.0.1:8000/documents
```

Example response:

```json
[{"id": "d1", "name": "policy.pdf"}]
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a temporary Chroma database and an offline hashing embedding,
so they do not download the production embedding model.

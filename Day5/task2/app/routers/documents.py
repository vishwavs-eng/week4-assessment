import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.schemas import DocumentSummary, DocumentUploadResponse
from app.services.chunking import chunk_text
from app.services.document_parser import (
    SUPPORTED_EXTENSIONS,
    DocumentParseError,
    UnsupportedDocumentType,
    extract_pages,
)
from app.services.vector_store import (
    DocumentVectorStore,
    StoredChunk,
    get_vector_store,
)

router = APIRouter(tags=["documents"])


@router.post(
    "/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    vector_store: DocumentVectorStore = Depends(get_vector_store),
) -> DocumentUploadResponse:
    file_name = Path(file.filename or "").name
    if Path(file_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF (.pdf) and Word (.docx) files are supported.",
        )

    data = await file.read()
    if not data:
        raise HTTPException(
            status_code=422,
            detail="The uploaded file is empty.",
        )

    try:
        pages = extract_pages(file_name, data)
    except UnsupportedDocumentType as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except DocumentParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    chunks: list[StoredChunk] = []
    for page in pages:
        for text in chunk_text(
            page.text,
            chunk_size=vector_store.settings.chunk_size,
            chunk_overlap=vector_store.settings.chunk_overlap,
        ):
            chunks.append(StoredChunk(text=text, page=page.page))

    if not chunks:
        raise HTTPException(
            status_code=422,
            detail="No extractable text was found in the uploaded file.",
        )

    document_id = str(uuid.uuid4())
    stored_chunks = vector_store.add_document(document_id, file_name, chunks)
    return DocumentUploadResponse(id=document_id, chunks=stored_chunks)


@router.get("/documents", response_model=list[DocumentSummary])
def list_documents(
    vector_store: DocumentVectorStore = Depends(get_vector_store),
) -> list[DocumentSummary]:
    return [
        DocumentSummary(**document)
        for document in vector_store.list_documents()
    ]

from io import BytesIO

import pymupdf
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.services.vector_store import DocumentVectorStore, get_vector_store


@pytest.fixture()
def client_and_store(tmp_path):
    settings = Settings(
        chroma_path=str(tmp_path / "chroma"),
        collection_name="test_documents",
        embedding_provider="hashing",
        chunk_size=120,
        chunk_overlap=20,
    )
    store = DocumentVectorStore(settings)
    app.dependency_overrides[get_vector_store] = lambda: store

    with TestClient(app) as client:
        yield client, store

    app.dependency_overrides.clear()


def make_pdf(text: str) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data


def make_docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_upload_pdf_and_list_documents(client_and_store):
    client, store = client_and_store
    pdf = make_pdf("Company policy " * 30)

    response = client.post(
        "/documents",
        files={"file": ("policy.pdf", pdf, "application/pdf")},
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "chunks"}
    assert body["chunks"] >= 1

    list_response = client.get("/documents")
    assert list_response.status_code == 200
    assert list_response.json() == [{"id": body["id"], "name": "policy.pdf"}]

    stored = store.collection.get(include=["metadatas"])
    assert stored["metadatas"]
    assert all(
        metadata["file_name"] == "policy.pdf"
        for metadata in stored["metadatas"]
    )


def test_upload_docx(client_and_store):
    client, _ = client_and_store
    docx = make_docx("Employee handbook " * 30)

    response = client.post(
        "/documents",
        files={
            "file": (
                "handbook.docx",
                docx,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert response.status_code == 201
    assert response.json()["chunks"] >= 1


def test_reject_unsupported_file_type(client_and_store):
    client, _ = client_and_store

    response = client.post(
        "/documents",
        files={"file": ("image.png", b"not an image", "image/png")},
    )

    assert response.status_code == 415

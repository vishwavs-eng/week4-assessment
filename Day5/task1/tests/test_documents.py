from io import BytesIO

import pymupdf
from docx import Document


def make_pdf(pages: list[str]) -> bytes:
    document = pymupdf.open()
    for text in pages:
        page = document.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), text)
    data = document.tobytes()
    document.close()
    return data


def test_upload_pdf_and_list_documents(client_and_store):
    client, store, _ = client_and_store
    pdf = make_pdf(["Company policy. Employees receive casual leave."])

    response = client.post(
        "/documents",
        files={"file": ("policy.pdf", pdf, "application/pdf")},
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "chunks"}
    assert body["chunks"] >= 1
    assert client.get("/documents").json() == [
        {"id": body["id"], "name": "policy.pdf"}
    ]

    stored = store.collection.get(include=["metadatas"])
    assert stored["metadatas"][0]["file_name"] == "policy.pdf"
    assert stored["metadatas"][0]["page"] == 1


def test_upload_docx(client_and_store):
    client, _, _ = client_and_store
    document = Document()
    document.add_paragraph("Employee handbook. Working hours are 9 to 6.")
    buffer = BytesIO()
    document.save(buffer)

    response = client.post(
        "/documents",
        files={
            "file": (
                "handbook.docx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201


def test_reject_unsupported_file_type(client_and_store):
    client, _, _ = client_and_store
    response = client.post(
        "/documents",
        files={"file": ("image.png", b"not an image", "image/png")},
    )
    assert response.status_code == 415

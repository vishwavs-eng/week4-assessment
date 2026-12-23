from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document

SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


class UnsupportedDocumentType(ValueError):
    pass


class DocumentParseError(ValueError):
    pass


def extract_text(file_name: str, data: bytes) -> str:
    extension = Path(file_name).suffix.lower()

    if extension == ".pdf":
        return _extract_pdf_text(data)
    if extension == ".docx":
        return _extract_docx_text(data)

    raise UnsupportedDocumentType(
        "Only PDF (.pdf) and Word (.docx) files are supported."
    )


def _extract_pdf_text(data: bytes) -> str:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            return "\n".join(page.get_text("text") for page in document).strip()
    except Exception as exc:
        raise DocumentParseError("Could not read the uploaded PDF file.") from exc


def _extract_docx_text(data: bytes) -> str:
    try:
        document = Document(BytesIO(data))
    except Exception as exc:
        raise DocumentParseError("Could not read the uploaded Word file.") from exc

    parts = [paragraph.text for paragraph in document.paragraphs]

    # Include table content as well as normal paragraphs.
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)

    return "\n".join(part.strip() for part in parts if part.strip())

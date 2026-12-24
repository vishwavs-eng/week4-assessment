from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document

SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


class UnsupportedDocumentType(ValueError):
    pass


class DocumentParseError(ValueError):
    pass


@dataclass(frozen=True)
class PageText:
    page: int
    text: str


def extract_pages(file_name: str, data: bytes) -> list[PageText]:
    extension = Path(file_name).suffix.lower()
    if extension == ".pdf":
        return _extract_pdf_pages(data)
    if extension == ".docx":
        return [PageText(page=1, text=_extract_docx_text(data))]
    raise UnsupportedDocumentType(
        "Only PDF (.pdf) and Word (.docx) files are supported."
    )


def _extract_pdf_pages(data: bytes) -> list[PageText]:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            return [
                PageText(page=index + 1, text=page.get_text("text").strip())
                for index, page in enumerate(document)
            ]
    except Exception as exc:
        raise DocumentParseError("Could not read the uploaded PDF file.") from exc


def _extract_docx_text(data: bytes) -> str:
    try:
        document = Document(BytesIO(data))
    except Exception as exc:
        raise DocumentParseError("Could not read the uploaded Word file.") from exc

    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(part.strip() for part in parts if part.strip())

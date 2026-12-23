from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    id: str
    chunks: int


class DocumentSummary(BaseModel):
    id: str
    name: str

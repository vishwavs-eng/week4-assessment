from pydantic import BaseModel, Field


class DocumentUploadResponse(BaseModel):
    id: str
    chunks: int


class DocumentSummary(BaseModel):
    id: str
    name: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    session_id: str = Field(min_length=1)


class Source(BaseModel):
    file: str
    page: int


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]

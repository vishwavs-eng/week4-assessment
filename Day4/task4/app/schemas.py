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
    # Demo stand-in for the authenticated user's customer ID. In production,
    # take this from the auth token/session, never from the request body.
    logged_in_customer_id: int | None = Field(default=None, gt=0)


class Source(BaseModel):
    file: str
    page: int


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]

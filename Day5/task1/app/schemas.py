from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class EmailTone(str, Enum):
    FORMAL = "formal"
    FRIENDLY = "friendly"


class DraftEmailRequest(BaseModel):
    session_id: str = Field(min_length=1)
    tone: EmailTone = EmailTone.FORMAL
    recipient_name: str | None = Field(default=None, min_length=1)

    @field_validator("recipient_name")
    @classmethod
    def _strip_recipient_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("recipient_name must not be blank")
        return value


class DraftEmailResponse(BaseModel):
    """Structured email draft. Draft only — it is never sent."""

    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)

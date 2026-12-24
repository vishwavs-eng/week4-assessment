from enum import Enum

from typing import Any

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


class ToolCallInfo(BaseModel):
    """One tool the assistant used, shown in the 'How I got this' panel.

    Only the tool name, its (numeric) arguments and a short result summary
    are exposed — never raw database rows or secrets.
    """

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str
    result_summary: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    tool_calls: list[ToolCallInfo] = Field(default_factory=list)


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

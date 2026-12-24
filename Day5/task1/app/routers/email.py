from fastapi import APIRouter, Depends, HTTPException

from app.schemas import DraftEmailRequest, DraftEmailResponse
from app.services.conversation import ConversationStore, get_conversation_store
from app.services.email_draft import generate_email_draft
from app.services.vector_store import DocumentVectorStore, get_vector_store

router = APIRouter(tags=["email"])


@router.post("/draft-email", response_model=DraftEmailResponse)
def draft_email(
    request: DraftEmailRequest,
    conversations: ConversationStore = Depends(get_conversation_store),
    vector_store: DocumentVectorStore = Depends(get_vector_store),
) -> DraftEmailResponse:
    """Return a summary email draft for a session. Never sends the email."""
    history = conversations.get_history(request.session_id)
    if not history:
        raise HTTPException(
            status_code=404,
            detail="No conversation history found for this session.",
        )
    return generate_email_draft(
        vector_store.settings,
        history,
        tone=request.tone,
        recipient_name=request.recipient_name,
    )

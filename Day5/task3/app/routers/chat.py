import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.schemas import ChatRequest, ChatResponse
from app.services.chat_service import ChatService
from app.services.conversation import ConversationStore, get_conversation_store
from app.services.llm import LLMRequestError
from app.services.vector_store import DocumentVectorStore, get_vector_store

router = APIRouter(tags=["chat"])


def get_chat_service(
    vector_store: DocumentVectorStore = Depends(get_vector_store),
    conversations: ConversationStore = Depends(get_conversation_store),
) -> ChatService:
    return ChatService(vector_store, conversations)


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    try:
        answer, sources, tool_calls = service.answer(
            request.message,
            request.session_id,
            logged_in_customer_id=request.logged_in_customer_id,
        )
    except LLMRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ChatResponse(answer=answer, sources=sources, tool_calls=tool_calls)


@router.post("/chat/stream")
def chat_stream(
    request: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> StreamingResponse:
    def events():
        try:
            for token, sources in service.stream(
                request.message,
                request.session_id,
                logged_in_customer_id=request.logged_in_customer_id,
            ):
                if token is not None:
                    data = json.dumps({"token": token})
                    yield f"event: token\ndata: {data}\n\n"
                else:
                    source_list, tool_calls = sources or ([], [])
                    data = json.dumps(
                        {
                            "sources": [
                                source.model_dump() for source in source_list
                            ],
                            "tool_calls": [
                                call.model_dump() for call in tool_calls
                            ],
                        }
                    )
                    yield f"event: sources\ndata: {data}\n\n"
            yield "event: done\ndata: {}\n\n"
        except LLMRequestError as exc:
            data = json.dumps({"detail": str(exc)})
            yield f"event: error\ndata: {data}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

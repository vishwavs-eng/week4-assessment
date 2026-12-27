"""Mini Support Assistant API (Task 4 integration).

Endpoints:
- GET  /health    service status + whether an LLM key is configured
- POST /ask       RAG over the product manual: {answer, sources: [{page}]}
- POST /classify  ticket classification with the best prompt (v2)
- POST /extract   structured TicketInfo extraction with validation retry
- POST /chat      tools + RAG combined: customer/order questions go to the
                  tool-calling path (the model decides when a key is set;
                  deterministic routing offline), product questions go to RAG.
"""
import re

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.classifier import classify_ticket
from app.config import Settings
from app.extraction import extract_ticket_info
from app.rag import RagAssistant
from app.tools import answer_with_tools

_TOOL_QUESTION = re.compile(
    r"\b(customer|order)\s*(id\s*)?#?\d+\b", re.IGNORECASE
)


class AskRequest(BaseModel):
    question: str = Field(min_length=1)


class ClassifyRequest(BaseModel):
    ticket: str = Field(min_length=1)
    version: str = "v2"


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Mini Support Assistant")
    _rag: dict = {}

    def rag() -> RagAssistant:
        # Built lazily so importing the app / /health / /classify do not
        # trigger the embedding model download; first /ask builds the index.
        if "assistant" not in _rag:
            _rag["assistant"] = RagAssistant(settings=settings)
        return _rag["assistant"]

    @app.get("/health")
    def health():
        return {"status": "ok", "llm_configured": settings.has_api_key}

    @app.post("/ask")
    def ask(request: AskRequest):
        return rag().ask(request.question)

    @app.post("/classify")
    def classify(request: ClassifyRequest):
        category = classify_ticket(request.ticket, version=request.version,
                                   settings=settings)
        return {"category": category, "prompt_version": request.version}

    @app.post("/extract")
    def extract(request: ExtractRequest):
        result = extract_ticket_info(request.text, settings=settings)
        ticket = result.get("ticket")
        return {
            "ok": result["ok"],
            "ticket": ticket.model_dump() if hasattr(ticket, "model_dump") else ticket,
            "attempts": result["attempts"],
            "errors": result["errors"],
        }

    @app.post("/chat")
    def chat(request: ChatRequest):
        if _TOOL_QUESTION.search(request.message):
            result = answer_with_tools(request.message, settings=settings,
                                       db_path=settings.sqlite_path)
            return {
                "answer": result["answer"],
                "sources": [],
                "tool_calls": result["tool_calls"],
            }
        result = rag().ask(request.message)
        return {
            "answer": result["answer"],
            "sources": result["sources"],
            "tool_calls": [],
        }

    return app


app = create_app()

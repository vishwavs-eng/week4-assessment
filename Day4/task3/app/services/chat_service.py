import re
from dataclasses import dataclass
from typing import Any

from app.schemas import Source
from app.services.conversation import ConversationStore, Message
from app.services.llm import (
    extractive_answer,
    generate_answer_with_tools,
    stream_answer,
)
from app.services.vector_store import DocumentVectorStore, RetrievedChunk
from app.tools.customer import get_customer_details

FOLLOW_UP_WORDS = {
    "it", "that", "this", "they", "them", "those", "these", "he", "she",
}
CUSTOMER_FIELDS = {"plan", "email", "city", "name", "details", "customer"}


@dataclass(frozen=True)
class PreparedChat:
    question: str
    retrieval_query: str
    chunks: list[RetrievedChunk]
    sources: list[Source]
    history: list[Message]


class ChatService:
    def __init__(
        self,
        vector_store: DocumentVectorStore,
        conversations: ConversationStore,
    ) -> None:
        self.vector_store = vector_store
        self.conversations = conversations
        self.settings = vector_store.settings

    def prepare(self, message: str, session_id: str) -> PreparedChat:
        history = self.conversations.get_history(session_id)
        retrieval_query = self._retrieval_query(message, history)
        results = self.vector_store.search(retrieval_query, self.settings.top_k)
        chunks = [
            chunk
            for chunk in results
            if chunk.distance <= self.settings.relevance_threshold
        ]

        sources: list[Source] = []
        seen: set[tuple[str, int]] = set()
        for chunk in chunks:
            key = (chunk.file_name, chunk.page)
            if key not in seen:
                seen.add(key)
                sources.append(Source(file=chunk.file_name, page=chunk.page))

        return PreparedChat(
            question=message,
            retrieval_query=retrieval_query,
            chunks=chunks,
            sources=sources if chunks else [],
            history=history,
        )

    def answer(self, message: str, session_id: str) -> tuple[str, list[Source]]:
        prepared = self.prepare(message, session_id)
        answer, sources = self._answer_prepared(prepared)
        self.conversations.add_exchange(session_id, message, answer)
        return answer, sources

    def stream(self, message: str, session_id: str):
        prepared = self.prepare(message, session_id)

        # Tool answers are produced first, then streamed to the client as SSE.
        if self.settings.openai_api_key or self._customer_id(prepared) is not None:
            answer, sources = self._answer_prepared(prepared)
            tokens = iter(re.findall(r"\S+\s*", answer))
        elif not prepared.chunks:
            sources = []
            tokens = iter(["I don't know"])
        else:
            sources = prepared.sources
            tokens = stream_answer(
                self.settings,
                prepared.question,
                prepared.retrieval_query,
                prepared.chunks,
                prepared.history,
            )

        parts: list[str] = []
        for token in tokens:
            parts.append(token)
            yield token, None

        answer = "".join(parts).strip() or "I don't know"
        self.conversations.add_exchange(session_id, message, answer)
        yield None, sources

    def _answer_prepared(
        self, prepared: PreparedChat
    ) -> tuple[str, list[Source]]:
        if self.settings.openai_api_key:
            # The LLM decides whether to call get_customer_details.
            answer, tool_used = generate_answer_with_tools(
                self.settings,
                prepared.question,
                prepared.chunks,
                prepared.history,
                self._get_customer_details,
            )
            return answer, [] if tool_used else prepared.sources

        # Offline fallback: route clear customer questions to the same tool,
        # so the demo works without an LLM API key.
        customer_id = self._customer_id(prepared)
        if customer_id is not None:
            result = self._get_customer_details(customer_id)
            return self._format_customer_answer(prepared.question, result), []

        if not prepared.chunks:
            return "I don't know", []

        return (
            extractive_answer(prepared.retrieval_query, prepared.chunks),
            prepared.sources,
        )

    def _get_customer_details(self, customer_id: int) -> dict[str, Any]:
        return get_customer_details(
            customer_id,
            base_url=self.settings.crm_base_url,
            timeout=self.settings.crm_timeout,
        )

    @staticmethod
    def _customer_id(prepared: PreparedChat) -> int | None:
        message = prepared.question.lower()
        match = re.search(r"customer\s*(?:id\s*)?#?\s*(\d+)", message)
        if match:
            return int(match.group(1))

        # Follow-up example: "What city is he in?" after asking about
        # customer 3 in the same session.
        words = set(re.findall(r"[a-z]+", message))
        if not (words & CUSTOMER_FIELDS and words & FOLLOW_UP_WORDS):
            return None

        for item in reversed(prepared.history):
            match = re.search(
                r"customer\s*(?:id\s*)?#?\s*(\d+)", item.content.lower()
            )
            if match:
                return int(match.group(1))
        return None

    @staticmethod
    def _format_customer_answer(
        question: str, result: dict[str, Any]
    ) -> str:
        if not result.get("ok"):
            return str(result.get("error", "The CRM service is unavailable."))

        customer = result["customer"]
        customer_id = customer["id"]
        name = customer["name"]
        lowered = question.lower()

        if "plan" in lowered:
            return (
                f"Customer {customer_id} ({name}) is on the "
                f"{customer['plan']} plan."
            )
        if "email" in lowered:
            return f"Customer {customer_id} ({name})'s email is {customer['email']}."
        if "city" in lowered or "where" in lowered:
            return f"Customer {customer_id} ({name}) is in {customer['city']}."
        if "name" in lowered:
            return f"Customer {customer_id}'s name is {name}."

        return (
            f"Customer {customer_id} is {name}, on the {customer['plan']} "
            f"plan, based in {customer['city']}. Email: {customer['email']}."
        )

    @staticmethod
    def _retrieval_query(message: str, history: list[Message]) -> str:
        previous_questions = [
            item.content for item in history if item.role == "user"
        ]
        if not previous_questions:
            return message

        words = re.findall(r"[a-z]+", message.lower())
        is_follow_up = (
            len(words) <= 7
            or bool(FOLLOW_UP_WORDS & set(words))
            or message.lower().startswith(("and ", "what about", "how about"))
        )
        if is_follow_up:
            return f"{previous_questions[-1]} {message}"
        return message

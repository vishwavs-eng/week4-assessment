import re
from dataclasses import dataclass

from app.schemas import Source
from app.services.conversation import ConversationStore, Message
from app.services.llm import generate_answer, stream_answer
from app.services.vector_store import DocumentVectorStore, RetrievedChunk

FOLLOW_UP_WORDS = {
    "it", "that", "this", "they", "them", "those", "these", "he", "she",
}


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
        if not prepared.chunks:
            answer = "I don't know"
        else:
            answer = generate_answer(
                self.settings,
                prepared.question,
                prepared.retrieval_query,
                prepared.chunks,
                prepared.history,
            )
        self.conversations.add_exchange(session_id, message, answer)
        return answer, prepared.sources

    def stream(self, message: str, session_id: str):
        prepared = self.prepare(message, session_id)
        if not prepared.chunks:
            tokens = iter(["I don't know"])
        else:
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
        yield None, prepared.sources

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

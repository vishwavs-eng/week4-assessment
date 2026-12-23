from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from threading import Lock


@dataclass(frozen=True)
class Message:
    role: str
    content: str


class ConversationStore:
    """Keeps only the last 5 messages for each session, in memory."""

    def __init__(self, max_messages: int = 5) -> None:
        self.max_messages = max_messages
        self._sessions: dict[str, deque[Message]] = defaultdict(
            lambda: deque(maxlen=max_messages)
        )
        self._lock = Lock()

    def get_history(self, session_id: str) -> list[Message]:
        with self._lock:
            return list(self._sessions.get(session_id, ()))

    def add_exchange(self, session_id: str, user_message: str, answer: str) -> None:
        with self._lock:
            history = self._sessions[session_id]
            history.append(Message(role="user", content=user_message))
            history.append(Message(role="assistant", content=answer))


@lru_cache
def get_conversation_store() -> ConversationStore:
    return ConversationStore(max_messages=5)

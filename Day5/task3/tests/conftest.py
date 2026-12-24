import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.services.conversation import ConversationStore, get_conversation_store
from app.services.vector_store import DocumentVectorStore, get_vector_store


@pytest.fixture()
def client_and_store(tmp_path):
    settings = Settings(
        chroma_path=str(tmp_path / "chroma"),
        collection_name="test_documents",
        embedding_provider="hashing",
        chunk_size=500,
        chunk_overlap=50,
        top_k=4,
        relevance_threshold=0.8,
    )
    store = DocumentVectorStore(settings)
    conversations = ConversationStore(max_messages=5)
    app.dependency_overrides[get_vector_store] = lambda: store
    app.dependency_overrides[get_conversation_store] = lambda: conversations

    with TestClient(app) as client:
        yield client, store, conversations

    app.dependency_overrides.clear()

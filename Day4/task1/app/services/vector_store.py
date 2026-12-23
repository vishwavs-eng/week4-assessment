from datetime import datetime, timezone
from functools import lru_cache

import chromadb

from app.config import Settings
from app.services.embeddings import get_embedding_function


class DocumentVectorStore:
    """Stores document chunks and their embeddings in Chroma."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = chromadb.PersistentClient(path=settings.chroma_path)
        self.collection = self.client.get_or_create_collection(
            name=settings.collection_name,
            embedding_function=get_embedding_function(settings.embedding_provider),
            metadata={"hnsw:space": "cosine"},
        )

    def add_document(
        self, document_id: str, file_name: str, chunks: list[str]
    ) -> int:
        uploaded_at = datetime.now(timezone.utc).isoformat()

        self.collection.add(
            ids=[f"{document_id}:{index}" for index in range(len(chunks))],
            documents=chunks,
            metadatas=[
                {
                    "document_id": document_id,
                    "file_name": file_name,
                    "chunk_index": index,
                    "uploaded_at": uploaded_at,
                }
                for index in range(len(chunks))
            ],
        )
        return len(chunks)

    def list_documents(self) -> list[dict[str, str]]:
        result = self.collection.get(include=["metadatas"])
        documents: dict[str, dict[str, str]] = {}

        for metadata in result.get("metadatas") or []:
            if not metadata:
                continue
            document_id = str(metadata.get("document_id", ""))
            file_name = str(metadata.get("file_name", ""))
            if not document_id or not file_name:
                continue

            documents.setdefault(
                document_id,
                {
                    "id": document_id,
                    "name": file_name,
                    "uploaded_at": str(metadata.get("uploaded_at", "")),
                },
            )

        ordered = sorted(
            documents.values(),
            key=lambda document: (document["uploaded_at"], document["name"]),
        )
        return [
            {"id": document["id"], "name": document["name"]}
            for document in ordered
        ]


@lru_cache
def get_vector_store() -> DocumentVectorStore:
    return DocumentVectorStore(Settings.from_env())

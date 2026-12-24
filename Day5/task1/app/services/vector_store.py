from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache

import chromadb

from app.config import Settings
from app.services.embeddings import get_embedding_function


@dataclass(frozen=True)
class StoredChunk:
    text: str
    page: int


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    file_name: str
    page: int
    distance: float
    document_id: str = ""


class DocumentVectorStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = chromadb.PersistentClient(path=settings.chroma_path)
        self.collection = self.client.get_or_create_collection(
            name=settings.collection_name,
            embedding_function=get_embedding_function(settings.embedding_provider),
            metadata={"hnsw:space": "cosine"},
        )

    def add_document(
        self, document_id: str, file_name: str, chunks: list[StoredChunk]
    ) -> int:
        uploaded_at = datetime.now(timezone.utc).isoformat()
        self.collection.add(
            ids=[f"{document_id}:{index}" for index in range(len(chunks))],
            documents=[chunk.text for chunk in chunks],
            metadatas=[
                {
                    "document_id": document_id,
                    "file_name": file_name,
                    "page": chunk.page,
                    "chunk_index": index,
                    "uploaded_at": uploaded_at,
                }
                for index, chunk in enumerate(chunks)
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
            if document_id and file_name:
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
        return [{"id": item["id"], "name": item["name"]} for item in ordered]

    def search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        if self.collection.count() == 0:
            return []

        result = self.collection.query(
            query_texts=[query],
            n_results=min(top_k, self.collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        chunks: list[RetrievedChunk] = []
        for text, metadata, distance in zip(documents, metadatas, distances):
            metadata = metadata or {}
            chunks.append(
                RetrievedChunk(
                    text=text or "",
                    file_name=str(metadata.get("file_name", "unknown")),
                    # Documents ingested before Task 2 may not have a page.
                    page=int(metadata.get("page", 1)),
                    distance=float(distance),
                    document_id=str(metadata.get("document_id", "")),
                )
            )
        return chunks


@lru_cache
def get_vector_store() -> DocumentVectorStore:
    return DocumentVectorStore(Settings.from_env())

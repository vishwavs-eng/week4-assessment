import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    chroma_path: str = "./data/chroma"
    collection_name: str = "documents"
    # "chroma" uses Chroma's default MiniLM embedding model.
    # "hashing" is a small offline embedding used by the tests.
    embedding_provider: str = "chroma"
    chunk_size: int = 1000
    chunk_overlap: int = 150

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            chroma_path=os.getenv("CHROMA_PATH", "./data/chroma"),
            collection_name=os.getenv("CHROMA_COLLECTION", "documents"),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", "chroma").lower(),
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "150")),
        )
        if settings.chunk_size <= 0:
            raise ValueError("CHUNK_SIZE must be greater than 0")
        if not 0 <= settings.chunk_overlap < settings.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return settings

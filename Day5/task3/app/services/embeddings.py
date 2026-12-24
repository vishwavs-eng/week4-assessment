import hashlib
import math
import re
from typing import Any

from chromadb import Documents, EmbeddingFunction
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction


class HashingEmbeddingFunction(EmbeddingFunction[Documents]):
    """Deterministic offline embeddings for tests and local development."""

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in input]

    def embed_documents(self, input: list[str]) -> list[list[float]]:
        return self(input)

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self(input)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    @staticmethod
    def name() -> str:
        return "hashing"

    def get_config(self) -> dict[str, Any]:
        return {"dimension": self.dimension}

    @classmethod
    def build_from_config(cls, config: dict[str, Any]) -> "HashingEmbeddingFunction":
        return cls(dimension=int(config.get("dimension", 384)))


def get_embedding_function(provider: str):
    if provider == "hashing":
        return HashingEmbeddingFunction()
    if provider in {"chroma", "default"}:
        return DefaultEmbeddingFunction()
    raise ValueError("EMBEDDING_PROVIDER must be either 'chroma' or 'hashing'.")

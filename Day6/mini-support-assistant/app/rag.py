"""Task 4: RAG assistant over the product manual PDF.

Pipeline: load the PDF page by page (PyMuPDF) -> split each page with
RecursiveCharacterTextSplitter(chunk_size=512, chunk_overlap=50), keeping the
1-based page number as metadata -> embed and store in a persistent Chroma
collection -> answer questions from the top 3 retrieved chunks.

Embeddings: ``embedding_provider="hashing"`` uses a deterministic offline
hashed bag-of-words embedding (no download, no network); any other value uses
Chroma's default embedding function.

Answering: with an API key, the LLM answers using ANTI_HALLUCINATION_PROMPT
(temperature 0) from the retrieved chunks only. Without a key (or if the LLM
call fails), an extractive offline answer returns the best-matching sentence
from the retrieved chunks. If nothing relevant is retrieved, the answer is
exactly "I don't know" with no sources.
"""
import hashlib
import math
import re
from pathlib import Path

import chromadb
import pymupdf
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.utils.embedding_functions import register_embedding_function
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import PROJECT_ROOT, Settings
from app.llm import chat_completion

ANTI_HALLUCINATION_PROMPT = (
    "You are a support assistant answering questions about a product manual. "
    "Answer ONLY using the context passages provided below. Do not use any "
    "outside knowledge and do not guess. If the answer is not contained in "
    "the context, reply with exactly: I don't know"
)

COLLECTION_NAME = "product_manual"
CHUNK_SIZE = 512
CHUNK_OVERLAP = 50
TOP_K = 3

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "do", "does",
    "did", "can", "could", "should", "would", "will", "what", "when", "where",
    "who", "whom", "which", "how", "why", "much", "many", "i", "you", "we",
    "they", "it", "its", "my", "your", "our", "their", "me", "us", "them",
    "in", "on", "at", "to", "of", "for", "with", "from", "by", "and", "or",
    "if", "then", "than", "there", "here", "this", "that", "these", "those",
    "am", "have", "has", "had", "get", "got", "please", "tell", "about",
}


def _stem(word: str) -> str:
    """Very light stemming so 'notifications' matches 'notification'."""
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("es"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric content tokens, stopwords removed, stemmed."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [_stem(w) for w in words if w not in _STOPWORDS]


@register_embedding_function
class HashingEmbeddingFunction(EmbeddingFunction[Documents]):
    """Deterministic offline embedding: hashed bag of words (+ bigrams).

    Each token (and adjacent token pair) is hashed into one of ``dimension``
    buckets with a pseudo-random sign; the vector is L2-normalised, so cosine
    distance in Chroma reflects keyword overlap. No model download, no
    network, identical output on every run and machine.
    """

    def __init__(self, dimension: int = 1024):
        self.dimension = dimension

    @staticmethod
    def name() -> str:
        return "hashing_bag_of_words"

    def get_config(self) -> dict:
        return {"dimension": self.dimension}

    @staticmethod
    def build_from_config(config: dict) -> "HashingEmbeddingFunction":
        return HashingEmbeddingFunction(dimension=config.get("dimension", 1024))

    def default_space(self) -> str:
        return "cosine"

    def _embed_one(self, text: str) -> list[float]:
        tokens = tokenize(text)
        features = [(token, 1.0) for token in tokens]
        features += [
            (f"{a} {b}", 0.5) for a, b in zip(tokens, tokens[1:])
        ]
        vector = [0.0] * self.dimension
        for feature, weight in features:
            digest = hashlib.md5(feature.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:
            return vector
        return [v / norm for v in vector]

    def __call__(self, input: Documents) -> Embeddings:
        return [self._embed_one(text) for text in input]


def load_and_chunk(manual_path) -> list[dict]:
    """Load a PDF page by page and split it into chunks with page metadata.

    Returns [{"text": str, "page": int}, ...] with 1-based page numbers.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )
    chunks = []
    with pymupdf.open(manual_path) as doc:
        for page_number, page in enumerate(doc, start=1):
            text = page.get_text()
            for piece in splitter.split_text(text):
                piece = piece.strip()
                if piece:
                    chunks.append({"text": piece, "page": page_number})
    return chunks


def _resolve_path(path) -> Path:
    """Resolve a configured path relative to the project root if needed."""
    path = Path(path)
    if path.is_absolute() or path.exists():
        return path
    return PROJECT_ROOT / path


class RagAssistant:
    """Answers questions from the product manual; see module docstring."""

    def __init__(self, settings=None, manual_path=None, chroma_path=None,
                 embedding_provider=None, rebuild=True):
        self.settings = settings or Settings.from_env()
        self.manual_path = _resolve_path(
            manual_path or self.settings.manual_path
        )
        self.chroma_path = str(_resolve_path(
            chroma_path or self.settings.chroma_path
        ))
        self.embedding_provider = (
            embedding_provider or self.settings.embedding_provider
        ).lower()
        self.relevance_threshold = self.settings.relevance_threshold

        if self.embedding_provider == "hashing":
            embedding_function = HashingEmbeddingFunction()
        else:
            embedding_function = None  # Chroma's default embedding function

        self.chunks = load_and_chunk(self.manual_path)
        if not self.chunks:
            raise ValueError(f"No text extracted from manual: {self.manual_path}")
        self._idf = self._compute_idf(self.chunks)

        client = chromadb.PersistentClient(path=self.chroma_path)
        # The manual is small, so rebuild the collection on init: this keeps
        # the index correct whenever the manual PDF changes.
        if rebuild:
            try:
                client.delete_collection(COLLECTION_NAME)
            except Exception:
                pass
        kwargs = {"metadata": {"hnsw:space": "cosine"}}
        if embedding_function is not None:
            kwargs["embedding_function"] = embedding_function
        self.collection = client.get_or_create_collection(
            COLLECTION_NAME, **kwargs
        )
        if rebuild or self.collection.count() != len(self.chunks):
            if self.collection.count():
                self.collection.delete(
                    ids=self.collection.get()["ids"]
                )
            self.collection.add(
                ids=[f"chunk-{i}" for i in range(len(self.chunks))],
                documents=[c["text"] for c in self.chunks],
                metadatas=[{"page": c["page"]} for c in self.chunks],
            )

    def retrieve(self, question: str, top_k: int = TOP_K) -> list[dict]:
        """Return the top-k chunks: [{"text", "page", "distance"}, ...]."""
        result = self.collection.query(
            query_texts=[question], n_results=min(top_k, len(self.chunks))
        )
        retrieved = []
        for text, metadata, distance in zip(
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0],
        ):
            retrieved.append({
                "text": text,
                "page": int(metadata["page"]),
                "distance": float(distance),
            })
        return retrieved

    def ask(self, question: str) -> dict:
        """Answer a question: {"answer": str, "sources": [{"page": int}]}."""
        retrieved = self.retrieve(question, top_k=TOP_K)
        relevant = [
            r for r in retrieved if r["distance"] <= self.relevance_threshold
        ]
        if not relevant:
            return {"answer": "I don't know", "sources": []}

        if self.settings.has_api_key:
            try:
                return self._ask_llm(question, relevant)
            except RuntimeError:
                pass  # fall through to the offline extractive answer
        return self._ask_extractive(question, relevant)

    def _ask_llm(self, question: str, relevant: list[dict]) -> dict:
        context = "\n\n".join(
            f"[Page {r['page']}]\n{r['text']}" for r in relevant
        )
        message = chat_completion(
            [
                {"role": "system", "content": ANTI_HALLUCINATION_PROMPT},
                {
                    "role": "user",
                    "content": f"Context:\n{context}\n\nQuestion: {question}",
                },
            ],
            settings=self.settings,
            temperature=0,
        )
        answer = (message.get("content") or "").strip()
        if not answer or answer.rstrip(".").strip().lower() == "i don't know":
            return {"answer": "I don't know", "sources": []}
        sources = [{"page": page} for page in
                   dict.fromkeys(r["page"] for r in relevant)]
        return {"answer": answer, "sources": sources}

    @staticmethod
    def _compute_idf(chunks: list[dict]) -> dict:
        """Inverse document frequency of each token across the chunks.

        Terms appearing in more than a third of all chunks (e.g. the product
        name, which is on every page) get weight 0: they are not evidence
        that a sentence answers a question. Rare, distinctive terms (RAM,
        sync, digest) get the highest weights. See
        reports/failure_analysis.md for why this replaced raw keyword counts.
        """
        document_frequency = {}
        for chunk in chunks:
            for token in set(tokenize(chunk["text"])):
                document_frequency[token] = (
                    document_frequency.get(token, 0) + 1
                )
        total = len(chunks)
        return {
            token: (0.0 if df > total / 3
                    else math.log((total + 1) / (df + 1)))
            for token, df in document_frequency.items()
        }

    def _token_weight(self, token: str) -> float:
        # A query token absent from the manual gets the maximum weight, so
        # questions about absent topics score low coverage and are rejected.
        return self._idf.get(token, math.log(len(self.chunks) + 1))

    def _ask_extractive(self, question: str, relevant: list[dict]) -> dict:
        """Offline answer: best sentence by IDF-weighted keyword overlap."""
        query_tokens = set(tokenize(question))
        total_weight = sum(self._token_weight(t) for t in query_tokens)
        if not query_tokens or total_weight == 0:
            return {"answer": "I don't know", "sources": []}

        best = None  # (weighted coverage ratio, sentence, page)
        for chunk in relevant:
            text = re.sub(r"\s+", " ", chunk["text"]).strip()
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text)
            for sentence in sentences:
                sentence = sentence.strip()
                if len(sentence) < 15:
                    continue
                matched = query_tokens & set(tokenize(sentence))
                coverage = (
                    sum(self._token_weight(t) for t in matched)
                    / total_weight
                )
                if best is None or coverage > best[0]:
                    best = (coverage, sentence, chunk["page"])

        # Require the sentence to cover a real share of the question's
        # distinctive terms, not just incidental/common words.
        if best is None or best[0] < 0.35:
            return {"answer": "I don't know", "sources": []}
        return {"answer": best[1], "sources": [{"page": best[2]}]}


_cached_assistant = None


def get_rag_assistant(settings=None) -> RagAssistant:
    """Return a cached RagAssistant singleton (built on first call)."""
    global _cached_assistant
    if _cached_assistant is None:
        _cached_assistant = RagAssistant(settings=settings)
    return _cached_assistant

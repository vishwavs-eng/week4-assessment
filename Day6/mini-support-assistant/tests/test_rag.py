"""Tests for Task 4 RAG (app/rag.py).

Fully offline: hashing embeddings only (never Chroma's default embedding,
so no model download), temporary Chroma directories, no API key except a
monkeypatched fake LLM.
"""
import importlib.util
import math
import sys
from pathlib import Path

import pymupdf
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import app.rag as rag  # noqa: E402
from app.config import Settings  # noqa: E402
from app.rag import (  # noqa: E402
    ANTI_HALLUCINATION_PROMPT,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    HashingEmbeddingFunction,
    RagAssistant,
    load_and_chunk,
)


def _load_manual_generator():
    spec = importlib.util.spec_from_file_location(
        "make_manual_pdf", PROJECT_ROOT / "examples" / "make_manual_pdf.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def manual_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("manual") / "product_manual.pdf"
    return _load_manual_generator().build_manual(path)


@pytest.fixture(scope="module")
def assistant(manual_path, tmp_path_factory):
    settings = Settings(openai_api_key="", embedding_provider="hashing")
    return RagAssistant(
        settings=settings,
        manual_path=manual_path,
        chroma_path=tmp_path_factory.mktemp("chroma") / "db",
        embedding_provider="hashing",
    )


def test_manual_generator_makes_multipage_manual(manual_path):
    with pymupdf.open(manual_path) as doc:
        assert len(doc) >= 8
        for page in doc:
            assert len(page.get_text()) > 512


def test_chunking_uses_512_50_and_keeps_page_metadata(manual_path):
    assert CHUNK_SIZE == 512
    assert CHUNK_OVERLAP == 50
    chunks = load_and_chunk(manual_path)
    assert len(chunks) > 9  # multiple chunks, not one per page
    assert all(len(c["text"]) <= CHUNK_SIZE for c in chunks)
    assert all(isinstance(c["page"], int) for c in chunks)
    assert {c["page"] for c in chunks} == set(range(1, 10))
    # Every page yields at least two chunks (pages are >512 chars).
    for page in range(1, 10):
        assert sum(c["page"] == page for c in chunks) >= 2


def test_hashing_embedding_is_deterministic_and_normalised():
    embed = HashingEmbeddingFunction()
    first, second = embed(["daily email digest", "daily email digest"])
    assert list(first) == list(second)
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0, abs_tol=1e-6)
    other = embed(["keyboard shortcuts command palette"])[0]
    assert list(first) != list(other)


def test_top3_retrieval(assistant):
    retrieved = assistant.retrieve("How often does the GitHub integration sync?")
    assert len(retrieved) == 3
    distances = [r["distance"] for r in retrieved]
    assert distances == sorted(distances)
    assert all(isinstance(r["page"], int) for r in retrieved)
    assert retrieved[0]["page"] == 5


@pytest.mark.parametrize(
    "question,fact,page",
    [
        ("How much RAM does my computer need to run TaskFlow Pro?",
         "8 GB", 1),
        ("Who can delete the workspace?", "Only the Owner", 3),
        ("When is the daily email digest sent?", "8:00 AM", 4),
        ("How often does the GitHub integration sync?",
         "every 5 minutes", 5),
    ],
)
def test_answerable_question_returns_fact_and_source_page(
    assistant, question, fact, page
):
    result = assistant.ask(question)
    assert fact.lower() in result["answer"].lower()
    assert {"page": page} in result["sources"]


@pytest.mark.parametrize(
    "question",
    [
        "What is the stock price of TaskFlow Pro today?",
        "What will the weather in Chennai be tomorrow?",
        "What is the home address of the CEO of TaskFlow Pro?",
    ],
)
def test_unanswerable_question_returns_exactly_i_dont_know(assistant, question):
    result = assistant.ask(question)
    assert result == {"answer": "I don't know", "sources": []}


def test_anti_hallucination_prompt():
    assert "ONLY" in ANTI_HALLUCINATION_PROMPT
    assert "I don't know" in ANTI_HALLUCINATION_PROMPT


def test_llm_path_uses_prompt_temperature_zero_and_sources(
    manual_path, tmp_path, monkeypatch
):
    calls = {}

    def fake_chat_completion(messages, settings=None, temperature=0, **kwargs):
        calls["messages"] = messages
        calls["temperature"] = temperature
        return {"role": "assistant",
                "content": "GitHub data syncs every 5 minutes."}

    monkeypatch.setattr(rag, "chat_completion", fake_chat_completion)
    settings = Settings(openai_api_key="test-key",
                        embedding_provider="hashing")
    assistant = RagAssistant(
        settings=settings,
        manual_path=manual_path,
        chroma_path=tmp_path / "chroma",
        embedding_provider="hashing",
    )
    result = assistant.ask("How often does the GitHub integration sync?")
    assert result["answer"] == "GitHub data syncs every 5 minutes."
    assert {"page": 5} in result["sources"]
    assert calls["temperature"] == 0
    assert calls["messages"][0]["content"] == ANTI_HALLUCINATION_PROMPT
    assert "[Page 5]" in calls["messages"][1]["content"]


def test_get_rag_assistant_is_cached_singleton(monkeypatch):
    created = []

    class FakeAssistant:
        def __init__(self, settings=None):
            created.append(settings)

    monkeypatch.setattr(rag, "RagAssistant", FakeAssistant)
    monkeypatch.setattr(rag, "_cached_assistant", None)
    first = rag.get_rag_assistant()
    second = rag.get_rag_assistant()
    assert first is second
    assert len(created) == 1

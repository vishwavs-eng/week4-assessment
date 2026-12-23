import json
import re
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from app.config import Settings
from app.services.conversation import Message
from app.services.vector_store import RetrievedChunk
from app.tools.customer import CUSTOMER_TOOL

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "in", "is", "it", "many", "of", "on", "or",
    "the", "they", "this", "to", "what", "when", "where", "which", "who",
    "why", "with",
}


class LLMRequestError(RuntimeError):
    pass


def build_grounded_prompt(
    question: str,
    chunks: list[RetrievedChunk],
    history: list[Message],
) -> list[dict[str, str]]:
    context = "\n\n".join(
        f"[{index}] Source: {chunk.file_name}, page {chunk.page}\n{chunk.text}"
        for index, chunk in enumerate(chunks, start=1)
    )
    history_text = "\n".join(
        f"{message.role}: {message.content}" for message in history
    ) or "No previous messages."

    return [
        {
            "role": "system",
            "content": (
                "You are a grounded question-answering assistant. Answer only "
                "from the supplied context. If the context does not contain "
                "the answer, reply exactly: I don't know. Do not invent facts."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Conversation history:\n{history_text}\n\n"
                f"Context:\n{context}\n\n"
                f"Question: {question}"
            ),
        },
    ]


def generate_answer(
    settings: Settings,
    question: str,
    retrieval_query: str,
    chunks: list[RetrievedChunk],
    history: list[Message],
) -> str:
    if not settings.openai_api_key:
        return extractive_answer(retrieval_query, chunks)

    messages = build_grounded_prompt(question, chunks, history)
    try:
        response = httpx.post(
            f"{settings.openai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"model": settings.openai_model, "messages": messages},
            timeout=60,
        )
        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMRequestError("The language model request failed.") from exc
    return answer or "I don't know"


def stream_answer(
    settings: Settings,
    question: str,
    retrieval_query: str,
    chunks: list[RetrievedChunk],
    history: list[Message],
) -> Iterator[str]:
    if not settings.openai_api_key:
        answer = extractive_answer(retrieval_query, chunks)
        yield from re.findall(r"\S+\s*", answer)
        return

    messages = build_grounded_prompt(question, chunks, history)
    try:
        with httpx.stream(
            "POST",
            f"{settings.openai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "messages": messages,
                "stream": True,
            },
            timeout=60,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line.removeprefix("data:").strip()
                if data == "[DONE]":
                    break
                token = (
                    json.loads(data)["choices"][0]
                    .get("delta", {})
                    .get("content", "")
                )
                if token:
                    yield token
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMRequestError("The language model request failed.") from exc


def extractive_answer(query: str, chunks: list[RetrievedChunk]) -> str:
    """Offline fallback used when no LLM API key is configured."""
    query_terms = {
        term
        for term in re.findall(r"[a-z0-9]+", query.lower())
        if term not in STOP_WORDS
    }

    scored: list[tuple[int, int, str]] = []
    order = 0
    for chunk in chunks:
        sentences = re.split(r"(?<=[.!?])\s+", chunk.text.replace("\n", " "))
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            terms = set(re.findall(r"[a-z0-9]+", sentence.lower()))
            score = len(query_terms & terms)
            if score:
                scored.append((score, order, sentence))
            order += 1

    if not scored:
        return chunks[0].text.strip()[:500]

    best = sorted(scored, key=lambda item: (-item[0], item[1]))[:2]
    return " ".join(sentence for _, _, sentence in sorted(best, key=lambda x: x[1]))


def generate_answer_with_tools(
    settings: Settings,
    question: str,
    chunks: list[RetrievedChunk],
    history: list[Message],
    tool_executor: Callable[[int], dict[str, Any]],
) -> tuple[str, bool]:
    """Let the LLM choose between document context and the CRM tool."""
    context = "\n\n".join(
        f"[{index}] Source: {chunk.file_name}, page {chunk.page}\n{chunk.text}"
        for index, chunk in enumerate(chunks, start=1)
    ) or "No relevant document context was found."
    history_text = "\n".join(
        f"{message.role}: {message.content}" for message in history
    ) or "No previous messages."

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are an assistant with document context and a CRM tool. "
                "Use get_customer_details when the user asks about a specific "
                "customer by ID, including follow-up questions about that "
                "customer. Answer document questions only from the supplied "
                "context. If neither the context nor the tool can answer, "
                "reply exactly: I don't know. If the tool returns an error, "
                "explain that error cleanly."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Conversation history:\n{history_text}\n\n"
                f"Document context:\n{context}\n\n"
                f"Question: {question}"
            ),
        },
    ]

    first_message = _post_chat_completion(
        settings,
        {
            "model": settings.openai_model,
            "messages": messages,
            "tools": [CUSTOMER_TOOL],
            "tool_choice": "auto",
        },
    )
    tool_calls = first_message.get("tool_calls") or []
    if not tool_calls:
        return (first_message.get("content") or "I don't know").strip(), False

    messages.append(first_message)
    for tool_call in tool_calls:
        function = tool_call.get("function", {})
        if function.get("name") == "get_customer_details":
            try:
                arguments = json.loads(function.get("arguments") or "{}")
                result = tool_executor(int(arguments["customer_id"]))
            except (KeyError, TypeError, ValueError):
                result = {
                    "ok": False,
                    "error": "A valid numeric customer ID is required.",
                }
        else:
            result = {"ok": False, "error": "That tool is not available."}

        messages.append(
            {
                "role": "tool",
                "tool_call_id": tool_call.get("id", ""),
                "content": json.dumps(result),
            }
        )

    final_message = _post_chat_completion(
        settings,
        {"model": settings.openai_model, "messages": messages},
    )
    return (final_message.get("content") or "I don't know").strip(), True


def _post_chat_completion(
    settings: Settings, payload: dict[str, Any]
) -> dict[str, Any]:
    try:
        response = httpx.post(
            f"{settings.openai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMRequestError("The language model request failed.") from exc

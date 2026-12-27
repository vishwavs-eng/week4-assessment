"""Minimal OpenAI-compatible chat client.

Shared contract used by every task module:

    chat_completion(messages, settings=None, temperature=0,
                    response_format=None, tools=None, tool_choice=None)
        -> message dict: {"role": "assistant", "content": str | None,
                          "tool_calls": [...] (only when the model calls tools)}

Raises RuntimeError when no API key is configured or the API call fails,
so callers can fall back to their documented offline path.
"""
import httpx

from app.config import Settings


def chat_completion(messages, *, settings=None, temperature=0,
                    response_format=None, tools=None, tool_choice=None):
    settings = settings or Settings.from_env()
    if not settings.has_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    payload = {
        "model": settings.openai_model,
        "messages": messages,
        "temperature": temperature,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    if tools is not None:
        payload["tools"] = tools
        payload["tool_choice"] = tool_choice or "auto"
    response = httpx.post(
        f"{settings.openai_base_url}/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        timeout=60,
    )
    if response.status_code != 200:
        raise RuntimeError(f"LLM API error {response.status_code}: {response.text[:300]}")
    return response.json()["choices"][0]["message"]

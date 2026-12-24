"""Email draft generation from a session's conversation history.

Draft-only safety: this module only *returns* a draft. There is no SMTP,
no mail-sending library and no network call that sends email anywhere in
the project; the caller decides what to do with the draft text.
"""

import json
import re

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.schemas import DraftEmailResponse, EmailTone
from app.services.conversation import Message

# Mock CRM customer names, used to infer the greeting recipient when the
# conversation mentions one of them (e.g. "Customer 3 (Rahul) ...").
KNOWN_RECIPIENTS = ("Priya", "Arun", "Rahul", "Meera", "Karthik")


def infer_recipient(history: list[Message]) -> str | None:
    """Best-effort recipient name from the conversation text."""
    text = "\n".join(message.content for message in history)

    match = re.search(r"\bmy name is ([A-Z][a-z]+)\b", text, re.IGNORECASE)
    if match:
        return match.group(1).capitalize()
    match = re.search(r"\bI am ([A-Z][a-z]+)\b", text)
    if match and match.group(1) not in {"Sorry", "Happy", "Glad"}:
        return match.group(1)
    match = re.search(r"\bcustomer \d+ \(([A-Z][a-z]+)\)", text, re.IGNORECASE)
    if match:
        return match.group(1).capitalize()
    for name in KNOWN_RECIPIENTS:
        if re.search(rf"\b{name}\b", text):
            return name
    return None


def _topic(history: list[Message]) -> tuple[str, str]:
    """Return (subject, next_steps) based on what the conversation is about."""
    text = " ".join(message.content.lower() for message in history)
    if "order" in text:
        return (
            "Summary of your order query",
            "Please let us know if the order has not arrived by the "
            "estimated delivery date, or if you need any further help "
            "with it.",
        )
    if "leave" in text:
        return (
            "Summary of your leave query",
            "Please let us know if you would like any help planning or "
            "applying for your leave.",
        )
    if any(word in text for word in ("plan", "customer", "account")):
        return (
            "Summary of your account query",
            "Please let us know if you would like to make any changes to "
            "your account or need further assistance.",
        )
    return (
        "Summary of our conversation",
        "Please let us know if you have any further questions.",
    )


def _key_points(history: list[Message]) -> list[str]:
    """Key points are the assistant's answers (the facts given), de-duplicated."""
    points: list[str] = []
    for message in history:
        if message.role != "assistant":
            continue
        point = " ".join(message.content.split()).strip()
        if point and point.lower() != "i don't know" and point not in points:
            points.append(point)
    if not points:
        for message in history:
            if message.role == "user":
                point = " ".join(message.content.split()).strip()
                if point and point not in points:
                    points.append(f"You asked: {point}")
    return points[:5]


def offline_draft(
    history: list[Message],
    tone: EmailTone,
    recipient_name: str | None = None,
) -> DraftEmailResponse:
    """Deterministic summarisation used when no LLM API key is configured."""
    recipient = recipient_name or infer_recipient(history)
    subject, next_steps = _topic(history)
    points = _key_points(history)
    bullet_list = "\n".join(f"- {point}" for point in points)

    if tone is EmailTone.FORMAL:
        greeting = f"Dear {recipient}," if recipient else "Dear Customer,"
        body = (
            f"{greeting}\n\n"
            "Thank you for contacting us. Here is a summary of our "
            "conversation:\n\n"
            f"{bullet_list}\n\n"
            f"Next steps: {next_steps}\n\n"
            "Kind regards,\n"
            "Customer Support Team"
        )
    else:
        greeting = f"Hi {recipient}," if recipient else "Hi there,"
        body = (
            f"{greeting}\n\n"
            "Thanks for chatting with us! Here's a quick recap of what we "
            "covered:\n\n"
            f"{bullet_list}\n\n"
            f"Next steps: {next_steps}\n\n"
            "Thanks again, and just reply here if you need anything else.\n\n"
            "Best wishes,\n"
            "Customer Support Team"
        )
    return DraftEmailResponse(subject=subject, body=body)


def _llm_draft(
    settings: Settings,
    history: list[Message],
    tone: EmailTone,
    recipient_name: str | None,
) -> DraftEmailResponse:
    """Structured JSON output from the LLM, validated by Pydantic."""
    recipient = recipient_name or infer_recipient(history) or "the customer"
    history_text = "\n".join(
        f"{message.role}: {message.content}" for message in history
    )
    messages = [
        {
            "role": "system",
            "content": (
                "You write polite summary email DRAFTS. The email is never "
                "sent by you; only return the draft. Summarise only facts "
                "from the conversation, do not invent details, and never "
                "claim the email has been sent."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Recipient: {recipient}\n"
                f"Tone: {tone.value}\n\n"
                f"Conversation history:\n{history_text}\n\n"
                "Write a summary email draft addressed to the recipient, "
                "with the key points from the conversation and clear next "
                "steps. Return JSON with exactly two fields: "
                '"subject" and "body".'
            ),
        },
    ]
    response = httpx.post(
        f"{settings.openai_base_url}/chat/completions",
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        json={
            "model": settings.openai_model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "email_draft",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "subject": {"type": "string"},
                            "body": {"type": "string"},
                        },
                        "required": ["subject", "body"],
                        "additionalProperties": False,
                    },
                },
            },
        },
        timeout=60,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    # Validate the structured output; raises on anything malformed.
    return DraftEmailResponse.model_validate(json.loads(content))


def generate_email_draft(
    settings: Settings,
    history: list[Message],
    tone: EmailTone = EmailTone.FORMAL,
    recipient_name: str | None = None,
) -> DraftEmailResponse:
    """Return a draft only. This function never sends an email."""
    if settings.openai_api_key:
        try:
            return _llm_draft(settings, history, tone, recipient_name)
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            ValidationError,
        ):
            # Invalid/unavailable model output: safe offline fallback.
            pass
    return offline_draft(history, tone, recipient_name)

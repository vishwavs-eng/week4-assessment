"""Task 2: structured output with Pydantic validation and retry.

``extract_ticket_info`` turns a free-text support ticket into a validated
:class:`TicketInfo`.

Real path (API key configured): the LLM is called in JSON mode
(``response_format={"type": "json_object"}``) with a system prompt
describing the schema, and the reply is validated with
``TicketInfo.model_validate_json``. On a ``ValidationError`` the error is
sent back to the model in the next message and it retries, up to
``MAX_ATTEMPTS`` (3) attempts total. After 3 failures a clear failure
dict is returned instead of raising.

``model_fn`` is injectable for tests/demo: a callable taking the message
list and returning a raw JSON string. This is how the retry loop is
demonstrated offline with a simulated model (see
``scripts/demo_extraction.py``).

Offline fallback (no API key and no ``model_fn``): a deterministic
regex/heuristic extractor pulls name/product/urgency/summary out of the
text. It is a stand-in so the demo runs without a key -- it is NOT an
LLM extraction.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from pydantic import BaseModel, Field, ValidationError

from app.classifier import classify_ticket
from app.config import Settings
from app.llm import chat_completion

MAX_ATTEMPTS = 3


class TicketInfo(BaseModel):
    """Structured fields extracted from a free-text support ticket."""

    customer_name: str
    product: str
    issue_type: str
    urgency: int = Field(ge=1, le=5)  # 1 = low, 5 = critical
    summary: str


SAMPLE_TICKETS: list[str] = [
    (
        "Hi, my name is Priya Sharma and I use MiniCRM for my sales team. "
        "Since this morning the app crashes every time I open the contacts "
        "page and my whole team cannot work. This is urgent, please fix it "
        "as soon as possible."
    ),
    (
        "Hello, this is Rahul Verma. I bought the annual plan for ShopKart "
        "yesterday but I was charged twice on my card. Please refund the "
        "extra payment. It is not urgent, but I would like it sorted this week."
    ),
    (
        "I am Ananya Iyer, a student using EduLearn. I forgot my password "
        "and I cannot sign in to my account before my exam tomorrow. "
        "Please help me reset it soon."
    ),
    (
        "My name is Karthik Raj. The FitTrack app has been very slow for "
        "two days and my workout history is not loading. It is a minor "
        "annoyance, no hurry at all."
    ),
    (
        "This is Sneha Patel from the finance team. Our InvoicePro account "
        "was locked after too many login attempts and payroll invoices must "
        "go out today. This is critical, we are completely blocked."
    ),
]

SYSTEM_PROMPT = """You extract structured data from a customer support ticket.
Reply with a single JSON object and nothing else, with exactly these fields:
- "customer_name": string, the customer's name ("Unknown" if not given)
- "product": string, the product the ticket is about ("Unknown" if not given)
- "issue_type": string, one of "Billing", "Technical", "Account"
- "urgency": integer from 1 (low) to 5 (critical)
- "summary": string, a one-sentence summary of the problem
The urgency MUST be an integer between 1 and 5 inclusive."""


# --------------------------------------------------------------------------
# Offline deterministic fallback extractor
# --------------------------------------------------------------------------

_KNOWN_PRODUCTS = ("MiniCRM", "ShopKart", "EduLearn", "FitTrack", "InvoicePro")

_NAME_PATTERNS = (
    r"[Mm]y name is ([A-Z][a-z]+(?: [A-Z][a-z]+)+)",
    r"[Tt]his is ([A-Z][a-z]+(?: [A-Z][a-z]+)+)",
    r"\bI am ([A-Z][a-z]+(?: [A-Z][a-z]+)+)",
    r"\bI'm ([A-Z][a-z]+(?: [A-Z][a-z]+)+)",
)


def _offline_extract(text: str) -> TicketInfo:
    """Deterministic regex/heuristic extraction (offline fallback only)."""
    name = "Unknown"
    for pattern in _NAME_PATTERNS:
        match = re.search(pattern, text)
        if match:
            name = match.group(1).strip()
            break

    product = next((p for p in _KNOWN_PRODUCTS if p in text), None)
    if product is None:
        match = re.search(r"\b(?:using|use|for) (?:the )?([A-Z][A-Za-z0-9]+)\b", text)
        product = match.group(1) if match else "Unknown"

    lowered = text.lower()
    if re.search(r"not urgent|no hurry|minor", lowered):
        urgency = 1 if "no hurry" in lowered or "minor" in lowered else 2
    elif re.search(r"critical|completely blocked|cannot work|as soon as possible", lowered):
        urgency = 5
    elif re.search(r"\burgent\b|immediately|right away", lowered):
        urgency = 4
    elif re.search(r"\bsoon\b|today|tomorrow", lowered):
        urgency = 3
    else:
        urgency = 2

    # Summary: first sentence that describes the problem (skip greetings
    # that only introduce the customer), trimmed to a reasonable length.
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    problem = next(
        (s for s in sentences if not re.search(r"my name is|this is|i am|i'm", s, re.I)),
        sentences[0] if sentences else text.strip(),
    )
    summary = problem if len(problem) <= 160 else problem[:157].rstrip() + "..."

    return TicketInfo(
        customer_name=name,
        product=product,
        issue_type=classify_ticket(text, version="v2", settings=Settings(openai_api_key="")),
        urgency=urgency,
        summary=summary,
    )


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def extract_ticket_info(
    text: str,
    settings: Settings | None = None,
    model_fn: Callable[[list[dict]], str] | None = None,
) -> dict:
    """Extract a validated :class:`TicketInfo` from free-text ``text``.

    Returns ``{"ok": bool, "ticket": TicketInfo | None, "attempts": int,
    "errors": [str, ...]}``. Never raises for bad model output: after
    ``MAX_ATTEMPTS`` failed attempts it returns ``ok=False`` with the
    validation errors collected.

    - ``model_fn`` given: use it (callable(messages) -> raw JSON string).
    - else with an API key: real LLM call in JSON mode.
    - else: deterministic offline fallback extractor (1 attempt).
    """
    settings = settings or Settings.from_env()

    if model_fn is None and not settings.has_api_key:
        ticket = _offline_extract(text)
        return {"ok": True, "ticket": ticket, "attempts": 1, "errors": []}

    if model_fn is None:
        def model_fn(messages: list[dict]) -> str:  # real LLM, JSON mode
            message = chat_completion(
                messages,
                settings=settings,
                temperature=0,
                response_format={"type": "json_object"},
            )
            return message.get("content") or ""

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": text},
    ]
    errors: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            raw = model_fn(messages)
        except RuntimeError as exc:  # API failure: report, do not crash
            errors.append(str(exc))
            return {"ok": False, "ticket": None, "attempts": attempt, "errors": errors}
        try:
            ticket = TicketInfo.model_validate_json(raw)
        except ValidationError as exc:
            errors.append(str(exc))
            if attempt < MAX_ATTEMPTS:
                # Feed the validation error back so the model can fix it.
                messages = messages + [
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": (
                            "That JSON failed validation with this error:\n"
                            f"{exc}\n"
                            "Reply again with a single corrected JSON object "
                            "matching the schema (urgency must be an integer "
                            "from 1 to 5)."
                        ),
                    },
                ]
            continue
        return {"ok": True, "ticket": ticket, "attempts": attempt, "errors": errors}

    return {"ok": False, "ticket": None, "attempts": MAX_ATTEMPTS, "errors": errors}

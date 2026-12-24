import json as json_module
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.schemas import EmailTone
from app.services import email_draft as email_draft_service
from app.services.conversation import Message
from app.services.email_draft import generate_email_draft


def test_draft_email_order_conversation_formal(client_and_store):
    """Conversation 1: Rahul's order query, formal tone."""
    client, _store, conversations = client_and_store
    conversations.add_exchange(
        "order-session",
        "Hi, I am Rahul. Where is order 1042?",
        "Order 1042 was shipped on 12 March and is out for delivery.",
    )
    conversations.add_exchange(
        "order-session",
        "When will it arrive?",
        "Order 1042 is estimated to be delivered on 14 March.",
    )

    response = client.post(
        "/draft-email",
        json={"session_id": "order-session", "tone": "formal"},
    )

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"subject", "body"}
    assert data["subject"] == "Summary of your order query"
    assert data["body"].startswith("Dear Rahul,")
    assert "out for delivery" in data["body"]
    assert "14 March" in data["body"]
    assert "Next steps:" in data["body"]
    assert "Kind regards" in data["body"]


def test_draft_email_leave_conversation_friendly(client_and_store):
    """Conversation 2: Meera's leave query, friendly tone."""
    client, _store, conversations = client_and_store
    conversations.add_exchange(
        "leave-session",
        "How many casual leave days do employees receive?",
        "Employees receive 12 days of casual leave every year.",
    )
    conversations.add_exchange(
        "leave-session",
        "Do they carry forward to the next year?",
        "Casual leave does not carry forward to the next year.",
    )

    response = client.post(
        "/draft-email",
        json={
            "session_id": "leave-session",
            "tone": "friendly",
            "recipient_name": "Meera",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"subject", "body"}
    assert data["subject"] == "Summary of your leave query"
    assert data["body"].startswith("Hi Meera,")
    assert "12 days of casual leave" in data["body"]
    assert "does not carry forward" in data["body"]
    assert "Next steps:" in data["body"]
    assert "Thanks for chatting with us!" in data["body"]


def test_draft_email_default_tone_is_formal(client_and_store):
    client, _store, conversations = client_and_store
    conversations.add_exchange(
        "order-session",
        "Where is order 1042?",
        "Order 1042 was shipped on 12 March and is out for delivery.",
    )

    response = client.post("/draft-email", json={"session_id": "order-session"})

    assert response.status_code == 200
    assert response.json()["body"].startswith("Dear Customer,")


def test_draft_email_unknown_session_returns_404(client_and_store):
    client, _store, _conversations = client_and_store

    response = client.post(
        "/draft-email", json={"session_id": "no-such-session", "tone": "formal"}
    )

    assert response.status_code == 404
    assert "No conversation history" in response.json()["detail"]


def test_draft_email_invalid_tone_returns_422(client_and_store):
    client, _store, conversations = client_and_store
    conversations.add_exchange("s1", "Where is order 1042?", "Out for delivery.")

    response = client.post(
        "/draft-email", json={"session_id": "s1", "tone": "angry"}
    )

    assert response.status_code == 422


def test_draft_only_no_email_sending_code():
    """Draft-only safety: no SMTP / mail-sending code anywhere in app/."""
    app_dir = Path(__file__).resolve().parents[1] / "app"
    forbidden = ("smtplib", "sendmail", "SMTP(", "send_message", "send_email")
    for path in app_dir.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in source, f"{token} found in {path}"


def _history():
    return [
        Message(role="user", content="Hi, I am Rahul. Where is order 1042?"),
        Message(
            role="assistant",
            content="Order 1042 was shipped on 12 March and is out for delivery.",
        ),
    ]


def test_llm_structured_output_is_validated(monkeypatch):
    def fake_post(url, headers, json=None, timeout=None):
        payload = json
        assert payload["response_format"]["type"] == "json_schema"
        content = json_module.dumps(
            {"subject": "Summary of your order query", "body": "Dear Rahul, ..."}
        )
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(email_draft_service.httpx, "post", fake_post)
    settings = Settings(openai_api_key="test-key")

    draft = generate_email_draft(settings, _history(), EmailTone.FORMAL)

    assert draft.subject == "Summary of your order query"
    assert draft.body == "Dear Rahul, ..."


@pytest.mark.parametrize(
    "content",
    ["not json at all", '{"subject": "Only a subject"}', '{"a": 1}'],
)
def test_llm_invalid_output_falls_back_to_offline_draft(monkeypatch, content):
    def fake_post(url, headers, json=None, timeout=None):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(email_draft_service.httpx, "post", fake_post)
    settings = Settings(openai_api_key="test-key")

    draft = generate_email_draft(settings, _history(), EmailTone.FORMAL)

    assert draft.subject == "Summary of your order query"
    assert draft.body.startswith("Dear Rahul,")
    assert "out for delivery" in draft.body

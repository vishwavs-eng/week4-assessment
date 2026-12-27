"""Task 2 tests: TicketInfo validation, retry loop, offline extractor.

The model is mocked via ``model_fn`` / monkeypatch -- no network.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app import extraction  # noqa: E402
from app.config import Settings  # noqa: E402
from app.extraction import SAMPLE_TICKETS, TicketInfo, extract_ticket_info  # noqa: E402

OFFLINE = Settings(openai_api_key="")

VALID = {
    "customer_name": "Priya Sharma",
    "product": "MiniCRM",
    "issue_type": "Technical",
    "urgency": 5,
    "summary": "App crashes when opening the contacts page.",
}


def test_urgency_bounds_validation():
    assert TicketInfo(**VALID).urgency == 5
    assert TicketInfo(**{**VALID, "urgency": 1}).urgency == 1
    with pytest.raises(ValidationError):
        TicketInfo(**{**VALID, "urgency": 0})
    with pytest.raises(ValidationError):
        TicketInfo(**{**VALID, "urgency": 6})
    with pytest.raises(ValidationError):
        TicketInfo(**{**VALID, "urgency": 9})


def test_extract_success_first_try():
    result = extract_ticket_info("any ticket", model_fn=lambda messages: json.dumps(VALID))
    assert result["ok"] is True
    assert result["attempts"] == 1
    assert result["errors"] == []
    assert isinstance(result["ticket"], TicketInfo)
    assert result["ticket"].customer_name == "Priya Sharma"


def test_extract_retry_then_success_feeds_error_back():
    replies = [json.dumps({**VALID, "urgency": 9}), json.dumps(VALID)]
    seen_messages = []

    def fake_model(messages):
        seen_messages.append(messages)
        return replies[len(seen_messages) - 1]

    result = extract_ticket_info("any ticket", model_fn=fake_model)
    assert result["ok"] is True
    assert result["attempts"] == 2
    assert result["ticket"].urgency == 5
    assert len(result["errors"]) == 1
    assert "urgency" in result["errors"][0]
    # The second call must contain the validation error fed back to the model.
    second_call_text = "\n".join(m["content"] for m in seen_messages[1])
    assert "urgency" in second_call_text
    assert "less than or equal to 5" in second_call_text


def test_extract_always_invalid_fails_after_3_attempts_without_crashing():
    calls = {"count": 0}

    def fake_model(messages):
        calls["count"] += 1
        return json.dumps({**VALID, "urgency": 9})

    result = extract_ticket_info("any ticket", model_fn=fake_model)
    assert result["ok"] is False
    assert result["ticket"] is None
    assert result["attempts"] == 3
    assert calls["count"] == 3
    assert len(result["errors"]) == 3


def test_extract_invalid_json_also_retries():
    replies = ["not json at all", json.dumps(VALID)]
    result = extract_ticket_info("any ticket", model_fn=lambda m: replies.pop(0))
    assert result["ok"] is True
    assert result["attempts"] == 2


def test_offline_extractor_on_sample_tickets():
    assert len(SAMPLE_TICKETS) == 5
    expected = [
        ("Priya Sharma", "MiniCRM", "Technical", 5),
        ("Rahul Verma", "ShopKart", "Billing", 2),
        ("Ananya Iyer", "EduLearn", "Account", 3),
        ("Karthik Raj", "FitTrack", "Technical", 1),
        ("Sneha Patel", "InvoicePro", "Account", 5),
    ]
    for text, (name, product, issue_type, urgency) in zip(SAMPLE_TICKETS, expected):
        result = extract_ticket_info(text, settings=OFFLINE)
        assert result["ok"] is True
        assert result["attempts"] == 1
        ticket = result["ticket"]
        assert ticket.customer_name == name
        assert ticket.product == product
        assert ticket.issue_type == issue_type
        assert ticket.urgency == urgency
        assert 1 <= ticket.urgency <= 5
        assert ticket.summary.strip()


def test_llm_path_uses_json_mode(monkeypatch):
    calls = {}

    def fake_chat_completion(messages, *, settings=None, temperature=0,
                             response_format=None, tools=None, tool_choice=None):
        calls["messages"] = messages
        calls["response_format"] = response_format
        calls["temperature"] = temperature
        return {"role": "assistant", "content": json.dumps(VALID)}

    monkeypatch.setattr(extraction, "chat_completion", fake_chat_completion)
    result = extract_ticket_info(
        SAMPLE_TICKETS[0], settings=Settings(openai_api_key="test-key")
    )
    assert result["ok"] is True
    assert calls["response_format"] == {"type": "json_object"}
    assert calls["temperature"] == 0
    assert calls["messages"][0]["role"] == "system"
    assert "urgency" in calls["messages"][0]["content"]

from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from app.config import Settings
from app.db.seed import seed_sample_orders

STATIC_DIR = Path("app/static")


def test_chat_page_is_served_with_frontend_controls(client_and_store):
    client, _, _ = client_and_store

    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    page = response.text
    for element_id in [
        "message-list",
        "message-input",
        "send-button",
        "file-input",
        "upload-button",
        "upload-status",
        "tone-select",
        "draft-button",
        "draft-panel",
        "draft-subject",
        "draft-body",
        "loading",
        "error-banner",
    ]:
        assert f'id="{element_id}"' in page
    assert "<textarea" in page
    assert 'value="formal"' in page
    assert 'value="friendly"' in page
    assert "/static/styles.css" in page
    assert "/static/app.js" in page
    # Draft only: there is no send-email button.
    assert "Send email" not in page


def test_health_endpoint_still_works(client_and_store):
    client, _, _ = client_and_store
    assert client.get("/health").json() == {"status": "ok"}


def test_frontend_js_calls_all_endpoints_safely():
    script = (STATIC_DIR / "app.js").read_text()

    assert 'fetch("/chat"' in script
    assert 'fetch("/documents"' in script
    assert 'fetch("/draft-email"' in script
    assert "new FormData()" in script
    assert "How I got this" in script
    assert "Sources" in script
    assert "tool_calls" in script
    assert "setLoading" in script
    assert "showError" in script
    # User/assistant text is rendered without HTML injection.
    assert "textContent" in script
    assert ".innerHTML" not in script


def test_cors_preflight_allows_configured_origin_only(client_and_store):
    client, _, _ = client_and_store
    preflight_headers = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }

    allowed = client.options(
        "/chat",
        headers={**preflight_headers, "Origin": "http://localhost:5173"},
    )
    assert allowed.status_code == 200
    assert (
        allowed.headers["access-control-allow-origin"]
        == "http://localhost:5173"
    )

    disallowed = client.options(
        "/chat",
        headers={**preflight_headers, "Origin": "https://evil.example.com"},
    )
    assert "access-control-allow-origin" not in disallowed.headers


def test_cors_origins_are_explicit_and_wildcard_is_rejected(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    defaults = Settings.from_env().cors_origins
    assert "http://127.0.0.1:8000" in defaults
    assert "*" not in defaults

    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com")
    assert Settings.from_env().cors_origins == ("https://app.example.com",)

    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(ValueError, match="explicit origins"):
        Settings.from_env()


def test_chat_exposes_tool_calls_for_order_question(client_and_store, tmp_path):
    client, store, _ = client_and_store
    database_url = f"sqlite:///{tmp_path / 'orders.db'}"
    seed_sample_orders(create_engine(database_url))
    store.settings = replace(store.settings, database_url=database_url)

    response = client.post(
        "/chat",
        json={"message": "Where is order 1042?", "session_id": "web-1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert "out for delivery" in body["answer"]
    assert body["sources"] == []
    assert body["tool_calls"] == [
        {
            "name": "get_order_status",
            "arguments": {"order_id": 1042},
            "status": "ok",
            "result_summary": "Order 1042 is out for delivery.",
        }
    ]
    # No raw order rows / amounts leak into the panel data.
    assert "total_amount" not in str(body["tool_calls"])


def test_chat_tool_calls_empty_for_document_answer(client_and_store):
    client, _, _ = client_and_store
    policy = Path("examples/policy.pdf").read_bytes()
    upload = client.post(
        "/documents",
        files={"file": ("policy.pdf", policy, "application/pdf")},
    )
    assert upload.status_code == 201

    response = client.post(
        "/chat",
        json={
            "message": "How many casual leave days do employees receive?",
            "session_id": "web-2",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert "12 days" in body["answer"]
    assert body["sources"]
    assert body["tool_calls"] == []

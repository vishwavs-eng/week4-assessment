import requests
from fastapi.testclient import TestClient

import app.services.chat_service as chat_service
from app.services.llm import generate_answer_with_tools
from app.tools.customer import build_retry_session, get_customer_details
from crm_app.main import app as crm_app


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get(self, url, timeout):
        self.calls.append((url, timeout))
        if self.error:
            raise self.error
        return self.response


def test_mock_crm_returns_customer_3():
    with TestClient(crm_app) as client:
        response = client.get("/customers/3")

    assert response.status_code == 200
    assert response.json() == {
        "id": 3,
        "name": "Rahul",
        "plan": "Standard",
        "email": "rahul@example.com",
        "city": "Bengaluru",
    }


def test_mock_crm_returns_404_for_unknown_customer():
    with TestClient(crm_app) as client:
        response = client.get("/customers/99")
    assert response.status_code == 404


def test_tool_uses_retry_session_and_returns_customer():
    session = build_retry_session()
    assert session.adapters["http://"].max_retries.total == 3

    fake = FakeSession(
        FakeResponse(
            200,
            {
                "id": 3,
                "name": "Rahul",
                "plan": "Standard",
                "email": "rahul@example.com",
                "city": "Bengaluru",
            },
        )
    )
    result = get_customer_details(
        3,
        base_url="http://crm.test",
        timeout=2,
        session=fake,
    )

    assert result["ok"] is True
    assert result["customer"]["plan"] == "Standard"
    assert fake.calls == [("http://crm.test/customers/3", 2)]


def test_tool_returns_clean_404_message():
    fake = FakeSession(FakeResponse(404, {"detail": "Customer not found"}))
    result = get_customer_details(99, base_url="http://crm.test", session=fake)
    assert result == {"ok": False, "error": "Customer 99 was not found."}


def test_tool_returns_clean_timeout_message():
    fake = FakeSession(error=requests.Timeout())
    result = get_customer_details(3, base_url="http://crm.test", session=fake)
    assert result == {
        "ok": False,
        "error": "The CRM service timed out. Please try again later.",
    }


def fake_customer_tool(customer_id, base_url=None, timeout=5.0):
    if customer_id == 3:
        return {
            "ok": True,
            "customer": {
                "id": 3,
                "name": "Rahul",
                "plan": "Standard",
                "email": "rahul@example.com",
                "city": "Bengaluru",
            },
        }
    return {"ok": False, "error": f"Customer {customer_id} was not found."}


def test_chat_calls_customer_tool_for_plan_question(
    client_and_store, monkeypatch
):
    client, _, _ = client_and_store
    monkeypatch.setattr(
        chat_service, "get_customer_details", fake_customer_tool
    )

    response = client.post(
        "/chat",
        json={
            "message": "Which plan is customer 3 on?",
            "session_id": "crm-1",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Customer 3 (Rahul) is on the Standard plan.",
        "sources": [],
        "tool_calls": [
            {
                "name": "get_customer_details",
                "arguments": {"customer_id": 3},
                "status": "ok",
                "result_summary": "Customer 3 (Rahul), Standard plan, Bengaluru.",
            }
        ],
    }


def test_chat_customer_follow_up_and_clean_404(client_and_store, monkeypatch):
    client, _, _ = client_and_store
    monkeypatch.setattr(
        chat_service, "get_customer_details", fake_customer_tool
    )

    client.post(
        "/chat",
        json={
            "message": "Which plan is customer 3 on?",
            "session_id": "crm-2",
        },
    )
    follow_up = client.post(
        "/chat",
        json={"message": "What city is he in?", "session_id": "crm-2"},
    )
    assert follow_up.json()["answer"] == "Customer 3 (Rahul) is in Bengaluru."

    missing = client.post(
        "/chat",
        json={
            "message": "Which plan is customer 99 on?",
            "session_id": "crm-2",
        },
    )
    assert missing.json()["answer"] == "Customer 99 was not found."


def test_llm_can_decide_to_call_customer_tool(client_and_store, monkeypatch):
    _, store, _ = client_and_store
    settings = store.settings
    responses = iter(
        [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "get_customer_details",
                            "arguments": '{"customer_id": 3}',
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": "Customer 3 (Rahul) is on the Standard plan.",
            },
        ]
    )
    payloads = []

    def fake_post(_settings, payload):
        payloads.append(payload)
        return next(responses)

    monkeypatch.setattr("app.services.llm._post_chat_completion", fake_post)

    answer, tool_used = generate_answer_with_tools(
        settings,
        "Which plan is customer 3 on?",
        [],
        [],
        lambda name, args: fake_customer_tool(args["customer_id"]),
    )

    assert tool_used is True
    assert answer == "Customer 3 (Rahul) is on the Standard plan."
    assert payloads[0]["tools"][0]["function"]["name"] == "get_customer_details"
    assert payloads[1]["messages"][-1]["role"] == "tool"

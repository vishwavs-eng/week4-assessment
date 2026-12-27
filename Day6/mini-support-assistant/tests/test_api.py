"""API integration tests (offline: hashing embeddings, no API key)."""
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("api")
    settings = Settings(
        openai_api_key="",
        embedding_provider="hashing",
        chroma_path=str(tmp / "chroma"),
        sqlite_path=str(tmp / "orders.db"),
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "llm_configured": False}


def test_ask_answerable_with_page_source(client):
    response = client.post(
        "/ask", json={"question": "How much RAM does my computer need to run TaskFlow Pro?"})
    assert response.status_code == 200
    body = response.json()
    assert "8 GB" in body["answer"]
    assert body["sources"] and body["sources"][0]["page"] == 1


def test_ask_unanswerable_exact(client):
    response = client.post(
        "/ask", json={"question": "What is the stock price of TaskFlow Pro?"})
    assert response.json() == {"answer": "I don't know", "sources": []}


def test_classify_uses_v2_by_default(client):
    response = client.post(
        "/classify", json={"ticket": "I was charged twice for my subscription"})
    assert response.json() == {"category": "Billing", "prompt_version": "v2"}


def test_extract_endpoint(client):
    response = client.post("/extract", json={
        "text": "Hi, I am Priya Sharma. MiniCRM crashes on login, "
                "this is urgent, please fix it today."})
    body = response.json()
    assert body["ok"] is True
    assert body["ticket"]["customer_name"] == "Priya Sharma"
    assert 1 <= body["ticket"]["urgency"] <= 5


def test_chat_tool_question_two_tools_exact_answer(client):
    response = client.post("/chat", json={
        "message": "Which plan is customer 2 on and where is order 1042?"})
    body = response.json()
    assert body["answer"] == (
        "Customer 2 is on the Premium plan and order 1042 is out for delivery.")
    assert [call["name"] for call in body["tool_calls"]] == [
        "get_customer", "get_order_status"]
    assert body["sources"] == []


def test_chat_product_question_goes_to_rag(client):
    response = client.post("/chat", json={
        "message": "How often does the GitHub integration sync?"})
    body = response.json()
    assert "5 minutes" in body["answer"]
    assert body["tool_calls"] == []
    assert body["sources"] and body["sources"][0]["page"] == 5

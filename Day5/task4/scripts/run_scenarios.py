"""End-to-end scenario test script (Day 5 Task 3).

Runs 10 scenarios against the real FastAPI app in-process (TestClient):
3 document questions, 2 unanswerable questions, 2 CRM questions,
2 order questions and 1 email draft.

It works fully offline with no Docker, PostgreSQL, CRM server or API key:
- embeddings use the deterministic hashing provider,
- orders are seeded into a temporary SQLite database,
- the CRM tool is replaced with an in-process double backed by the mock
  CRM data (the real HTTP tool is unit-tested with mocks in
  tests/test_tools_mocked.py).

Each scenario records pass/fail, response time and tools used. Results are
printed as a Markdown table and written to reports/scenario_results.md and
reports/scenario_results.csv. Exit code is non-zero if any scenario fails.

Run:
    python scripts/run_scenarios.py
"""

import csv
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

import app.services.chat_service as chat_service  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db.seed import seed_sample_orders  # noqa: E402
from app.main import app  # noqa: E402
from app.services.conversation import (  # noqa: E402
    ConversationStore,
    get_conversation_store,
)
from app.services.vector_store import (  # noqa: E402
    DocumentVectorStore,
    get_vector_store,
)
from crm_app.main import CUSTOMERS  # noqa: E402


def _fake_crm_tool(customer_id, base_url=None, timeout=5.0):
    """In-process CRM double using the mock CRM's own data."""
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        return {"ok": False, "error": f"Customer {customer_id} was not found."}
    return {"ok": True, "customer": customer.model_dump()}


@dataclass
class ScenarioResult:
    number: int
    category: str
    input_text: str
    expected: str
    passed: bool
    response_ms: float
    tools_used: str
    detail: str


def build_client(tmp: Path) -> TestClient:
    database_url = f"sqlite:///{tmp / 'orders.db'}"
    seed_sample_orders(create_engine(database_url))
    settings = Settings(
        chroma_path=str(tmp / "chroma"),
        collection_name="scenario_documents",
        embedding_provider="hashing",
        chunk_size=500,
        chunk_overlap=50,
        top_k=4,
        relevance_threshold=0.8,
        openai_api_key="",
        database_url=database_url,
    )
    store = DocumentVectorStore(settings)
    conversations = ConversationStore(max_messages=5)
    app.dependency_overrides[get_vector_store] = lambda: store
    app.dependency_overrides[get_conversation_store] = lambda: conversations
    chat_service.get_customer_details = _fake_crm_tool
    return TestClient(app)


def run_scenarios(client: TestClient) -> list[ScenarioResult]:
    # Setup (not a scenario): upload the sample policy document.
    policy = PROJECT_ROOT / "examples" / "policy.pdf"
    with policy.open("rb") as handle:
        upload = client.post(
            "/documents",
            files={"file": ("policy.pdf", handle, "application/pdf")},
        )
    assert upload.status_code in (200, 201), upload.text

    # Setup for the email-draft scenario: a short order conversation.
    client.post(
        "/chat",
        json={
            "message": "Hi, I am Rahul. Where is order 1042?",
            "session_id": "scenario-email",
        },
    )

    # (category, session, input, expected, checker)
    # checker(body) -> (passed, detail)
    def doc_check(must_contain, must_not_contain=(), page=1):
        def check(body):
            answer = body.get("answer", "")
            sources = body.get("sources", [])
            ok = (
                all(text in answer for text in must_contain)
                and all(text not in answer for text in must_not_contain)
                and sources == [{"file": "policy.pdf", "page": page}]
                and body.get("tool_calls") == []
            )
            return ok, answer

        return check

    def unanswerable_check(body):
        ok = (
            body.get("answer") == "I don't know"
            and body.get("sources") == []
            and body.get("tool_calls") == []
        )
        return ok, body.get("answer", "")

    def tool_check(must_contain, tool_name):
        def check(body):
            answer = body.get("answer", "")
            tools = [call["name"] for call in body.get("tool_calls", [])]
            ok = (
                all(text in answer for text in must_contain)
                and tools == [tool_name]
                and body.get("sources") == []
            )
            return ok, answer

        return check

    def draft_check(body):
        ok = (
            set(body) == {"subject", "body"}
            and body.get("subject") == "Summary of your order query"
            and body.get("body", "").startswith("Dear Rahul,")
            and "out for delivery" in body.get("body", "")
            and "Next steps:" in body.get("body", "")
        )
        return ok, f"{body.get('subject', '')} | {body.get('body', '')[:80]}..."

    scenarios = [
        (
            "Document",
            "scenario-doc",
            "How many casual leave days do employees receive?",
            "12 days of casual leave, source policy.pdf p.1, no sick-leave detail",
            doc_check(["12 days of casual leave"], ["sick"]),
            "/chat",
        ),
        (
            "Document",
            "scenario-doc",
            "How many sick leave days do employees receive?",
            "10 days of sick leave, source policy.pdf p.1",
            doc_check(["10 days of sick leave"]),
            "/chat",
        ),
        (
            "Document",
            "scenario-doc",
            "Do they carry forward to the next year?",
            "Follow-up: sick leave does not carry forward, source p.1",
            doc_check(["does not carry forward"]),
            "/chat",
        ),
        (
            "Unanswerable",
            "scenario-unknown",
            "What is the capital of France?",
            "Exactly \"I don't know\", no sources, no tools",
            unanswerable_check,
            "/chat",
        ),
        (
            "Unanswerable",
            "scenario-unknown",
            "What is the office Wi-Fi password?",
            "Exactly \"I don't know\", no sources, no tools",
            unanswerable_check,
            "/chat",
        ),
        (
            "CRM",
            "scenario-crm",
            "Which plan is customer 3 on?",
            "Rahul, Standard plan, via get_customer_details",
            tool_check(["Rahul", "Standard plan"], "get_customer_details"),
            "/chat",
        ),
        (
            "CRM",
            "scenario-crm",
            "Which city does customer 1 live in?",
            "Priya is in Chennai, via get_customer_details",
            tool_check(["Priya", "Chennai"], "get_customer_details"),
            "/chat",
        ),
        (
            "Order",
            "scenario-order",
            "Where is order 1042?",
            "Shipped 12 March, out for delivery, via get_order_status",
            tool_check(
                ["shipped on 12 March", "out for delivery"],
                "get_order_status",
            ),
            "/chat",
        ),
        (
            "Order",
            "scenario-order",
            "What items are in order 1042 and when will it arrive?",
            "Item list and estimated delivery 14 March, via get_order_status",
            tool_check(["14 March"], "get_order_status"),
            "/chat",
        ),
        (
            "Email draft",
            "scenario-email",
            "POST /draft-email {session_id: scenario-email, tone: formal}",
            "Subject 'Summary of your order query', Dear Rahul, next steps",
            draft_check,
            "/draft-email",
        ),
    ]

    # The order-items scenario must also name the item(s); checked from the
    # seeded data so the expectation stays honest if seed data changes.
    results: list[ScenarioResult] = []
    for number, (category, session, text, expected, checker, path) in enumerate(
        scenarios, start=1
    ):
        if path == "/draft-email":
            payload = {"session_id": session, "tone": "formal"}
        else:
            payload = {"message": text, "session_id": session}
        start = time.perf_counter()
        response = client.post(path, json=payload)
        elapsed_ms = (time.perf_counter() - start) * 1000
        body = response.json() if response.headers.get(
            "content-type", ""
        ).startswith("application/json") else {}
        if response.status_code != 200:
            passed, detail = False, f"HTTP {response.status_code}: {response.text}"
        else:
            passed, detail = checker(body)
            if number == 9:
                # Item names come from the order tool result; require at
                # least one seeded product name in the answer.
                from app.db.seed_data import SAMPLE_ORDERS

                item_names = [
                    item["product_name"]
                    for order in SAMPLE_ORDERS
                    if order["id"] == 1042
                    for item in order["items"]
                ]
                if not any(name in body.get("answer", "") for name in item_names):
                    passed = False
                    detail += f" | missing item name(s): {item_names}"
        tools = [call["name"] for call in body.get("tool_calls", [])]
        results.append(
            ScenarioResult(
                number=number,
                category=category,
                input_text=text,
                expected=expected,
                passed=passed,
                response_ms=elapsed_ms,
                tools_used=", ".join(tools) if tools else "none",
                detail=detail.replace("\n", " "),
            )
        )
    return results


def markdown_table(results: list[ScenarioResult]) -> str:
    lines = [
        "| # | Category | Input | Expected | Result | Response time (ms) | Tools used |",
        "|---|----------|-------|----------|--------|--------------------|------------|",
    ]
    for r in results:
        lines.append(
            f"| {r.number} | {r.category} | {r.input_text} | {r.expected} "
            f"| {'PASS' if r.passed else 'FAIL'} | {r.response_ms:.1f} "
            f"| {r.tools_used} |"
        )
    return "\n".join(lines)


def write_reports(results: list[ScenarioResult]) -> None:
    reports = PROJECT_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    passed = sum(r.passed for r in results)
    md = (
        "# Scenario Results — Integrated AI Assistant\n\n"
        f"**{passed}/{len(results)} scenarios passed.** "
        "Run with `python scripts/run_scenarios.py` (offline, in-process).\n\n"
        + markdown_table(results)
        + "\n\n## Actual responses\n\n"
        + "\n".join(
            f"{r.number}. **{'PASS' if r.passed else 'FAIL'}** — {r.detail}"
            for r in results
        )
        + "\n"
    )
    (reports / "scenario_results.md").write_text(md, encoding="utf-8")
    with (reports / "scenario_results.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "number", "category", "input", "expected", "result",
                "response_time_ms", "tools_used", "actual_response",
            ]
        )
        for r in results:
            writer.writerow(
                [
                    r.number, r.category, r.input_text, r.expected,
                    "PASS" if r.passed else "FAIL",
                    f"{r.response_ms:.1f}", r.tools_used, r.detail,
                ]
            )


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        with build_client(Path(tmp)) as client:
            results = run_scenarios(client)
    app.dependency_overrides.clear()
    write_reports(results)
    print(markdown_table(results))
    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} scenarios passed.")
    print("Reports written to reports/scenario_results.md and .csv")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

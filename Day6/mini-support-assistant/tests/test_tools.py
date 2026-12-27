"""Tests for Task 3 -- Tool Calling (app/tools.py).

Everything runs offline: settings with an empty API key force the
deterministic routing path, orders use a temporary SQLite file, and the
LLM path is exercised through an injected mock ``model_fn``.
"""
import copy
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.tools import (  # noqa: E402
    CUSTOMERS,
    SEED_ORDERS,
    TOOL_SCHEMAS,
    answer_with_tools,
    execute_tool,
    get_customer,
    get_order_status,
)

OFFLINE = Settings(openai_api_key="")
EXACT_QUESTION = "Which plan is customer 2 on and where is order 1042?"
EXACT_ANSWER = (
    "Customer 2 is on the Premium plan and order 1042 is out for delivery."
)


@pytest.fixture()
def db_path(tmp_path):
    return tmp_path / "orders.db"


# ---------------------------------------------------------------------------
# Mock data / direct tool lookups
# ---------------------------------------------------------------------------
def test_at_least_five_customers_with_required_fields():
    assert len(CUSTOMERS) >= 5
    for customer in CUSTOMERS.values():
        assert set(customer) == {"id", "name", "plan", "email", "city"}


def test_customer_2_is_on_premium_plan():
    result = get_customer(2)
    assert result["ok"] is True
    assert result["customer"]["id"] == 2
    assert result["customer"]["plan"] == "Premium"


def test_order_1042_is_out_for_delivery_for_customer_2(db_path):
    result = get_order_status(1042, db_path=db_path)
    assert result["ok"] is True
    assert result["order"]["id"] == 1042
    assert result["order"]["customer_id"] == 2
    assert result["order"]["status"] == "out_for_delivery"


def test_unknown_customer_returns_clean_error():
    assert get_customer(999) == {
        "ok": False,
        "error": "Customer 999 was not found.",
    }


def test_unknown_order_returns_clean_error(db_path):
    assert get_order_status(9999, db_path=db_path) == {
        "ok": False,
        "error": "Order 9999 was not found.",
    }


@pytest.mark.parametrize(
    "bad_id", ["2", "2 OR 1=1", "1042; DROP TABLE orders", 2.0, True, False,
               None, [2], {"id": 2}]
)
def test_invalid_customer_id_types_rejected(bad_id):
    result = get_customer(bad_id)
    assert result["ok"] is False
    assert "Invalid customer_id" in result["error"]


@pytest.mark.parametrize(
    "bad_id", ["1042", "1042 OR 1=1", 1042.0, True, None, [1042]]
)
def test_invalid_order_id_types_rejected(bad_id, db_path):
    result = get_order_status(bad_id, db_path=db_path)
    assert result["ok"] is False
    assert "Invalid order_id" in result["error"]


def test_sqlite_seeding_is_idempotent(db_path):
    # Repeated lookups (each re-runs create/seed) must not duplicate rows.
    for _ in range(3):
        assert get_order_status(1042, db_path=db_path)["ok"] is True
        assert get_order_status(1001, db_path=db_path)["ok"] is True
    connection = sqlite3.connect(db_path)
    try:
        (count,) = connection.execute("SELECT COUNT(*) FROM orders").fetchone()
        statuses = {
            row[0]
            for row in connection.execute("SELECT DISTINCT status FROM orders")
        }
    finally:
        connection.close()
    assert count == len(SEED_ORDERS)
    assert {"delivered", "processing", "shipped", "cancelled",
            "out_for_delivery"} <= statuses


# ---------------------------------------------------------------------------
# Tool schemas / execute_tool dispatch
# ---------------------------------------------------------------------------
def test_tool_schemas_are_openai_function_schemas():
    by_name = {schema["function"]["name"]: schema for schema in TOOL_SCHEMAS}
    assert set(by_name) == {"get_customer", "get_order_status"}
    for schema in TOOL_SCHEMAS:
        assert schema["type"] == "function"
        parameters = schema["function"]["parameters"]
        assert parameters["type"] == "object"
        assert len(parameters["required"]) == 1
    assert by_name["get_customer"]["function"]["parameters"]["required"] == [
        "customer_id"
    ]
    assert by_name["get_order_status"]["function"]["parameters"][
        "required"
    ] == ["order_id"]


def test_execute_tool_dispatches_both_tools(db_path):
    customer = execute_tool("get_customer", {"customer_id": 2})
    assert customer["ok"] is True
    assert customer["customer"]["plan"] == "Premium"

    order = execute_tool(
        "get_order_status", {"order_id": 1042}, db_path=db_path
    )
    assert order["ok"] is True
    assert order["order"]["status"] == "out_for_delivery"


def test_execute_tool_unknown_tool_name_no_crash():
    assert execute_tool("get_weather", {"city": "Chennai"}) == {
        "ok": False,
        "error": "Unknown tool: get_weather",
    }
    assert execute_tool(None, {})["ok"] is False


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("get_customer", {}),                              # missing arg
        ("get_customer", {"customer_id": "2"}),            # wrong type
        ("get_customer", {"customer_id": 2, "extra": 1}),  # unexpected arg
        ("get_order_status", {}),
        ("get_order_status", {"order_id": "1042 OR 1=1"}),
        ("get_customer", "not json"),
        ("get_customer", 42),
        ("get_customer", None),
    ],
)
def test_execute_tool_bad_arguments_clean_error(name, arguments, db_path):
    result = execute_tool(name, arguments, db_path=db_path)
    assert result["ok"] is False
    assert result["error"]


# ---------------------------------------------------------------------------
# Offline answer_with_tools routing
# ---------------------------------------------------------------------------
def test_exact_two_tool_question_offline(db_path):
    result = answer_with_tools(
        EXACT_QUESTION, settings=OFFLINE, db_path=db_path
    )
    assert result["answer"] == EXACT_ANSWER
    assert [call["name"] for call in result["tool_calls"]] == [
        "get_customer",
        "get_order_status",
    ]
    assert result["tool_calls"][0]["arguments"] == {"customer_id": 2}
    assert result["tool_calls"][1]["arguments"] == {"order_id": 1042}
    assert all(call["status"] == "ok" for call in result["tool_calls"])
    assert all(call["result_summary"] for call in result["tool_calls"])


def test_single_customer_question_offline(db_path):
    result = answer_with_tools(
        "Which plan is customer 2 on?", settings=OFFLINE, db_path=db_path
    )
    assert result["answer"] == "Customer 2 is on the Premium plan."
    assert [call["name"] for call in result["tool_calls"]] == ["get_customer"]


def test_single_order_question_offline(db_path):
    result = answer_with_tools(
        "Where is order 1042?", settings=OFFLINE, db_path=db_path
    )
    assert result["answer"] == "Order 1042 is out for delivery."
    assert [call["name"] for call in result["tool_calls"]] == [
        "get_order_status"
    ]


def test_unknown_customer_question_offline(db_path):
    result = answer_with_tools(
        "Which plan is customer 999 on?", settings=OFFLINE, db_path=db_path
    )
    assert result["answer"] == "Customer 999 was not found."
    assert result["tool_calls"][0]["status"] == "error"


def test_unknown_order_question_offline(db_path):
    result = answer_with_tools(
        "Where is order 9999?", settings=OFFLINE, db_path=db_path
    )
    assert result["answer"] == "Order 9999 was not found."
    assert result["tool_calls"][0]["status"] == "error"


def test_question_without_ids_offline(db_path):
    result = answer_with_tools(
        "Hello, can you help me?", settings=OFFLINE, db_path=db_path
    )
    assert result["tool_calls"] == []
    assert "customer" in result["answer"].lower()


# ---------------------------------------------------------------------------
# Mocked-model path: model requests both tools, results go back, it answers
# ---------------------------------------------------------------------------
def test_model_fn_requests_both_tools_then_answers(db_path):
    calls = []

    def fake_model(messages, tools):
        calls.append((copy.deepcopy(messages), tools))
        if len(calls) == 1:
            # First turn: the model asks for both tools (OpenAI-style,
            # arguments as a JSON string).
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_customer",
                        "type": "function",
                        "function": {
                            "name": "get_customer",
                            "arguments": json.dumps({"customer_id": 2}),
                        },
                    },
                    {
                        "id": "call_order",
                        "type": "function",
                        "function": {
                            "name": "get_order_status",
                            "arguments": json.dumps({"order_id": 1042}),
                        },
                    },
                ],
            }
        # Second turn: answer from the tool results it was sent.
        return {"role": "assistant", "content": EXACT_ANSWER}

    result = answer_with_tools(
        EXACT_QUESTION,
        settings=Settings(openai_api_key="test-key"),
        db_path=db_path,
        model_fn=fake_model,
    )

    assert result["answer"] == EXACT_ANSWER
    assert [call["name"] for call in result["tool_calls"]] == [
        "get_customer",
        "get_order_status",
    ]
    assert result["tool_calls"][0]["arguments"] == {"customer_id": 2}
    assert result["tool_calls"][1]["arguments"] == {"order_id": 1042}
    assert all(call["status"] == "ok" for call in result["tool_calls"])

    # The model was given the tool schemas, and on the second call it
    # received both tool results back as role="tool" messages.
    assert len(calls) == 2
    assert calls[0][1] == TOOL_SCHEMAS
    second_messages = calls[1][0]
    tool_messages = [m for m in second_messages if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_messages] == [
        "call_customer",
        "call_order",
    ]
    customer_result = json.loads(tool_messages[0]["content"])
    order_result = json.loads(tool_messages[1]["content"])
    assert customer_result["customer"]["plan"] == "Premium"
    assert order_result["order"]["status"] == "out_for_delivery"


def test_model_fn_unknown_tool_is_reported_not_raised(db_path):
    calls = []

    def fake_model(messages, tools):
        calls.append(copy.deepcopy(messages))
        if len(calls) == 1:
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_weather",
                        "type": "function",
                        "function": {
                            "name": "get_weather",
                            "arguments": json.dumps({"city": "Chennai"}),
                        },
                    }
                ],
            }
        return {
            "role": "assistant",
            "content": "Sorry, I cannot check the weather.",
        }

    result = answer_with_tools(
        "What is the weather in Chennai?",
        settings=Settings(openai_api_key="test-key"),
        db_path=db_path,
        model_fn=fake_model,
    )
    assert result["answer"] == "Sorry, I cannot check the weather."
    assert result["tool_calls"][0]["name"] == "get_weather"
    assert result["tool_calls"][0]["status"] == "error"
    tool_message = [m for m in calls[1] if m["role"] == "tool"][0]
    assert json.loads(tool_message["content"]) == {
        "ok": False,
        "error": "Unknown tool: get_weather",
    }

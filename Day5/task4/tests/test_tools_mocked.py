"""Unit tests for the CRM and order tools using mocks (Day 5 Task 3).

No real CRM server, PostgreSQL or network is used: the CRM HTTP session
and the SQLAlchemy engine/connection are replaced with unittest.mock
doubles, so each tool is tested in isolation.
"""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import requests
from sqlalchemy.exc import SQLAlchemyError

from app.services.chat_service import ChatService
from app.services.llm import extractive_answer
from app.services.vector_store import RetrievedChunk
from app.tools.customer import build_retry_session, get_customer_details
from app.tools.orders import get_customer_orders, get_order_status

# ---------------------------------------------------------------- CRM tool


def _mock_response(status_code=200, payload=None, json_error=None):
    response = MagicMock()
    response.status_code = status_code
    if json_error is not None:
        response.json.side_effect = json_error
    else:
        response.json.return_value = payload
    return response


def test_crm_tool_success_with_mocked_http():
    session = MagicMock()
    session.get.return_value = _mock_response(
        200,
        {
            "id": 3,
            "name": "Rahul",
            "plan": "Standard",
            "email": "rahul@example.com",
            "city": "Bengaluru",
        },
    )

    result = get_customer_details(
        3, base_url="http://crm.test/", timeout=2.5, session=session
    )

    assert result["ok"] is True
    assert result["customer"]["plan"] == "Standard"
    session.get.assert_called_once_with(
        "http://crm.test/customers/3", timeout=2.5
    )


def test_crm_tool_404_with_mocked_http():
    session = MagicMock()
    session.get.return_value = _mock_response(404, {"detail": "not found"})

    result = get_customer_details(99, base_url="http://crm.test", session=session)

    assert result == {"ok": False, "error": "Customer 99 was not found."}


def test_crm_tool_timeout_with_mocked_http():
    session = MagicMock()
    session.get.side_effect = requests.Timeout()

    result = get_customer_details(3, base_url="http://crm.test", session=session)

    assert result == {
        "ok": False,
        "error": "The CRM service timed out. Please try again later.",
    }


def test_crm_tool_connection_error_with_mocked_http():
    session = MagicMock()
    session.get.side_effect = requests.ConnectionError()

    result = get_customer_details(3, base_url="http://crm.test", session=session)

    assert result == {
        "ok": False,
        "error": "The CRM service is unavailable. Please try again later.",
    }


def test_crm_tool_server_error_and_invalid_json_with_mocked_http():
    session = MagicMock()
    session.get.return_value = _mock_response(500, {})
    result = get_customer_details(3, base_url="http://crm.test", session=session)
    assert result["ok"] is False
    assert "500" in result["error"]

    session.get.return_value = _mock_response(
        200, json_error=ValueError("not json")
    )
    result = get_customer_details(3, base_url="http://crm.test", session=session)
    assert result == {
        "ok": False,
        "error": "The CRM service returned an invalid response.",
    }


def test_crm_retry_session_retries_transient_statuses():
    adapter = build_retry_session().adapters["http://"]
    retry = adapter.max_retries
    assert retry.total == 3
    assert set(retry.status_forcelist) == {429, 500, 502, 503, 504}
    assert retry.allowed_methods == frozenset({"GET"})


# -------------------------------------------------------------- order tools


def _mock_engine(first_row=None, all_rows=None):
    """Engine mock whose connection returns the given mapping rows."""
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    first_result = MagicMock()
    first_result.mappings.return_value.first.return_value = first_row
    all_result = MagicMock()
    all_result.mappings.return_value.all.return_value = all_rows or []
    connection.execute.side_effect = [first_result, all_result]
    return engine, connection


ORDER_ROW = {
    "id": 1042,
    "customer_id": 3,
    "status": "out_for_delivery",
    "ordered_at": date(2026, 3, 10),
    "shipped_at": date(2026, 3, 12),
    "delivered_at": None,
    "estimated_delivery": date(2026, 3, 14),
    "total_amount": Decimal("11998.00"),
}
ITEM_ROWS = [
    {
        "product_name": "Noise-Cancelling Headphones",
        "quantity": 2,
        "unit_price": Decimal("5999.00"),
    }
]


def test_order_status_success_with_mocked_db():
    engine, connection = _mock_engine(ORDER_ROW, ITEM_ROWS)

    result = get_order_status(1042, engine=engine)

    assert result["ok"] is True
    assert result["order"]["status"] == "out_for_delivery"
    assert result["order"]["shipped_at"] == "2026-03-12"
    assert result["order"]["total_amount"] == 11998.0
    assert result["order"]["items"][0]["product_name"] == (
        "Noise-Cancelling Headphones"
    )
    # Parameterised query: the ID is bound, never interpolated into SQL.
    _, params = connection.execute.call_args_list[0].args
    assert params == {"order_id": 1042, "logged_in_customer_id": None}


def test_order_status_missing_order_with_mocked_db():
    engine, _ = _mock_engine(first_row=None)

    result = get_order_status(9999, engine=engine)

    assert result == {"ok": False, "error": "Order 9999 was not found."}


def test_order_status_ownership_refusal_with_mocked_db():
    # Ownership is enforced in the query, so another customer's order
    # simply returns no row for the logged-in customer.
    engine, connection = _mock_engine(first_row=None)

    result = get_order_status(1023, logged_in_customer_id=3, engine=engine)

    assert result["ok"] is False
    assert "don't belong to your account" in result["error"]
    _, params = connection.execute.call_args_list[0].args
    assert params["logged_in_customer_id"] == 3


def test_order_tools_reject_invalid_id_without_touching_db():
    engine = MagicMock()

    assert get_order_status("1042 OR 1=1", engine=engine) == {
        "ok": False,
        "error": "A valid numeric order ID is required.",
    }
    assert get_customer_orders(-1, engine=engine) == {
        "ok": False,
        "error": "A valid numeric customer ID is required.",
    }
    engine.connect.assert_not_called()


def test_order_status_db_error_with_mocked_db():
    engine = MagicMock()
    engine.connect.side_effect = SQLAlchemyError("connection refused")

    result = get_order_status(1042, engine=engine)

    assert result == {
        "ok": False,
        "error": "The order database is unavailable. Please try again later.",
    }


def test_customer_orders_success_with_mocked_db():
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    result_mock = MagicMock()
    result_mock.mappings.return_value.all.return_value = [ORDER_ROW]
    connection.execute.return_value = result_mock

    result = get_customer_orders(3, limit=500, engine=engine)

    assert result["ok"] is True
    assert result["customer_id"] == 3
    assert result["orders"][0]["id"] == 1042
    _, params = connection.execute.call_args.args
    assert params == {"customer_id": 3, "limit": 50}  # limit is clamped


def test_customer_orders_ownership_refusal_without_db():
    engine = MagicMock()

    result = get_customer_orders(1, logged_in_customer_id=3, engine=engine)

    assert result == {
        "ok": False,
        "error": "I can only show orders for your own account.",
    }
    engine.connect.assert_not_called()


# ------------------------------------------- scenario-failure regressions


def test_extractive_answer_does_not_drag_in_unrelated_sentence():
    chunk = RetrievedChunk(
        text=(
            "Employees receive 12 days of casual leave every year. "
            "Employees receive 10 days of sick leave every year."
        ),
        file_name="policy.pdf",
        page=1,
        distance=0.1,
    )
    answer = extractive_answer(
        "How many casual leave days do employees receive?", [chunk]
    )
    assert "12 days of casual leave" in answer
    assert "sick" not in answer


def test_order_answer_includes_items_and_eta_when_asked():
    result = {
        "ok": True,
        "order": {
            **ORDER_ROW,
            "ordered_at": "2026-03-10",
            "shipped_at": "2026-03-12",
            "estimated_delivery": "2026-03-14",
            "total_amount": 11998.0,
            "items": ITEM_ROWS,
        },
    }
    answer = ChatService._format_order_answer(
        "What items are in order 1042 and when will it arrive?", result
    )
    assert "Noise-Cancelling Headphones" in answer
    assert "Estimated delivery is 14 March." in answer

    plain = ChatService._format_order_answer("Where is order 1042?", result)
    assert plain == (
        "Order 1042 was shipped on 12 March and is out for delivery."
    )

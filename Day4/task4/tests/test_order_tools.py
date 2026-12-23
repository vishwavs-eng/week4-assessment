from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.db.seed import seed_sample_orders
from app.tools.orders import get_customer_orders, get_order_status


@pytest.fixture()
def order_engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'orders.db'}")
    assert seed_sample_orders(engine) == 20
    return engine


def test_seed_creates_20_orders_with_items(order_engine):
    with order_engine.connect() as connection:
        orders = connection.execute(text("SELECT COUNT(*) FROM orders")).scalar()
        items = connection.execute(
            text("SELECT COUNT(*) FROM order_items")
        ).scalar()
    assert orders == 20
    assert items == 20


def test_get_order_status_1042(order_engine):
    result = get_order_status(1042, engine=order_engine)
    assert result["ok"] is True
    assert result["order"]["status"] == "out_for_delivery"
    assert result["order"]["shipped_at"] == "2026-03-12"
    assert result["order"]["items"]


def test_order_tools_reject_injection_and_missing_order(order_engine):
    injection = get_order_status("1042 OR 1=1", engine=order_engine)
    assert injection == {
        "ok": False,
        "error": "A valid numeric order ID is required.",
    }

    missing = get_order_status(9999, engine=order_engine)
    assert missing == {"ok": False, "error": "Order 9999 was not found."}


def test_customer_orders_and_ownership_rule(order_engine):
    own = get_customer_orders(
        3, logged_in_customer_id=3, engine=order_engine
    )
    assert own["ok"] is True
    assert len(own["orders"]) == 5
    assert 1042 in [order["id"] for order in own["orders"]]

    other = get_customer_orders(
        1, logged_in_customer_id=3, engine=order_engine
    )
    assert other == {
        "ok": False,
        "error": "I can only show orders for your own account.",
    }

    other_order = get_order_status(
        1023, logged_in_customer_id=3, engine=order_engine
    )
    assert other_order["ok"] is False
    assert "don't belong to your account" in other_order["error"]


def test_readonly_user_sql_only_grants_select():
    sql = Path("db/03_readonly_user.sql").read_text()
    assert "CREATE ROLE assistant_readonly" in sql
    assert "GRANT SELECT ON TABLE orders, order_items" in sql
    assert "GRANT INSERT" not in sql
    assert "GRANT UPDATE" not in sql
    assert "GRANT DELETE" not in sql


def test_chat_answers_five_order_questions(client_and_store, tmp_path):
    client, store, _ = client_and_store
    database_url = f"sqlite:///{tmp_path / 'chat-orders.db'}"
    seed_sample_orders(create_engine(database_url))
    store.settings = replace(store.settings, database_url=database_url)

    cases = [
        (
            {"message": "Where is order 1042?", "session_id": "orders-1"},
            "Order 1042 was shipped on 12 March and is out for delivery.",
        ),
        (
            {
                "message": "What is the status of order 1023?",
                "session_id": "orders-1",
            },
            "Order 1023 was delivered on 6 March.",
        ),
        (
            {
                "message": "Show orders for customer 3",
                "session_id": "orders-1",
            },
            "Customer 3 has 5 recent orders:",
        ),
        (
            {
                "message": "Show my orders",
                "session_id": "orders-1",
                "logged_in_customer_id": 3,
            },
            "1042 (out for delivery, 10 March)",
        ),
        (
            {
                "message": "Show orders for customer 1",
                "session_id": "orders-1",
                "logged_in_customer_id": 3,
            },
            "I can only show orders for your own account.",
        ),
    ]

    for payload, expected in cases:
        response = client.post("/chat", json=payload)
        assert response.status_code == 200
        assert expected in response.json()["answer"]
        assert response.json()["sources"] == []

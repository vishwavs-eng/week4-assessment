import os
from functools import lru_cache
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://assistant_readonly:"
    "assistant_readonly_password@localhost:5432/orders"
)

ORDER_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": (
                "Get the status, shipping dates and items for one order by "
                "its numeric order ID. Use this for order tracking questions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "integer",
                        "description": "The numeric order ID, for example 1042.",
                    }
                },
                "required": ["order_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_orders",
            "description": (
                "List recent orders for one customer by numeric customer ID. "
                "Use this when the user asks which orders a customer placed."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "integer",
                        "description": "The numeric customer ID, for example 3.",
                    }
                },
                "required": ["customer_id"],
                "additionalProperties": False,
            },
        },
    },
]


@lru_cache
def get_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True)


def _engine(database_url: str | None, engine: Engine | None) -> Engine:
    if engine is not None:
        return engine
    return get_engine(database_url or os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL))


def _valid_id(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.isdigit():
        number = int(value)
        return number if number > 0 else None
    return None


def _serialise(row: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        if hasattr(value, "isoformat"):
            result[key] = value.isoformat()
        elif hasattr(value, "quantize"):
            result[key] = float(value)
        else:
            result[key] = value
    return result


def get_order_status(
    order_id: Any,
    logged_in_customer_id: int | None = None,
    database_url: str | None = None,
    engine: Engine | None = None,
) -> dict[str, Any]:
    """Return one order using a parameterised query.

    The model only supplies order_id. It never writes SQL. When a logged-in
    customer is known, ownership is enforced inside the query itself.
    """
    valid_order_id = _valid_id(order_id)
    if valid_order_id is None:
        return {"ok": False, "error": "A valid numeric order ID is required."}

    query = text(
        """
        SELECT id, customer_id, status, ordered_at, shipped_at,
               delivered_at, estimated_delivery, total_amount
        FROM orders
        WHERE id = :order_id
          AND (:logged_in_customer_id IS NULL
               OR customer_id = :logged_in_customer_id)
        """
    )
    items_query = text(
        """
        SELECT product_name, quantity, unit_price
        FROM order_items
        WHERE order_id = :order_id
        ORDER BY id
        """
    )

    try:
        with _engine(database_url, engine).connect() as connection:
            row = connection.execute(
                query,
                {
                    "order_id": valid_order_id,
                    "logged_in_customer_id": logged_in_customer_id,
                },
            ).mappings().first()
            if row is None:
                if logged_in_customer_id is not None:
                    return {
                        "ok": False,
                        "error": (
                            "I can't reveal orders that don't belong to "
                            "your account."
                        ),
                    }
                return {
                    "ok": False,
                    "error": f"Order {valid_order_id} was not found.",
                }

            items = connection.execute(
                items_query, {"order_id": valid_order_id}
            ).mappings().all()
    except SQLAlchemyError:
        return {
            "ok": False,
            "error": "The order database is unavailable. Please try again later.",
        }

    order = _serialise(dict(row))
    order["items"] = [_serialise(dict(item)) for item in items]
    return {"ok": True, "order": order}


def get_customer_orders(
    customer_id: Any,
    logged_in_customer_id: int | None = None,
    limit: int = 10,
    database_url: str | None = None,
    engine: Engine | None = None,
) -> dict[str, Any]:
    """List a customer's recent orders using a parameterised query."""
    valid_customer_id = _valid_id(customer_id)
    if valid_customer_id is None:
        return {"ok": False, "error": "A valid numeric customer ID is required."}

    if (
        logged_in_customer_id is not None
        and valid_customer_id != logged_in_customer_id
    ):
        return {
            "ok": False,
            "error": "I can only show orders for your own account.",
        }

    query = text(
        """
        SELECT id, customer_id, status, ordered_at, shipped_at,
               delivered_at, estimated_delivery, total_amount
        FROM orders
        WHERE customer_id = :customer_id
        ORDER BY ordered_at DESC, id DESC
        LIMIT :limit
        """
    )

    try:
        with _engine(database_url, engine).connect() as connection:
            rows = connection.execute(
                query,
                {
                    "customer_id": valid_customer_id,
                    "limit": max(1, min(limit, 50)),
                },
            ).mappings().all()
    except SQLAlchemyError:
        return {
            "ok": False,
            "error": "The order database is unavailable. Please try again later.",
        }

    return {
        "ok": True,
        "customer_id": valid_customer_id,
        "orders": [_serialise(dict(row)) for row in rows],
    }

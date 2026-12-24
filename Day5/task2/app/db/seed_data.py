from datetime import date, timedelta
from decimal import Decimal

PRODUCTS = [
    ("Wireless Mouse", Decimal("899.00")),
    ("Mechanical Keyboard", Decimal("3499.00")),
    ("USB-C Hub", Decimal("1999.00")),
    ("Laptop Stand", Decimal("1499.00")),
    ("Noise-Cancelling Headphones", Decimal("5999.00")),
]
STATUSES = ["delivered", "shipped", "out_for_delivery", "processing", "delivered"]


def _sample_orders() -> list[dict]:
    orders: list[dict] = []
    for index in range(20):
        order_id = 1023 + index
        ordered_at = date(2026, 3, 1) + timedelta(days=index)
        status = STATUSES[index % len(STATUSES)]
        product, price = PRODUCTS[index % len(PRODUCTS)]
        quantity = 1 + (index % 2)
        orders.append(
            {
                "id": order_id,
                "customer_id": (index % 5) + 1,
                "status": status,
                "ordered_at": ordered_at,
                "shipped_at": (
                    ordered_at + timedelta(days=2)
                    if status in {"shipped", "out_for_delivery", "delivered"}
                    else None
                ),
                "delivered_at": (
                    ordered_at + timedelta(days=5)
                    if status == "delivered"
                    else None
                ),
                "estimated_delivery": ordered_at + timedelta(days=4),
                "total_amount": price * quantity,
                "items": [
                    {
                        "product_name": product,
                        "quantity": quantity,
                        "unit_price": price,
                    }
                ],
            }
        )

    # Match the expected-output example in the task exactly.
    orders[-1].update(
        {
            "customer_id": 3,
            "status": "out_for_delivery",
            "ordered_at": date(2026, 3, 10),
            "shipped_at": date(2026, 3, 12),
            "delivered_at": None,
            "estimated_delivery": date(2026, 3, 14),
        }
    )
    return orders


SAMPLE_ORDERS = _sample_orders()

from sqlalchemy import delete, insert
from sqlalchemy.engine import Engine

from app.db.schema import metadata, order_items, orders
from app.db.seed_data import SAMPLE_ORDERS


def seed_sample_orders(engine: Engine) -> int:
    """Create the tables if needed and load the 20 sample orders.

    Run this with an admin/write database user. The assistant itself only
    uses the read-only user.
    """
    metadata.create_all(engine)
    sample_ids = [order["id"] for order in SAMPLE_ORDERS]

    with engine.begin() as connection:
        connection.execute(
            delete(order_items).where(order_items.c.order_id.in_(sample_ids))
        )
        connection.execute(delete(orders).where(orders.c.id.in_(sample_ids)))

        for order in SAMPLE_ORDERS:
            connection.execute(
                insert(orders).values(
                    **{key: value for key, value in order.items() if key != "items"}
                )
            )
            for item in order["items"]:
                connection.execute(
                    insert(order_items).values(order_id=order["id"], **item)
                )

    return len(SAMPLE_ORDERS)

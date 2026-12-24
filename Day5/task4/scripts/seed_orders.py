"""Seed the 20 sample orders using an admin/write database connection.

Example:
    SEED_DATABASE_URL=postgresql+psycopg://orders_admin:...@localhost:5432/orders \
        python scripts/seed_orders.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine

from app.db.seed import seed_sample_orders


def main() -> None:
    database_url = os.getenv("SEED_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("Set SEED_DATABASE_URL to an admin database URL.")
    count = seed_sample_orders(create_engine(database_url))
    print(f"Seeded {count} orders.")


if __name__ == "__main__":
    main()

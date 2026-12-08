"""Create the schema and load the synthetic dataset.

    python -m app.db.seed            # seed only if the database is empty
    python -m app.db.seed --reset    # drop everything and re-seed

The backend also calls `ensure_seeded()` on start-up to initialize a fresh database.
"""
from __future__ import annotations

import argparse
import importlib
import logging
import sys
import time

from psycopg import sql
from sqlalchemy import Connection, select, text

from ..config import REPO_ROOT, get_settings
from .models import LOAD_ORDER, Base, Dealer
from .session import get_engine

log = logging.getLogger("salesrevive.seed")
DATA_DIR = REPO_ROOT / "data"


def _generator():
    """Import data/generate.py (it lives outside the backend package)."""
    if str(DATA_DIR) not in sys.path:
        sys.path.insert(0, str(DATA_DIR))
    return importlib.import_module("generate")


def _copy_to_postgres(conn: Connection, table_name: str, frame) -> None:
    """Stream seed rows through COPY instead of many remote INSERT round trips."""
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table_name),
        sql.SQL(", ").join(map(sql.Identifier, frame.columns)),
    )
    rows = frame.astype(object).where(frame.notna(), None)
    with conn.connection.driver_connection.cursor() as cursor, cursor.copy(statement) as copy:
        for row in rows.itertuples(index=False, name=None):
            copy.write_row(row)


def seed(reset: bool = False, seed_value: int | None = None, tables: dict | None = None) -> dict[str, int]:
    """(Re)build the database. Returns row counts per table.

    `tables` lets tests pass already-generated data instead of generating again.
    """
    t0 = time.time()
    seed_value = get_settings().data_seed if seed_value is None else seed_value
    counts = {}
    with get_engine().begin() as conn:
        postgres = conn.dialect.name == "postgresql"
        if postgres:
            # Serialize the first cold starts across instances. The lock releases on commit or rollback.
            conn.execute(text("SELECT pg_advisory_xact_lock(761463255)"))
        if reset:
            Base.metadata.drop_all(conn)
        Base.metadata.create_all(conn)
        if conn.scalar(select(Dealer.dealer_id).limit(1)) is not None:
            return {}
        tables = tables if tables is not None else _generator().generate(seed_value)
        for src, dst in LOAD_ORDER:
            df = tables[src]
            if postgres and conn.dialect.driver == "psycopg":
                _copy_to_postgres(conn, dst, df)
            else:
                df.to_sql(dst, conn, if_exists="append", index=False, chunksize=10_000)
            counts[dst] = len(df)
    log.info("Seeded %d tables in %.1fs (seed=%d)", len(counts), time.time() - t0, seed_value)
    return counts


def ensure_seeded() -> None:
    """Seed on first start; a no-op afterwards."""
    seed()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="Create and seed the SalesRevive database.")
    ap.add_argument("--reset", action="store_true", help="drop all tables and re-seed")
    ap.add_argument("--seed", type=int, default=None, help="random seed (default: DATA_SEED from .env)")
    args = ap.parse_args()
    counts = seed(reset=args.reset, seed_value=args.seed)
    for name, n in counts.items():
        print(f"  {name:24s} {n:>8,d}")


if __name__ == "__main__":
    main()

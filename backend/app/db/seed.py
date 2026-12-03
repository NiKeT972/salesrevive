"""Create the schema and load the synthetic dataset.

    python -m app.db.seed            # seed only if the database is empty
    python -m app.db.seed --reset    # drop everything and re-seed

The backend also calls `ensure_seeded()` on start-up, so a fresh deployment (e.g. a Hugging
Face Space that restarted) always has data.
"""
from __future__ import annotations

import argparse
import importlib
import logging
import sys
import time

from sqlalchemy import Engine, func, inspect, select

from ..config import REPO_ROOT, get_settings
from .models import LOAD_ORDER, Base, Dealer
from .session import get_engine, session_scope

log = logging.getLogger("salesrevive.seed")
DATA_DIR = REPO_ROOT / "data"


def _generator():
    """Import data/generate.py (it lives outside the backend package)."""
    if str(DATA_DIR) not in sys.path:
        sys.path.insert(0, str(DATA_DIR))
    return importlib.import_module("generate")


def is_seeded(engine: Engine) -> bool:
    if not inspect(engine).has_table("dealers"):
        return False
    with session_scope() as s:
        return (s.scalar(select(func.count()).select_from(Dealer)) or 0) > 0


def seed(reset: bool = False, seed_value: int | None = None, tables: dict | None = None) -> dict[str, int]:
    """(Re)build the database. Returns row counts per table.

    `tables` lets tests pass already-generated data instead of generating again.
    """
    engine = get_engine()
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    if not reset and is_seeded(engine):
        log.info("Database already seeded; nothing to do (use --reset to rebuild).")
        return {}
    t0 = time.time()
    seed_value = get_settings().data_seed if seed_value is None else seed_value
    tables = tables if tables is not None else _generator().generate(seed_value)
    counts = {}
    with engine.begin() as conn:
        for src, dst in LOAD_ORDER:
            df = tables[src]
            df.to_sql(dst, conn, if_exists="append", index=False, chunksize=10_000)
            counts[dst] = len(df)
    log.info("Seeded %d tables in %.1fs (seed=%d)", len(counts), time.time() - t0, seed_value)
    return counts


def ensure_seeded() -> None:
    """Seed on first start; a no-op afterwards."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    if not is_seeded(engine):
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

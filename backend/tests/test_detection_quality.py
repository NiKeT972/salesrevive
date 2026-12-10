"""Guards detection quality against the hidden ground truth (seed 42, default as-of date).

Full multi-seed numbers come from eval/run_eval.py; this test only stops regressions.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app.db.models import HiddenGroundTruth
from app.db.session import session_scope
from app.recovery_detection import detect

AS_OF = date(2026, 9, 30)


def test_detection_precision_recall_and_seasonal_trap(seeded_db):
    with session_scope() as s:
        items = detect(s, AS_OF)
        truth = {g.dealer_id: (g.cause, g.onset_date) for g in s.scalars(select(HiddenGroundTruth))}
    real = {d for d, (c, onset) in truth.items()
            if c != "seasonal_dip" and date.fromisoformat(onset) <= AS_OF - timedelta(days=21)}
    seasonal = {d for d, (c, _) in truth.items() if c == "seasonal_dip"}
    flagged = {i.dealer_id for i in items if i.flagged}
    precision = len(flagged & real) / len(flagged)
    recall = len(flagged & real) / len(real)
    assert precision >= 0.85, precision
    assert recall >= 0.75, recall
    assert len(flagged & seasonal) <= 1
    # Flagged + watchlist should leave very few real problems unseen.
    seen = flagged | {i.dealer_id for i in items if i.watchlist}
    assert len(seen & real) / len(real) >= 0.90


def test_top_of_priority_list_is_real(seeded_db):
    with session_scope() as s:
        items = [i for i in detect(s, AS_OF) if i.flagged]
        truth = {g.dealer_id: g.cause for g in s.scalars(select(HiddenGroundTruth))}
    top = items[:20]
    real_share = sum(truth.get(i.dealer_id) not in (None, "seasonal_dip") for i in top) / len(top)
    assert real_share >= 0.9

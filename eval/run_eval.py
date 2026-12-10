"""Evaluate the Sales Intelligence agent against the hidden ground truth.

    python eval/run_eval.py                         # seeds 42, 7, 123 at 2026-09-30
    python eval/run_eval.py --seeds 42 --as-of 2026-08-15

Each seed is a different synthetic world, built in its own throw-away SQLite database
(a child process per seed, so settings and caches never leak between worlds). Results are
printed and written to eval/results.md and eval/results.json for the README.

Ground truth is read ONLY here, after the agent has produced its output.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(__file__).resolve().parent
DETECTABLE_AFTER = timedelta(days=21)  # a problem that began days ago cannot show in 90-day sales yet

# true cause -> the label the agent should give
EXPECTED_LABEL = {"competitor_switch": "category_decline", "credit_issue": "payment_delay",
                  "lost_key_product": "lost_key_product", "slow_decline": "broad_decline",
                  "inactive": "inactive"}


def worker(seed: int, as_of: date) -> dict:
    """Runs inside a child process with DATABASE_URL pointing at a fresh file."""
    sys.path.insert(0, str(ROOT / "backend"))
    from sqlalchemy import select

    from app.db.models import HiddenGroundTruth
    from app.db.seed import seed as seed_db
    from app.db.session import session_scope
    from app.recovery_detection import detect

    seed_db(reset=True, seed_value=seed)
    with session_scope() as s:
        t0 = time.perf_counter()
        items = detect(s, as_of)
        runtime = time.perf_counter() - t0
        truth = {g.dealer_id: (g.cause, g.onset_date) for g in s.scalars(select(HiddenGroundTruth))}

    def is_real(did: str) -> bool:
        cause, onset = truth.get(did, (None, None))
        return cause not in (None, "seasonal_dip") and date.fromisoformat(onset) <= as_of - DETECTABLE_AFTER

    real = {i.dealer_id for i in items if is_real(i.dealer_id)}
    seasonal = {d for d, (c, _) in truth.items() if c == "seasonal_dip"}
    healthy = {i.dealer_id for i in items} - set(truth)

    def score(flagged: set[str]) -> dict:
        tp = len(flagged & real)
        return {"flagged": len(flagged), "precision": tp / len(flagged) if flagged else 0.0,
                "recall": tp / len(real) if real else 0.0, "seasonal_flagged": len(flagged & seasonal),
                "healthy_flagged": len(flagged & healthy)}

    agent = {i.dealer_id for i in items if i.flagged}
    naive_yoy = {i.dealer_id for i in items
                 if i.high_value_inactive or (i.recent.seasonal_change_pct or 0) <= -10}
    naive_qoq = {i.dealer_id for i in items if (i.previous_change_pct or 0) <= -10}

    labelled = [(truth[i.dealer_id][0], i.hypothesis) for i in items if i.flagged and i.dealer_id in real]
    correct = sum(EXPECTED_LABEL[c] == h for c, h in labelled)
    per_cause = Counter(c for c, _ in labelled)
    per_cause_ok = Counter(c for c, h in labelled if EXPECTED_LABEL[c] == h)
    real_causes = Counter(truth[d][0] for d in real)

    ranked = [i.dealer_id for i in items if i.flagged]
    top = ranked[:20]
    return {
        "seed": seed, "as_of": as_of.isoformat(), "dealers": len(items), "real_problems": len(real),
        "noise_pct": items[0].noise_pct if items else None, "runtime_s": round(runtime, 2),
        "agent": score(agent), "baseline_yoy_10pct": score(naive_yoy), "baseline_vs_last_quarter": score(naive_qoq),
        "watchlist": sum(i.watchlist for i in items),
        "watchlist_real": sum(i.watchlist and i.dealer_id in real for i in items),
        "root_cause_accuracy": correct / len(labelled) if labelled else 0.0,
        "root_cause_by_cause": {c: {"correct": per_cause_ok[c], "total": per_cause[c]} for c in sorted(per_cause)},
        "recall_by_cause": {c: (per_cause[c] / n) for c, n in sorted(real_causes.items())},
        "top20_real_share": sum(d in real for d in top) / len(top) if top else 0.0,
        "confusion": Counter(f"{c} -> {h}" for c, h in labelled).most_common(),
    }


def run_child(seed: int, as_of: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="salesrevive-eval-") as tmp:
        env = {**os.environ, "DATABASE_URL": f"sqlite:///{(Path(tmp) / 'eval.db').as_posix()}",
               "GROQ_API_KEY": "", "APP_MODE": "demo", "LOG_LEVEL": "WARNING"}
        out = subprocess.run([sys.executable, __file__, "--worker", "--seeds", str(seed), "--as-of", as_of],
                             env=env, capture_output=True, text=True, cwd=ROOT)
        if out.returncode != 0:
            raise RuntimeError(f"seed {seed} failed:\n{out.stderr[-2000:]}")
        return json.loads(out.stdout.strip().splitlines()[-1])


def mean(rows: list[dict], *path: str) -> float:
    vals = []
    for r in rows:
        v = r
        for p in path:
            v = v[p]
        vals.append(v)
    return sum(vals) / len(vals)


def report(rows: list[dict]) -> str:
    n = len(rows)
    lines = [f"# Sales Intelligence evaluation", "",
             f"Synthetic worlds: seeds {', '.join(str(r['seed']) for r in rows)} · as-of {rows[0]['as_of']} · "
             f"300 dealers each. A problem counts as detectable once it is at least "
             f"{DETECTABLE_AFTER.days} days old. Numbers are averages over the {n} worlds.", "",
             "## Detection", "",
             "| Method | Flagged | Precision | Recall | Healthy dealers flagged | Seasonal dips flagged |",
             "|---|---|---|---|---|---|"]
    for key, label in (("baseline_vs_last_quarter", "Naive: down ≥10% vs previous 90 days"),
                       ("baseline_yoy_10pct", "Simple: down ≥10% vs same period last year"),
                       ("agent", "**SalesRevive agent** (noise-aware + corroborating signals)")):
        lines.append(f"| {label} | {mean(rows, key, 'flagged'):.0f} | {mean(rows, key, 'precision'):.0%} | "
                     f"{mean(rows, key, 'recall'):.0%} | {mean(rows, key, 'healthy_flagged'):.1f} | "
                     f"{mean(rows, key, 'seasonal_flagged'):.1f} of 14 |")
    seen = (mean(rows, "agent", "recall") * mean(rows, "real_problems") + mean(rows, "watchlist_real")) \
        / mean(rows, "real_problems")
    lines += ["", f"Weaker declines go to a **watchlist** for the field officer (no case opened): "
              f"{mean(rows, 'watchlist'):.0f} dealers on average, of which {mean(rows, 'watchlist_real'):.1f} "
              f"are real problems. Flagged + watchlist together cover **{seen:.0%}** of real problems.", "",
              f"Normal year-on-year swing of a healthy dealer (robust spread): ±{mean(rows, 'noise_pct'):.0f}%.", "",
              "## Root cause (rules) on correctly flagged dealers", "",
              f"Accuracy: **{mean(rows, 'root_cause_accuracy'):.0%}**", "",
              "| True cause | Correct label | Recall of this cause |", "|---|---|---|"]
    causes = sorted({c for r in rows for c in r["recall_by_cause"]})
    for c in causes:
        ok = sum(r["root_cause_by_cause"].get(c, {}).get("correct", 0) for r in rows)
        tot = sum(r["root_cause_by_cause"].get(c, {}).get("total", 0) for r in rows)
        rec = sum(r["recall_by_cause"].get(c, 0) for r in rows) / n
        lines.append(f"| {c} | {ok}/{tot} ({ok / tot:.0%}) | {rec:.0%} |" if tot else f"| {c} | 0/0 | {rec:.0%} |")
    lines += ["", "## Ranking", "",
              f"Share of real problems among the top-20 by priority score: **{mean(rows, 'top20_real_share'):.0%}**", "",
              f"Detection runtime per world: {mean(rows, 'runtime_s'):.1f} s (300 dealers, ~195k invoice lines).", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, nargs="+", default=[42, 7, 123])
    ap.add_argument("--as-of", default="2026-09-30")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.worker:
        print(json.dumps(worker(args.seeds[0], date.fromisoformat(args.as_of)), default=str))
        return
    rows = []
    for s in args.seeds:
        print(f"Evaluating seed {s} …", flush=True)
        rows.append(run_child(s, args.as_of))
    md = report(rows)
    print("\n" + md)
    (OUT_DIR / "results.md").write_text(md, encoding="utf-8")
    (OUT_DIR / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Written to {OUT_DIR / 'results.md'}")


if __name__ == "__main__":
    main()

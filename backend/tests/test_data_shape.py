"""Shape, integrity and realism checks for the synthetic dataset (data/generate.py)."""
from __future__ import annotations

import codecs
import re
from pathlib import Path

import pandas as pd

import generate as gen

REPO_ROOT = Path(__file__).resolve().parents[2]
CAUSES = {"competitor_switch", "credit_issue", "lost_key_product", "seasonal_dip", "slow_decline", "inactive"}


def _period_sales(inv: pd.DataFrame, start: str, end: str) -> pd.Series:
    m = (inv.invoice_date >= start) & (inv.invoice_date <= end)
    return inv[m].groupby("dealer_id").amount.sum()


# ------------------------------------------------------------------ shape
def test_table_sizes(tables):
    t = tables
    assert len(t["dealers"]) == 300
    assert t["sales_hierarchy"].role.value_counts().to_dict() == {"FSO": 40, "ASM": 12, "RSM": 4, "NH": 1}
    assert 55 <= len(t["products"]) <= 65
    assert set(t["products"].category) == {"tanks", "cpvc_pipes", "upvc_pipes", "fittings", "solvents"}
    assert len(t["offers"]) == 15
    assert len(t["targets"]) == 300 * 24
    assert len(t["invoices"]) > 100_000


def test_invoice_window_is_24_months(tables):
    inv = tables["invoices"]
    assert inv.invoice_date.min() == gen.DATA_START.isoformat()
    assert inv.invoice_date.max() <= gen.DATA_END.isoformat()
    assert inv.invoice_date.str[:7].nunique() == 24


def test_ids_unique(tables):
    assert tables["dealers"].dealer_id.is_unique
    assert tables["dealers"].name.is_unique
    assert tables["sales_hierarchy"].employee_id.is_unique
    assert tables["products"].sku.is_unique
    assert tables["products"].name.is_unique
    assert tables["invoices"].line_id.is_unique


# ------------------------------------------------------------------ integrity
def test_hierarchy_links(tables):
    h = tables["sales_hierarchy"].set_index("employee_id")
    for emp_id, row in h.iterrows():
        if row.role == "NH":
            assert pd.isna(row.manager_id)
            continue
        boss = h.loc[row.manager_id]
        assert {"FSO": "ASM", "ASM": "RSM", "RSM": "NH"}[row.role] == boss.role
        if row.role != "RSM":
            assert boss.zone == row.zone


def test_dealers_assigned_to_fso_in_same_zone(tables):
    h = tables["sales_hierarchy"].set_index("employee_id")
    d = tables["dealers"]
    assert (h.loc[d.fso_id, "role"].values == "FSO").all()
    assert (h.loc[d.fso_id, "zone"].values == d.zone.values).all()


def test_invoice_foreign_keys_and_amounts(tables):
    inv = tables["invoices"]
    assert set(inv.dealer_id) <= set(tables["dealers"].dealer_id)
    assert set(inv.sku) <= set(tables["products"].sku)
    assert (inv.qty >= 1).all()
    assert (inv.amount - inv.qty * inv.unit_price).abs().max() < 0.05
    # An invoice belongs to exactly one dealer and one date.
    per_inv = inv.groupby("invoice_id")[["dealer_id", "invoice_date"]].nunique()
    assert (per_inv == 1).all().all()


def test_offers_have_valid_rules(tables):
    o = tables["offers"]
    assert (o.valid_from < o.valid_to).all()
    assert (o.discount_pct >= 0).all() and (o.discount_pct <= 10).all()
    tiers = {"Platinum", "Gold", "Silver"}
    assert all(set(x.split(",")) <= tiers for x in o.eligible_tiers)
    assert set(o.category) <= {"tanks", "cpvc_pipes", "upvc_pipes", "fittings", "solvents", "any"}
    asof = gen.DEFAULT_AS_OF.isoformat()
    active = o[(o.valid_from <= asof) & (o.valid_to >= asof)]
    assert 10 <= len(active) < len(o), "some offers must be expired/not started for eligibility tests"


# ------------------------------------------------------------------ privacy / fiction
def test_contact_details_are_fake(tables):
    for df in (tables["dealers"], tables["sales_hierarchy"]):
        assert df.phone.str.fullmatch(r"\+91 90000 [0-2]\d{4}").all()
        assert df.email.str.endswith("@example.com").all()


def test_no_real_company_names_anywhere(tables):
    # Names are stored ROT13-encoded so the words themselves never appear in the repo.
    banned = [codecs.decode(w, "rot13") for w in ("fvagrk", "jryfcha")]
    text = " ".join(df.astype(str).to_string() for df in tables.values()).lower()
    for word in banned:
        assert word not in text
    for path in REPO_ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".md", ".yaml", ".bat", ".sh", ".txt", ".example"} \
                and not any(part in {"_reference", ".venv", "node_modules", ".git"} for part in path.parts):
            body = path.read_text("utf-8", errors="ignore").lower()
            for word in banned:
                assert word not in body, f"{word!r} found in {path}"


# ------------------------------------------------------------------ realism
def test_tier_sizes_are_ordered(tables):
    rev = tables["invoices"].groupby("dealer_id").amount.sum()
    by_tier = rev.groupby(tables["dealers"].set_index("dealer_id").tier).median()
    assert by_tier["Platinum"] > by_tier["Gold"] > by_tier["Silver"]


def test_monsoon_dip_and_festive_peak(tables):
    monthly = tables["invoices"].groupby(tables["invoices"].invoice_date.str[:7]).amount.sum()
    assert monthly["2025-08"] < 0.8 * monthly["2025-10"]
    assert monthly["2026-08"] < 0.8 * monthly["2026-04"]


def test_whatsapp_opt_in_mix(tables):
    share = tables["dealers"].whatsapp_opt_in.mean()
    assert 0.5 < share < 0.9


# ------------------------------------------------------------------ injected problems
def test_problem_share_and_causes(tables):
    gt = tables["ground_truth"]
    assert 0.20 <= len(gt) / 300 <= 0.30
    assert set(gt.cause) == CAUSES
    assert gt.dealer_id.is_unique
    assert (gt.is_real_problem == (gt.cause != "seasonal_dip")).all()


def test_inactive_dealers_stop_ordering(tables):
    gt, inv = tables["ground_truth"], tables["invoices"]
    for r in gt[gt.cause == "inactive"].itertuples():
        after = inv[(inv.dealer_id == r.dealer_id) & (inv.invoice_date >= r.onset_date)]
        assert after.empty


def test_lost_key_product_stops_but_dealer_keeps_buying(tables):
    gt, inv = tables["ground_truth"], tables["invoices"]
    for r in gt[gt.cause == "lost_key_product"].itertuples():
        mine = inv[inv.dealer_id == r.dealer_id]
        after = mine[mine.invoice_date >= r.onset_date]
        before = mine[mine.invoice_date < r.onset_date]
        assert r.affected_sku in set(before.sku)
        assert r.affected_sku not in set(after.sku)
        assert not after.empty


def test_credit_issue_dealers_have_unpaid_statements(tables):
    gt, pay = tables["ground_truth"], tables["payments"]
    credit = set(gt[gt.cause == "credit_issue"].dealer_id)
    unpaid = set(pay[pay.paid_on.isna()].dealer_id)
    assert credit <= unpaid
    assert len(unpaid - credit) == 0, "healthy dealers should not have unpaid statements"


def test_competitor_switch_hits_one_category(tables):
    gt, inv = tables["ground_truth"], tables["invoices"]
    drops = []
    for r in gt[gt.cause == "competitor_switch"].itertuples():
        mine = inv[inv.dealer_id == r.dealer_id]
        cat = mine[mine.category == r.affected_category]
        now = _period_sales(cat, "2026-07-01", "2026-09-30").sum()
        ly = _period_sales(cat, "2025-07-01", "2025-09-30").sum()
        drops.append(now / ly - 1)
    assert pd.Series(drops).median() < -0.4


def test_seasonal_dips_look_bad_vs_last_quarter_but_fine_vs_last_year(tables):
    """The trap the agent must avoid: a big quarter-on-quarter drop that is normal for the season."""
    gt, inv = tables["ground_truth"], tables["invoices"]
    ids = gt[gt.cause == "seasonal_dip"].dealer_id
    now = _period_sales(inv, "2026-07-01", "2026-09-30").reindex(ids)
    prev_q = _period_sales(inv, "2026-04-01", "2026-06-30").reindex(ids)
    last_y = _period_sales(inv, "2025-07-01", "2025-09-30").reindex(ids)
    assert (now / prev_q - 1).median() < -0.35
    assert abs((now / last_y - 1).median()) < 0.20


def test_real_problems_decline_more_than_healthy(tables):
    gt, inv = tables["ground_truth"], tables["invoices"]
    yoy = (_period_sales(inv, "2026-07-01", "2026-09-30").reindex(tables["dealers"].dealer_id).fillna(0)
           / _period_sales(inv, "2025-07-01", "2025-09-30").reindex(tables["dealers"].dealer_id) - 1)
    real = gt[gt.is_real_problem].dealer_id
    healthy = sorted(set(tables["dealers"].dealer_id) - set(gt.dealer_id))
    assert abs(yoy[healthy].median()) < 0.15
    assert yoy[real].median() < -0.30


# ------------------------------------------------------------------ reproducibility
def test_same_seed_same_data(tables):
    again = gen.generate(42)
    for name in tables:
        pd.testing.assert_frame_equal(tables[name], again[name])


def test_different_seed_different_data(tables):
    other = gen.generate(7)
    for name in ("dealers", "invoices", "ground_truth"):
        assert not tables[name].equals(other[name])

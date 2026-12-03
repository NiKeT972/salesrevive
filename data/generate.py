"""Generate the synthetic Aqualine Industries dataset (seeded, reproducible).

Usage:
    python data/generate.py                # writes CSVs to data/generated/
    python data/generate.py --seed 7 --out somewhere/

Everything is fictional: the company, dealers, people, phone numbers (+91 90000 xxxxx),
emails (@example.com), products and offers. See data/README.md for every table.

Hidden tables (ground_truth, dealer_profiles) are for evaluation and simulation only;
the agents must never read them.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalog as C  # noqa: E402
from sales_sim import DealerProfile, simulate_orders  # noqa: E402

DATA_START = date(2024, 10, 1)
DATA_END = date(2026, 9, 30)      # 24 full months; also the default "as of" date
DEFAULT_AS_OF = DATA_END
N_DEALERS = 300
TIER_DISCOUNT = {"Platinum": 0.12, "Gold": 0.08, "Silver": 0.05}
ZONE_WEIGHTS = {"N": 0.28, "S": 0.26, "E": 0.18, "W": 0.28}
CREDIT_DAYS = 30


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _person(rng: np.random.Generator) -> str:
    return f"{rng.choice(C.FIRST_NAMES)} {rng.choice(C.LAST_NAMES)}"


# --------------------------------------------------------------------------- masters
def make_hierarchy(rng: np.random.Generator) -> pd.DataFrame:
    """1 national head → 4 RSMs (one per zone) → 12 ASMs → 40 FSOs."""
    rows, n = [], 0

    def add(emp_id, role, zone, manager, title):
        nonlocal n
        n += 1
        name = _person(rng)
        rows.append({"employee_id": emp_id, "name": name, "role": role, "title": title, "zone": zone,
                     "manager_id": manager,
                     "email": f"{_slug(name)}.{emp_id.lower()}@example.com",
                     "phone": f"+91 90000 1{n:04d}"})

    add("NH01", "NH", "ALL", None, "National Sales Head")
    for z in C.ZONES:
        rsm = f"RSM-{z}"
        add(rsm, "RSM", z, "NH01", f"Regional Sales Manager, {C.ZONE_NAMES[z]}")
        asms = [f"ASM-{z}{i}" for i in range(1, 4)]
        for a in asms:
            add(a, "ASM", z, rsm, f"Area Sales Manager, {C.ZONE_NAMES[z]}")
        for i in range(1, 11):
            add(f"FSO-{z}{i:02d}", "FSO", z, asms[(i - 1) % 3], f"Field Sales Officer, {C.ZONE_NAMES[z]}")
    return pd.DataFrame(rows)


def make_products(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    prefix = {"tanks": "TNK", "cpvc_pipes": "CPV", "upvc_pipes": "UPV", "fittings": "FIT", "solvents": "SOL"}
    for cat in C.CATEGORIES:
        lo, hi = C.MARGIN_RANGE[cat]
        for i, (name, price) in enumerate(C.PRODUCT_SPECS[cat], 1):
            rows.append({"sku": f"{prefix[cat]}-{i:03d}", "name": name, "category": cat,
                         "category_label": C.CATEGORY_LABEL[cat], "list_price": float(price),
                         "margin_pct": round(float(rng.uniform(lo, hi)) * 100, 1)})
    return pd.DataFrame(rows)


def make_offers() -> pd.DataFrame:
    # Most schemes run across the "as of" date; a few are deliberately expired or not yet started
    # so the eligibility rules have something to reject.
    special = {"MONSOON-TANK-8": (date(2026, 6, 1), date(2026, 9, 15)),   # expired by default as-of
               "FESTIVE-ALL-6": (date(2026, 9, 20), date(2026, 11, 30)),
               "SWR-PROJECT-5": (date(2026, 12, 1), date(2027, 3, 31))}   # not started yet
    rows = []
    for code, name, typ, tiers, cat, min_order, disc, max_disc, desc in C.OFFERS:
        start, end = special.get(code, (date(2026, 4, 1), date(2027, 3, 31)))
        rows.append({"offer_id": code, "name": name, "offer_type": typ, "eligible_tiers": tiers,
                     "category": cat, "min_order_value": float(min_order), "discount_pct": float(disc),
                     "max_discount_value": float(max_disc), "valid_from": start.isoformat(),
                     "valid_to": end.isoformat(), "description": desc})
    return pd.DataFrame(rows)


def make_dealers(rng: np.random.Generator, hierarchy: pd.DataFrame) -> pd.DataFrame:
    combos = [(p, s) for p in C.SHOP_PREFIX for s in C.SHOP_SUFFIX]
    picks = rng.choice(len(combos), size=N_DEALERS, replace=False)
    zones = rng.choice(list(ZONE_WEIGHTS), size=N_DEALERS, p=list(ZONE_WEIGHTS.values()))
    tiers = rng.choice(C.TIERS, size=N_DEALERS, p=C.TIER_SHARE)
    opt_in_p = {"Platinum": 0.85, "Gold": 0.75, "Silver": 0.60}
    rows = []
    for i in range(N_DEALERS):
        did = f"D{i + 1:04d}"
        z, tier = zones[i], tiers[i]
        city, state = C.ZONES[z][rng.integers(len(C.ZONES[z]))]
        fsos = hierarchy[(hierarchy.role == "FSO") & (hierarchy.zone == z)].employee_id.tolist()
        name = " ".join(combos[picks[i]])
        credit = C.TIER_PROFILE[tier]["credit"] * rng.lognormal(0, 0.2)
        onboarded = date(2012, 1, 1) + timedelta(days=int(rng.integers(0, 365 * 12)))
        rows.append({"dealer_id": did, "name": name, "city": city, "state": state, "zone": z, "tier": tier,
                     "credit_limit": float(round(credit, -4)), "contact_person": _person(rng),
                     "phone": f"+91 90000 0{i + 1:04d}",
                     "email": f"{_slug(name)}.{did.lower()}@example.com",
                     "whatsapp_opt_in": bool(rng.random() < opt_in_p[tier]),
                     "fso_id": fsos[rng.integers(len(fsos))],
                     "onboarded_on": onboarded.isoformat()})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- behaviour
def make_profiles(rng: np.random.Generator, dealers: pd.DataFrame, products: pd.DataFrame) -> list[DealerProfile]:
    by_cat = {c: products[products.category == c].sku.tolist() for c in C.CATEGORIES}
    profiles = []
    for d in dealers.itertuples():
        tp = C.TIER_PROFILE[d.tier]
        # Category mix: every dealer sells some of everything, with a dealer-specific emphasis.
        alpha = np.array([3.0, 2.5, 2.5, 2.0, 0.8]) * (1.5 if d.tier == "Platinum" else 1.0)
        mix = dict(zip(C.CATEGORIES, np.round(rng.dirichlet(alpha), 4)))
        favourites, key_sku, key_cat, best = {}, None, None, -1.0
        for cat in C.CATEGORIES:
            k = int(rng.integers(2, 5))
            skus = rng.choice(by_cat[cat], size=k, replace=False).tolist()
            w = rng.dirichlet(np.ones(k) * 1.5)
            favourites[cat] = [[s, round(float(x), 4)] for s, x in zip(skus, w)]
            top = int(np.argmax(w))
            if cat != "solvents" and mix[cat] * w[top] > best:
                best, key_sku, key_cat = mix[cat] * w[top], skus[top], cat
        profiles.append(DealerProfile(
            dealer_id=d.dealer_id, tier=d.tier,
            base_monthly=float(tp["monthly"] * rng.lognormal(0, 0.35)),
            orders_per_month=float(tp["orders"] * rng.lognormal(0, 0.2)),
            growth=float(rng.normal(0.06, 0.05)),
            seasonal_amp=float(rng.uniform(0.8, 1.2)),
            tier_discount=TIER_DISCOUNT[d.tier], mix=mix, favourites=favourites,
            key_sku=key_sku, key_category=key_cat, data_start=DATA_START.isoformat()))
    return profiles


def inject_problems(rng: np.random.Generator, profiles: list[DealerProfile]) -> pd.DataFrame:
    """Give ~25% of dealers a hidden problem; return the ground-truth table."""
    counts = {c: int(round(share * N_DEALERS)) for c, share in C.PROBLEM_MIX.items()}
    pool = list(rng.permutation(len(profiles)))
    # Make sure some high-value dealers go fully inactive (the "high-value inactive" trigger).
    n_inactive = counts["inactive"]
    big = [i for i in pool if profiles[i].tier in ("Platinum", "Gold")][: n_inactive // 2]
    rest = [i for i in pool if i not in big]
    chosen: dict[str, list[int]] = {"inactive": big + rest[: n_inactive - len(big)]}
    taken = set(chosen["inactive"])
    pool = [i for i in pool if i not in taken]
    for cause, n in counts.items():
        if cause == "inactive":
            continue
        chosen[cause], pool = pool[:n], pool[n:]

    end = np.datetime64(DATA_END)
    rows = []
    for cause, idxs in chosen.items():
        for i in idxs:
            p = profiles[i]
            p.cause, affected_cat, affected_sku = cause, None, None
            if cause == "competitor_switch":
                # The competitor takes most of one big category. Boost it so the dent is visible.
                cat = max(("tanks", "cpvc_pipes", "upvc_pipes"), key=lambda c: p.mix[c])
                p.mix = _boost(p.mix, cat, max(p.mix[cat], rng.uniform(0.40, 0.60)))
                onset = end - int(rng.integers(45, 150))
                p.params = {"category": cat, "factor": round(float(rng.uniform(0.10, 0.40)), 2)}
                affected_cat = cat
            elif cause == "credit_issue":
                delay_start = end - int(rng.integers(80, 160))
                onset = delay_start + int(rng.integers(25, 40))   # orders stop after the payment delay
                p.params = {"residual": round(float(rng.uniform(0.03, 0.12)), 2),
                            "delay_start": str(delay_start)}
            elif cause == "lost_key_product":
                p.mix = _boost(p.mix, p.key_category, max(p.mix[p.key_category], rng.uniform(0.40, 0.55)))
                key_share = float(rng.uniform(0.65, 0.85))
                p.favourites[p.key_category] = _set_key_share(p.favourites[p.key_category], p.key_sku, key_share)
                onset = end - int(rng.integers(45, 150))
                p.params = {"key_share": round(key_share, 2)}
                affected_cat, affected_sku = p.key_category, p.key_sku
            elif cause == "seasonal_dip":
                p.seasonal_amp = float(rng.uniform(2.2, 2.8))  # strongly seasonal every year: not a real problem
                onset = np.datetime64(date(DATA_END.year, 7, 1))
            elif cause == "slow_decline":
                onset = end - int(rng.integers(150, 270))
                days_to_end = int((end - onset).astype(int))
                end_factor = float(rng.uniform(0.50, 0.70))
                p.params = {"slope_per_day": (1 - end_factor) / days_to_end, "floor": 0.30}
            else:  # inactive
                onset = end - int(rng.integers(35, 110))
            p.onset = str(onset)
            rows.append({"dealer_id": p.dealer_id, "cause": cause,
                         "is_real_problem": cause != "seasonal_dip", "onset_date": p.onset,
                         "affected_category": affected_cat, "affected_sku": affected_sku,
                         "payment_delay_start": p.params.get("delay_start")})
    return pd.DataFrame(rows).sort_values("dealer_id").reset_index(drop=True)


def _boost(mix: dict, cat: str, new_share: float) -> dict:
    """Set one category's share and rescale the others so shares still sum to 1."""
    rest = 1 - mix[cat]
    out = {c: (new_share if c == cat else v * (1 - new_share) / rest) for c, v in mix.items()}
    return {c: round(float(v), 4) for c, v in out.items()}


def _set_key_share(favs: list, key: str, share: float) -> list:
    others = [f for f in favs if f[0] != key]
    tot = sum(w for _, w in others) or 1.0
    return [[key, round(share, 4)]] + [[s, round(w / tot * (1 - share), 4)] for s, w in others]


# --------------------------------------------------------------------------- transactions
def make_invoices(rng: np.random.Generator, profiles: list[DealerProfile], products: pd.DataFrame) -> pd.DataFrame:
    price = dict(zip(products.sku, products.list_price))
    lines = []
    for p in profiles:
        lines.extend(simulate_orders(p, DATA_START, DATA_END, rng, price))
    df = pd.DataFrame(lines).sort_values(["invoice_date", "dealer_id", "sku"]).reset_index(drop=True)
    # One invoice per dealer per order day.
    keys = df[["dealer_id", "invoice_date"]].drop_duplicates().reset_index(drop=True)
    keys["invoice_id"] = [f"INV{i + 1:06d}" for i in range(len(keys))]
    df = df.merge(keys, on=["dealer_id", "invoice_date"])
    df["line_id"] = np.arange(1, len(df) + 1)
    return df[["line_id", "invoice_id", "invoice_date", "dealer_id", "sku", "category", "qty", "unit_price", "amount"]]


def make_payments(rng: np.random.Generator, invoices: pd.DataFrame, profiles: list[DealerProfile]) -> pd.DataFrame:
    """Monthly statements: billed amount, due date and when (if) it was paid."""
    prof = {p.dealer_id: p for p in profiles}
    inv = invoices.assign(month=invoices.invoice_date.str[:7])
    monthly = inv.groupby(["dealer_id", "month"], as_index=False).amount.sum()
    rows = []
    for r in monthly.itertuples():
        month_end = (pd.Timestamp(r.month + "-01") + pd.offsets.MonthEnd(0)).date()
        due = month_end + timedelta(days=CREDIT_DAYS)
        p = prof[r.dealer_id]
        late = int(min(25, rng.exponential(5)))  # normal dealers pay on time or a little late
        paid = due + timedelta(days=late)
        if p.cause == "credit_issue" and month_end >= date.fromisoformat(p.params["delay_start"]) - timedelta(days=31):
            paid = None  # statements from around the delay onwards are still unpaid
        rows.append({"dealer_id": r.dealer_id, "month": r.month, "billed_amount": round(r.amount, 2),
                     "due_date": due.isoformat(), "paid_on": paid.isoformat() if paid else None})
    return pd.DataFrame(rows)


def make_targets(profiles: list[DealerProfile]) -> pd.DataFrame:
    """Monthly targets: planned demand (+8%), set in advance, so injected problems are not in them."""
    rows = []
    months = pd.period_range(DATA_START, DATA_END, freq="M")
    for p in profiles:
        for m in months:
            yrs = (m.start_time.date() - DATA_START).days / 365.25
            seas = sum(share * max(0.1, 1 + (C.SEASONALITY[c][m.month - 1] - 1)) for c, share in p.mix.items())
            tgt = p.base_monthly * (1.08 + p.growth) ** yrs * seas * 1.08
            rows.append({"dealer_id": p.dealer_id, "month": str(m), "target_amount": float(round(tgt, -3))})
    return pd.DataFrame(rows)


def make_profile_table(rng: np.random.Generator, profiles: list[DealerProfile]) -> pd.DataFrame:
    """Hidden per-dealer behaviour for the simulation (responsiveness drives reply rates)."""
    return pd.DataFrame([{"dealer_id": p.dealer_id, "responsiveness": round(float(rng.beta(2.5, 2.5)), 3),
                          "profile_json": p.to_json()} for p in profiles])


# --------------------------------------------------------------------------- entry points
def generate(seed: int = 42) -> dict[str, pd.DataFrame]:
    """Build every table. Same seed → identical output."""
    rng = np.random.default_rng(seed)
    hierarchy = make_hierarchy(rng)
    products = make_products(rng)
    offers = make_offers()
    dealers = make_dealers(rng, hierarchy)
    profiles = make_profiles(rng, dealers, products)
    truth = inject_problems(rng, profiles)
    invoices = make_invoices(rng, profiles, products)
    return {
        "sales_hierarchy": hierarchy,
        "products": products,
        "offers": offers,
        "dealers": dealers,
        "targets": make_targets(profiles),
        "invoices": invoices,
        "payments": make_payments(rng, invoices, profiles),
        "ground_truth": truth,                       # hidden: evaluation only
        "dealer_profiles": make_profile_table(rng, profiles),  # hidden: simulation only
    }


HIDDEN_TABLES = ("ground_truth", "dealer_profiles")


def write_csv(tables: dict[str, pd.DataFrame], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate the synthetic SalesRevive dataset.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "generated")
    args = ap.parse_args()
    tables = generate(args.seed)
    write_csv(tables, args.out)
    for name, df in tables.items():
        print(f"{name:16s} {len(df):>8,d} rows")
    inv = tables["invoices"]
    print(f"Revenue total: ₹{inv.amount.sum() / 1e7:,.1f} crore over {inv.invoice_date.min()} → {inv.invoice_date.max()}")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()

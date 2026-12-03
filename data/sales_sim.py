"""Day-level sales engine for one synthetic dealer.

`DealerProfile` holds a dealer's hidden behaviour (size, ordering rhythm, product mix,
seasonality, injected problem). `simulate_orders` turns a profile into invoice lines for
any date range, so the same engine creates the 24-month history (data/generate.py) and
the 60-day forward simulation used by the Measurement step.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Optional

import numpy as np

from catalog import CATEGORIES, SEASONALITY

DAYS_PER_MONTH = 30.4
MIN_LINE_VALUE = 400.0  # ₹: smaller category slices of an order are dropped
ORDER_REGULARITY = 4.0  # gamma shape for gaps between orders (1 = random, higher = steadier)


@dataclass
class DealerProfile:
    dealer_id: str
    tier: str
    base_monthly: float              # typical monthly purchase (₹) at the start of the data window
    orders_per_month: float
    growth: float                    # yearly growth rate of underlying demand
    seasonal_amp: float              # 1.0 = normal seasonality, >2 = strongly seasonal dealer
    tier_discount: float             # trade discount off list price
    mix: dict[str, float]            # category -> share of revenue
    favourites: dict[str, list[list]]  # category -> [[sku, weight], ...]
    key_sku: str
    key_category: str
    data_start: str                  # ISO date the growth curve is anchored to
    cause: Optional[str] = None      # injected problem (None = healthy)
    onset: Optional[str] = None      # ISO date the problem starts
    params: dict = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @classmethod
    def from_json(cls, s: str) -> "DealerProfile":
        return cls(**json.loads(s))


def day_range(start: date, end: date) -> np.ndarray:
    """Inclusive array of numpy datetime64[D] days."""
    return np.arange(np.datetime64(start), np.datetime64(end + timedelta(days=1)), dtype="datetime64[D]")


def _months(days: np.ndarray) -> np.ndarray:
    """Calendar month 1..12 for each day."""
    return (days.astype("datetime64[M]").astype(int) % 12) + 1


def _problem_multiplier(p: DealerProfile, cat: str, days: np.ndarray) -> np.ndarray:
    """Multiplier (0..1) the injected problem applies to one category's demand."""
    m = np.ones(len(days))
    if not p.cause or not p.onset or p.cause == "seasonal_dip":
        return m  # seasonal dealers are handled through seasonal_amp only
    since = (days - np.datetime64(p.onset)).astype(int)  # days since onset (negative = before)
    after = since >= 0
    if p.cause == "inactive":
        m[after] = 0.0
    elif p.cause == "credit_issue":
        m[after] = p.params["residual"]
    elif p.cause == "competitor_switch" and cat == p.params["category"]:
        ramp = np.clip(since / 21.0, 0, 1)  # the switch completes over three weeks
        m = 1 - ramp * (1 - p.params["factor"])
    elif p.cause == "lost_key_product" and cat == p.key_category:
        m[after] = 1 - p.params["key_share"]
    elif p.cause == "slow_decline":
        slope = p.params["slope_per_day"]
        m = np.clip(1 - slope * np.maximum(since, 0), p.params["floor"], 1)
    return m


def expected_daily(p: DealerProfile, days: np.ndarray, month_noise: Optional[np.ndarray] = None,
                   extra_mult: Optional[np.ndarray] = None) -> dict[str, np.ndarray]:
    """Expected revenue per day for each category (before order-level randomness)."""
    years = (days - np.datetime64(p.data_start)).astype(int) / 365.25
    trend = (1 + p.growth) ** years
    month_idx = _months(days) - 1
    base = p.base_monthly / DAYS_PER_MONTH * trend
    if month_noise is not None:
        base = base * month_noise
    if extra_mult is not None:
        base = base * extra_mult
    out = {}
    for cat in CATEGORIES:
        share = p.mix.get(cat, 0.0)
        if share <= 0:
            continue
        seas = np.maximum(0.1, 1 + p.seasonal_amp * (np.asarray(SEASONALITY[cat])[month_idx] - 1))
        out[cat] = base * share * seas * _problem_multiplier(p, cat, days)
    return out


def _monthly_noise(days: np.ndarray, rng: np.random.Generator, sigma: float = 0.08) -> np.ndarray:
    """One random factor per calendar month (busy and quiet months happen)."""
    months = days.astype("datetime64[M]")
    uniq, inv = np.unique(months, return_inverse=True)
    factors = rng.lognormal(-sigma**2 / 2, sigma, size=len(uniq))
    return factors[inv]


def simulate_orders(p: DealerProfile, start: date, end: date, rng: np.random.Generator,
                    net_price: dict[str, float], extra_mult: Optional[np.ndarray] = None) -> list[dict]:
    """Generate invoice lines (one dict per SKU line) for `p` between start and end inclusive.

    net_price maps sku -> list price; the dealer's tier discount is applied here.
    extra_mult (optional, per day) lets the simulation add a recovery uplift.
    """
    days = day_range(start, end)
    exp_c = expected_daily(p, days, _monthly_noise(days, rng), extra_mult)
    if not exp_c:
        return []
    cats = list(exp_c)
    mat = np.vstack([exp_c[c] for c in cats])  # categories × days
    total = mat.sum(axis=0)

    # Order frequency follows activity, but less than proportionally (fewer AND smaller orders).
    healthy = p.base_monthly / DAYS_PER_MONTH * (1 + p.growth) ** (
        (days - np.datetime64(p.data_start)).astype(int) / 365.25)
    activity = np.clip(total / healthy, 0, 2.5)
    lam = p.orders_per_month / DAYS_PER_MONTH * np.sqrt(activity)
    weekday = (days.astype(int) + 3) % 7  # 0 = Monday (1970-01-01 was a Thursday)
    lam = lam * np.where(weekday == 6, 0.25, 1.12)  # Sundays are quiet
    lam = np.minimum(lam, 0.9)

    # Dealers re-order on a fairly regular rhythm: gaps between orders follow a gamma
    # distribution (shape 4) in "expected-orders" time, much steadier than daily coin flips.
    cum = np.cumsum(lam)
    gaps = rng.gamma(ORDER_REGULARITY, 1 / ORDER_REGULARITY, size=int(cum[-1] * 1.5) + 10)
    arrivals = np.cumsum(gaps) - rng.random() * gaps[0]
    arrivals = arrivals[(arrivals >= 0) & (arrivals < cum[-1])]
    order_days = np.unique(np.searchsorted(cum, arrivals))
    order_days = order_days[order_days < len(days)]
    cum_mat = np.hstack([np.zeros((len(cats), 1)), np.cumsum(mat, axis=1)])  # running revenue per category

    lines: list[dict] = []
    prev = None
    for d in order_days:
        if total[d] <= 0:
            continue
        # Each order restocks what the dealer sold since the previous one.
        if prev is None:
            backlog = mat[:, d] / max(lam[d], 1e-6)
        else:
            backlog = cum_mat[:, d + 1] - cum_mat[:, prev + 1]
        prev = d
        if backlog.sum() <= 0:
            continue
        value = backlog.sum() * rng.lognormal(-0.03, 0.25)
        shares = backlog / backlog.sum()
        split = rng.dirichlet(shares * 25 + 1e-3)
        day_str = str(days[d])
        for ci, cat in enumerate(cats):
            v_cat = value * split[ci]
            if v_cat < MIN_LINE_VALUE:
                continue
            favs = [(s, w) for s, w in p.favourites.get(cat, [])
                    if not (p.cause == "lost_key_product" and s == p.key_sku and day_str >= p.onset)]
            if not favs:
                continue
            skus, weights = zip(*favs)
            weights = np.asarray(weights, dtype=float) / sum(weights)
            k = 1 if v_cat < 25_000 or len(skus) == 1 else 2
            picked = rng.choice(len(skus), size=k, replace=False, p=weights)
            pw = weights[picked] / weights[picked].sum()
            for idx, frac in zip(picked, pw):
                sku = skus[idx]
                slice_value = v_cat * frac
                if net_price[sku] > slice_value:
                    # A small slice buys something affordable from the dealer's usual range.
                    cheap = [s for s in skus if net_price[s] <= slice_value]
                    if cheap:
                        sku = cheap[rng.integers(len(cheap))]
                unit = round(net_price[sku] * (1 - p.tier_discount), 2)
                # Stochastic rounding keeps expected revenue unbiased even for costly items
                # (a ₹5k slice of a ₹40k tank becomes one tank 1 time in 8, not every time).
                exact = slice_value / unit
                qty = int(exact) + int(rng.random() < exact - int(exact))
                if qty == 0:
                    continue
                lines.append({"dealer_id": p.dealer_id, "invoice_date": day_str, "sku": sku,
                              "category": cat, "qty": qty, "unit_price": unit,
                              "amount": round(qty * unit, 2)})
    return lines

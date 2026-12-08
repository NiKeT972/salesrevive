"""Seasonality-aware detection using only dealer, sales, target and payment records."""
from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import median
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from .db.models import Dealer, InvoiceLine, Payment, Target
from .db.seed import _generator

DAY = timedelta(days=1)
WINDOW = 90 * DAY


def data_bounds() -> tuple[date, date]:
    generator = _generator()
    return generator.DATA_START, generator.DATA_END


def last_year(value: date) -> date:
    year = value.year - 1
    return date(year, value.month, min(value.day, monthrange(year, value.month)[1]))


def change(actual: float, baseline: float | None) -> float | None:
    if not baseline:
        return None
    return round(100 * (actual / baseline - 1), 4)


class Window(BaseModel):
    start: date
    end: date
    revenue: float | None
    orders: int | None


class Comparison(BaseModel):
    actual: Window
    seasonal: Window
    seasonal_change_pct: float | None
    target: float | None
    target_variance: float | None


class ProductChange(BaseModel):
    key: str
    actual: float
    seasonal: float
    change_pct: float | None


class Evidence(BaseModel):
    last_order: date | None
    days_since_order: int | None
    overdue_balance: float
    oldest_overdue: date | None
    categories: list[ProductChange]
    skus: list[ProductChange]
    seasonal_median_order: float | None


Cause = Literal["inactive", "payment_delay", "lost_key_product", "category_decline",
                "broad_decline", "seasonal_dip", "undetermined"]


class Detection(BaseModel):
    dealer_id: str
    dealer_name: str
    tier: str
    as_of: date
    flagged: bool
    high_value_inactive: bool
    revenue_shortfall: float | None
    recent: Comparison
    previous: Window
    previous_change_pct: float | None
    mtd: Comparison
    qtd: Comparison
    ytd: Comparison
    hypothesis: Cause
    explanation: str
    evidence: Evidence


@dataclass
class SalesWindow:
    orders: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    categories: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    skus: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    total: float = 0

    def add_order(self, invoice: str, amount: float) -> None:
        self.orders[invoice] += amount
        self.total += amount

    def add_product(self, category: str, sku: str, amount: float | None) -> None:
        if amount is not None:
            self.categories[category] += amount
            self.skus[sku] += amount


def prorated_target(months: dict[str, float], start: date, end: date) -> float | None:
    total = 0.0
    cursor = start
    while cursor <= end:
        amount = months.get(cursor.strftime("%Y-%m"))
        if amount is None:
            return None
        month_end = date(cursor.year, cursor.month, monthrange(cursor.year, cursor.month)[1])
        through = min(month_end, end)
        total += amount * ((through - cursor).days + 1) / month_end.day
        cursor = through + DAY
    return round(total, 2)


def product_changes(actual: dict[str, float], seasonal: dict[str, float]) -> list[ProductChange]:
    keys = actual.keys() | seasonal.keys()
    changes = []
    for key in keys:
        actual_amount = round(actual.get(key, 0), 2)
        seasonal_amount = round(seasonal.get(key, 0), 2)
        changes.append(ProductChange(key=key, actual=actual_amount, seasonal=seasonal_amount,
                                     change_pct=change(actual_amount, seasonal_amount)))
    return sorted(
        changes,
        key=lambda item: (-(item.seasonal - item.actual), item.key),
    )


def explain(flagged: bool, previous_pct: float | None, recent: Comparison,
            evidence: Evidence) -> tuple[Cause, str]:
    if not flagged:
        if previous_pct is not None and previous_pct <= -10 and recent.seasonal_change_pct is not None:
            return "seasonal_dip", "Sales fell from the preceding period and are within or above the seasonal baseline."
        return "undetermined", "The available comparisons do not establish a material decline."
    if evidence.days_since_order is not None and evidence.days_since_order >= 30:
        return "inactive", f"The last order was {evidence.days_since_order} days before the snapshot."
    if evidence.overdue_balance > 0 and (recent.actual.orders or 0) < (recent.seasonal.orders or 0):
        return "payment_delay", f"Order frequency fell and ₹{evidence.overdue_balance:,.2f} was overdue at the snapshot."
    seasonal = recent.seasonal.revenue or 0
    for sku in evidence.skus:
        if sku.actual == 0 and sku.seasonal >= 0.15 * seasonal and sku.seasonal > 0:
            return "lost_key_product", f"SKU {sku.key} had ₹{sku.seasonal:,.2f} in matched sales and no recent sales."
    for category in evidence.categories:
        loss = category.seasonal - category.actual
        if category.change_pct is not None and category.change_pct <= -30 and loss >= 0.6 * (
            seasonal - (recent.actual.revenue or 0)
        ):
            return "category_decline", f"{category.key} accounts for ₹{loss:,.2f} of the seasonal shortfall."
    if sum(item.change_pct is not None and item.change_pct <= -10 for item in evidence.categories) >= 2:
        return "broad_decline", "Sales fell by at least 10% in multiple categories compared with last year."
    return "undetermined", "The seasonal decline is measurable, but the available signals do not identify a likely cause."


def detect(session: Session, as_of: date, dealer_id: str | None = None) -> list[Detection]:
    data_start, _ = data_bounds()
    recent_start = as_of - WINDOW + DAY
    previous_start = recent_start - WINDOW
    starts = {
        "recent": recent_start,
        "mtd": as_of.replace(day=1),
        "qtd": as_of.replace(month=1 + 3 * ((as_of.month - 1) // 3), day=1),
        "ytd": as_of.replace(month=1, day=1),
    }
    periods = {name: (start, as_of) for name, start in starts.items()}
    periods.update({name + "_seasonal": (last_year(start), last_year(as_of)) for name, start in starts.items()})
    periods["previous"] = (previous_start, recent_start - DAY)

    dealers = select(Dealer)
    # Group sales in the database so only order totals and the product evidence reach the app.
    orders = select(InvoiceLine.dealer_id, InvoiceLine.invoice_date, InvoiceLine.invoice_id,
                    func.sum(InvoiceLine.amount)).where(
        InvoiceLine.invoice_date <= as_of.isoformat()
    ).group_by(InvoiceLine.dealer_id, InvoiceLine.invoice_date, InvoiceLine.invoice_id)
    in_recent = InvoiceLine.invoice_date.between(recent_start.isoformat(), as_of.isoformat())
    in_season = InvoiceLine.invoice_date.between(last_year(recent_start).isoformat(), last_year(as_of).isoformat())
    products = select(
        InvoiceLine.dealer_id, InvoiceLine.category, InvoiceLine.sku,
        func.sum(case((in_recent, InvoiceLine.amount))),
        func.sum(case((in_season, InvoiceLine.amount))),
    ).where(or_(in_recent, in_season)).group_by(InvoiceLine.dealer_id, InvoiceLine.category, InvoiceLine.sku)
    targets = select(Target.dealer_id, Target.month, Target.target_amount)
    overdue = select(Payment.dealer_id, Payment.due_date, Payment.billed_amount).where(
        Payment.due_date < as_of.isoformat(),
        or_(Payment.paid_on.is_(None), Payment.paid_on > as_of.isoformat()))
    if dealer_id is not None:
        dealers = dealers.where(Dealer.dealer_id == dealer_id)
        orders = orders.where(InvoiceLine.dealer_id == dealer_id)
        products = products.where(InvoiceLine.dealer_id == dealer_id)
        targets = targets.where(Target.dealer_id == dealer_id)
        overdue = overdue.where(Payment.dealer_id == dealer_id)

    sales: dict[str, dict[str, SalesWindow]] = defaultdict(lambda: defaultdict(SalesWindow))
    last_orders: dict[str, str] = {}
    iso_periods = [(name, start.isoformat(), end.isoformat()) for name, (start, end) in periods.items()]
    for dealer, day, invoice, amount in session.execute(orders).yield_per(5000):
        last_orders[dealer] = max(day, last_orders.get(dealer, day))
        for name, start, end in iso_periods:
            if start <= day <= end:
                sales[dealer][name].add_order(invoice, amount)
    for dealer, category, sku, recent_amount, seasonal_amount in session.execute(products):
        sales[dealer]["recent"].add_product(category, sku, recent_amount)
        sales[dealer]["recent_seasonal"].add_product(category, sku, seasonal_amount)

    dealer_targets: dict[str, dict[str, float]] = defaultdict(dict)
    for dealer, month, amount in session.execute(targets):
        dealer_targets[dealer][month] = amount
    balances: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for dealer, due, amount in session.execute(overdue):
        balances[dealer].append((due, amount))

    results = []
    for dealer in session.scalars(dealers):
        key = dealer.dealer_id
        dealer_sales = sales[key]
        windows = {}
        for name, (start, end) in periods.items():
            aggregate = dealer_sales[name]
            covered = start >= data_start and start >= date.fromisoformat(dealer.onboarded_on)
            windows[name] = Window(start=start, end=end,
                                   revenue=round(aggregate.total, 2) if covered else None,
                                   orders=len(aggregate.orders) if covered else None)
        comparisons = {}
        for name in starts:
            actual, seasonal = windows[name], windows[name + "_seasonal"]
            target = prorated_target(dealer_targets[key], actual.start, actual.end)
            comparisons[name] = Comparison(
                actual=actual, seasonal=seasonal, target=target,
                seasonal_change_pct=change(actual.revenue, seasonal.revenue) if actual.revenue is not None else None,
                target_variance=round(actual.revenue - target, 2)
                if actual.revenue is not None and target is not None else None,
            )
        recent = comparisons["recent"]
        previous = windows["previous"]
        previous_pct = change(recent.actual.revenue, previous.revenue) if recent.actual.revenue is not None else None
        last = date.fromisoformat(last_orders[key]) if key in last_orders else None
        days_idle = (as_of - last).days if last else None
        established = max(recent.seasonal.orders or 0, previous.orders or 0) >= 3
        inactive = dealer.tier in {"Gold", "Platinum"} and established and days_idle is not None and days_idle >= 30
        flagged = inactive or (recent.seasonal_change_pct is not None and recent.seasonal_change_pct <= -10)
        actual_sales, seasonal_sales = dealer_sales["recent"], dealer_sales["recent_seasonal"]
        matched = seasonal_sales.orders if recent.seasonal.orders else {}
        due = balances[key]
        evidence = Evidence(
            last_order=last, days_since_order=days_idle,
            overdue_balance=round(sum(amount for _, amount in due), 2),
            oldest_overdue=min((day for day, _ in due), default=None),
            categories=product_changes(actual_sales.categories, seasonal_sales.categories)
            if recent.seasonal.revenue is not None else [],
            skus=product_changes(actual_sales.skus, seasonal_sales.skus)
            if recent.seasonal.revenue is not None else [],
            seasonal_median_order=round(median(matched.values()), 2) if matched else None,
        )
        cause, explanation = explain(flagged, previous_pct, recent, evidence)
        comparable = recent.actual.revenue is not None and recent.seasonal.revenue is not None
        results.append(Detection(
            dealer_id=key, dealer_name=dealer.name, tier=dealer.tier, as_of=as_of, flagged=flagged,
            high_value_inactive=inactive, recent=recent, previous=previous, previous_change_pct=previous_pct,
            mtd=comparisons["mtd"], qtd=comparisons["qtd"], ytd=comparisons["ytd"],
            revenue_shortfall=round(max(0, recent.seasonal.revenue - recent.actual.revenue), 2)
            if comparable else None, hypothesis=cause, explanation=explanation, evidence=evidence,
        ))
    return sorted(results, key=lambda result: (not result.flagged, result.revenue_shortfall is None,
                                              -(result.revenue_shortfall or 0), result.dealer_id))

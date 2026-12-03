"""Read-only endpoints over the synthetic master and sales data (never the hidden tables)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from ..db.models import Dealer, Employee, InvoiceLine, Offer, Product
from ..db.session import session_scope

router = APIRouter(prefix="/api", tags=["data"])


@router.get("/summary")
def summary() -> dict:
    """Headline counts, the data window and monthly revenue for the overview chart."""
    with session_scope() as s:
        first, last = s.execute(select(func.min(InvoiceLine.invoice_date), func.max(InvoiceLine.invoice_date))).one()
        month = func.substr(InvoiceLine.invoice_date, 1, 7)
        monthly = s.execute(select(month, func.sum(InvoiceLine.amount)).group_by(month).order_by(month)).all()
        tiers = s.execute(select(Dealer.tier, func.count()).group_by(Dealer.tier)).all()
        zones = s.execute(select(Dealer.zone, func.count()).group_by(Dealer.zone)).all()
        return {
            "company": "Aqualine Industries (fictional)",
            "synthetic": True,
            "data_window": {"first": first, "last": last},
            "counts": {
                "dealers": s.scalar(select(func.count()).select_from(Dealer)),
                "employees": s.scalar(select(func.count()).select_from(Employee)),
                "products": s.scalar(select(func.count()).select_from(Product)),
                "offers": s.scalar(select(func.count()).select_from(Offer)),
                "invoice_lines": s.scalar(select(func.count()).select_from(InvoiceLine)),
            },
            "dealers_by_tier": dict(tiers),
            "dealers_by_zone": dict(zones),
            "monthly_revenue": [{"month": m, "revenue": round(v, 2)} for m, v in monthly],
        }


@router.get("/dealers")
def dealers(zone: Optional[str] = None, tier: Optional[str] = None,
            limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict:
    with session_scope() as s:
        q = select(Dealer)
        if zone:
            q = q.where(Dealer.zone == zone)
        if tier:
            q = q.where(Dealer.tier == tier)
        total = s.scalar(select(func.count()).select_from(q.subquery()))
        rows = s.scalars(q.order_by(Dealer.dealer_id).limit(limit).offset(offset)).all()
        return {"total": total, "items": [_row(r) for r in rows]}


@router.get("/dealers/{dealer_id}")
def dealer(dealer_id: str) -> dict:
    with session_scope() as s:
        d = s.get(Dealer, dealer_id)
        if not d:
            raise HTTPException(404, f"Dealer {dealer_id} not found")
        return _row(d)


@router.get("/offers")
def offers() -> list[dict]:
    with session_scope() as s:
        return [_row(o) for o in s.scalars(select(Offer).order_by(Offer.offer_id))]


@router.get("/hierarchy")
def hierarchy() -> list[dict]:
    with session_scope() as s:
        return [_row(e) for e in s.scalars(select(Employee).order_by(Employee.employee_id))]


def _row(obj) -> dict:
    return {c.key: getattr(obj, c.key) for c in obj.__table__.columns}

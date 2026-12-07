"""ORM models for the synthetic Aqualine Industries data.

Tables prefixed `hidden_` hold ground truth and simulation-only behaviour. Agent code must
never query them; only the evaluation scripts and the forward simulation may.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Employee(Base):
    """Sales hierarchy: NH → RSM → ASM → FSO."""
    __tablename__ = "sales_hierarchy"
    employee_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(8), index=True)  # FSO | ASM | RSM | NH
    title: Mapped[str] = mapped_column(String(80))
    zone: Mapped[str] = mapped_column(String(4))
    manager_id: Mapped[Optional[str]] = mapped_column(ForeignKey("sales_hierarchy.employee_id"), nullable=True)
    email: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(24))


class Dealer(Base):
    __tablename__ = "dealers"
    dealer_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(60))
    state: Mapped[str] = mapped_column(String(60))
    zone: Mapped[str] = mapped_column(String(4), index=True)
    tier: Mapped[str] = mapped_column(String(10), index=True)
    credit_limit: Mapped[float] = mapped_column(Float)
    contact_person: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(24))
    email: Mapped[str] = mapped_column(String(160))
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean)
    fso_id: Mapped[str] = mapped_column(ForeignKey("sales_hierarchy.employee_id"), index=True)
    onboarded_on: Mapped[str] = mapped_column(String(10))


class Product(Base):
    __tablename__ = "products"
    sku: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(20), index=True)
    category_label: Mapped[str] = mapped_column(String(40))
    list_price: Mapped[float] = mapped_column(Float)
    margin_pct: Mapped[float] = mapped_column(Float)


class Offer(Base):
    """Approved schemes. Eligibility is checked in code, never by the LLM."""
    __tablename__ = "offers"
    offer_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    offer_type: Mapped[str] = mapped_column(String(20))
    eligible_tiers: Mapped[str] = mapped_column(String(40))  # comma-separated
    category: Mapped[str] = mapped_column(String(20))        # a category or "any"
    min_order_value: Mapped[float] = mapped_column(Float)
    discount_pct: Mapped[float] = mapped_column(Float)
    max_discount_value: Mapped[float] = mapped_column(Float)
    valid_from: Mapped[str] = mapped_column(String(10))
    valid_to: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(Text)


class Target(Base):
    __tablename__ = "targets"
    dealer_id: Mapped[str] = mapped_column(ForeignKey("dealers.dealer_id"), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    target_amount: Mapped[float] = mapped_column(Float)


class InvoiceLine(Base):
    __tablename__ = "invoices"
    line_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[str] = mapped_column(String(12), index=True)
    invoice_date: Mapped[str] = mapped_column(String(10))
    dealer_id: Mapped[str] = mapped_column(ForeignKey("dealers.dealer_id"))
    sku: Mapped[str] = mapped_column(ForeignKey("products.sku"))
    category: Mapped[str] = mapped_column(String(20))
    qty: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float] = mapped_column(Float)
    amount: Mapped[float] = mapped_column(Float)

    __table_args__ = (Index("ix_invoices_dealer_date", "dealer_id", "invoice_date"),
                      Index("ix_invoices_date", "invoice_date"))


class Payment(Base):
    """Monthly statement per dealer: due date and payment date (NULL = still unpaid)."""
    __tablename__ = "payments"
    dealer_id: Mapped[str] = mapped_column(ForeignKey("dealers.dealer_id"), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    billed_amount: Mapped[float] = mapped_column(Float)
    due_date: Mapped[str] = mapped_column(String(10))
    paid_on: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)


class HiddenGroundTruth(Base):
    """The injected cause per problem dealer. Evaluation only."""
    __tablename__ = "hidden_ground_truth"
    dealer_id: Mapped[str] = mapped_column(ForeignKey("dealers.dealer_id"), primary_key=True)
    cause: Mapped[str] = mapped_column(String(24))
    is_real_problem: Mapped[bool] = mapped_column(Boolean)
    onset_date: Mapped[str] = mapped_column(String(10))
    affected_category: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    affected_sku: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)
    payment_delay_start: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)


class HiddenDealerProfile(Base):
    """Hidden dealer behaviour for the forward simulation only."""
    __tablename__ = "hidden_dealer_profiles"
    dealer_id: Mapped[str] = mapped_column(ForeignKey("dealers.dealer_id"), primary_key=True)
    responsiveness: Mapped[float] = mapped_column(Float)
    profile_json: Mapped[str] = mapped_column(Text)


class RecoveryCase(Base):
    """Durable workflow state for one dealer and analysis snapshot."""
    __tablename__ = "recovery_cases"

    case_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    dealer_id: Mapped[str] = mapped_column(ForeignKey("dealers.dealer_id"), index=True)
    opened_on: Mapped[date]
    clock_on: Mapped[date]
    followup_due_on: Mapped[date]
    next_escalation_on: Mapped[date | None]
    owner_id: Mapped[str] = mapped_column(ForeignKey("sales_hierarchy.employee_id"))
    status: Mapped[str] = mapped_column(String(16))
    review_status: Mapped[str] = mapped_column(String(16))
    detection: Mapped[dict] = mapped_column(JSON)
    review: Mapped[dict] = mapped_column(JSON)
    history: Mapped[list[dict]] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    __mapper_args__ = {"version_id_col": version}


class RecoveryOutboxMessage(Base):
    """Captured synthetic outreach. Inserting a row is the only delivery action."""
    __tablename__ = "recovery_outbox"

    case_id: Mapped[str] = mapped_column(ForeignKey("recovery_cases.case_id"), primary_key=True)
    channel: Mapped[str] = mapped_column(String(12), primary_key=True)
    recipient: Mapped[str] = mapped_column(String(160))
    template_id: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str | None] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    queued_on: Mapped[date]
    approved_by: Mapped[str] = mapped_column(String(80))


# generator table name -> ORM table name, in foreign-key-safe load order
LOAD_ORDER: list[tuple[str, str]] = [
    ("sales_hierarchy", "sales_hierarchy"),
    ("products", "products"),
    ("offers", "offers"),
    ("dealers", "dealers"),
    ("targets", "targets"),
    ("invoices", "invoices"),
    ("payments", "payments"),
    ("ground_truth", "hidden_ground_truth"),
    ("dealer_profiles", "hidden_dealer_profiles"),
]

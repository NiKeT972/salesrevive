"""How a synthetic dealer reacts to outreach (used only by the simulation).

The agents never see these numbers. They exist so the 60-day forward simulation can decide,
with randomness, whether a contacted dealer replies, re-orders and how much of the lost
business comes back, and how much recovers on its own for dealers nobody contacted
(the control group). Offer relevance, tier and the true cause all matter.
"""
from __future__ import annotations

from dataclasses import dataclass

# cause -> (base reply prob, base reorder prob given a reply, share of lost sales recovered on reorder,
#           chance of recovering anyway with no contact, share recovered when that happens)
CAUSE_EFFECTS: dict[str, tuple[float, float, float, float, float]] = {
    "competitor_switch": (0.45, 0.45, 0.55, 0.08, 0.30),
    "credit_issue":      (0.55, 0.35, 0.60, 0.20, 0.50),  # needs credit terms to really help
    "lost_key_product":  (0.50, 0.55, 0.50, 0.05, 0.30),
    "slow_decline":      (0.55, 0.60, 0.45, 0.10, 0.25),
    "inactive":          (0.25, 0.35, 0.70, 0.05, 0.60),
    "seasonal_dip":      (0.40, 0.30, 0.10, 0.90, 1.00),  # bounces back on its own
    None:                (0.35, 0.25, 0.05, 0.00, 0.00),  # healthy dealer flagged by mistake
}
TIER_REPLY_BOOST = {"Platinum": 0.10, "Gold": 0.05, "Silver": 0.0}

# Offer types that actually address a cause (relevance bonus on top of the agent's score).
CAUSE_FIX: dict[str, set[str]] = {
    "credit_issue": {"credit_terms", "cash_discount"},
    "competitor_switch": {"discount"},
    "lost_key_product": {"discount", "free_goods"},
}


@dataclass(frozen=True)
class Response:
    p_reply: float
    p_reorder: float
    recovery_share: float  # share of the lost run-rate that returns if the dealer re-orders


def outreach_response(cause: str | None, tier: str, relevance: float, responsiveness: float,
                      offer_type: str | None = None, whatsapp: bool = False) -> Response:
    """Probabilities for a dealer that WAS contacted.

    relevance: 0..1, how well the offer fits the dealer's lost category/products.
    responsiveness: 0..1 hidden dealer trait (some dealers just answer more).
    """
    reply, reorder, share, _, _ = CAUSE_EFFECTS.get(cause, CAUSE_EFFECTS[None])
    fixes = offer_type is not None and offer_type in CAUSE_FIX.get(cause or "", set())
    p_reply = reply + TIER_REPLY_BOOST.get(tier, 0) + 0.25 * (responsiveness - 0.5) + (0.08 if whatsapp else 0)
    p_reorder = reorder * (0.55 + 0.6 * relevance) + (0.15 if fixes else 0)
    if cause == "credit_issue" and not fixes:
        p_reorder *= 0.5  # a discount alone does not lift a credit hold
    rec = share * (0.7 + 0.5 * relevance)
    return Response(_clip(p_reply), _clip(p_reorder), _clip(rec))


def natural_recovery(cause: str | None) -> tuple[float, float]:
    """(probability, share recovered) for a dealer that was NOT contacted."""
    _, _, _, p, share = CAUSE_EFFECTS.get(cause, CAUSE_EFFECTS[None])
    return p, share


def _clip(x: float) -> float:
    return float(min(0.95, max(0.0, x)))

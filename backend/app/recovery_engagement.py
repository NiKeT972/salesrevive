"""Approved demo templates and a conservative subset of the seeded offer catalog."""
from __future__ import annotations

from datetime import date
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db.models import Dealer, Offer
from .recovery_detection import Detection

Channel = Literal["email", "whatsapp"]

# These catalog entries have terms that can be checked with the seeded offer fields.
# Bundles, account-specific terms, rebates and credit offers require additional data.
APPROVED_DISCOUNTS = frozenset({
    "MONSOON-TANK-8", "CPVC-VOL-6", "UPVC-AGRI-5", "SILVER-STARTER-4", "FESTIVE-ALL-6",
})
TEMPLATE_VERSION = "1"
CATEGORY_NAMES = {
    "tanks": "water tanks", "cpvc_pipes": "CPVC pipes", "upvc_pipes": "uPVC pipes",
    "fittings": "fittings", "solvents": "solvents",
}


class OfferTerms(BaseModel):
    offer_id: str
    name: str
    category: str
    min_order_value: float
    discount_pct: float
    max_discount_value: float
    valid_from: date
    valid_to: date


class Draft(BaseModel):
    channel: Channel
    recipient: str
    template_id: str
    subject: str | None = None
    body: str


class DraftReview(BaseModel):
    revision: str
    offer: OfferTerms | None
    messages: list[Draft]


def eligible_offers(session: Session, dealer: Dealer, detection: Detection, on: date) -> list[OfferTerms]:
    typical_order = detection.evidence.seasonal_median_order
    if typical_order is None:
        return []
    historical_mix = {item.key: item.seasonal for item in detection.evidence.categories}
    offers = session.scalars(select(Offer).where(
        Offer.offer_id.in_(APPROVED_DISCOUNTS), Offer.offer_type == "discount",
        Offer.valid_from <= on.isoformat(), Offer.valid_to >= on.isoformat(),
    ))
    eligible = []
    for offer in offers:
        if dealer.tier not in {tier.strip() for tier in offer.eligible_tiers.split(",")}:
            continue
        if offer.category != "any" and historical_mix.get(offer.category, 0) <= 0:
            continue
        if not 0 < offer.min_order_value <= typical_order:
            continue
        if not (0 < offer.discount_pct <= 100 and offer.max_discount_value > 0):
            continue
        eligible.append(OfferTerms.model_validate(offer, from_attributes=True))
    return sorted(eligible, key=lambda item: (item.category == "any", -historical_mix.get(item.category, 0),
                                             -item.discount_pct, item.offer_id))


def prepare_review(dealer: Dealer, detection: Detection, offer: OfferTerms | None) -> DraftReview:
    usual = max(detection.evidence.categories, key=lambda item: item.seasonal, default=None)
    category = CATEGORY_NAMES.get(usual.key, "Aqualine products") if usual else "Aqualine products"
    greeting = f"Hello {dealer.contact_person},"
    if offer:
        offer_category = CATEGORY_NAMES.get(offer.category, "eligible products")
        details = (
            f"{offer.name} offers {offer.discount_pct:g}% off {offer_category} on qualifying orders of "
            f"at least ₹{offer.min_order_value:,.2f}, up to ₹{offer.max_discount_value:,.2f} off. "
            f"The offer is valid through {offer.valid_to:%d %b %Y}."
        )
        template = "offer"
    else:
        details = f"We’d like to check in about your usual {category} orders."
        template = "check-in"

    email_body = (f"{greeting}\n\n{details}\n\n"
                  f"Please reply if we can help with your next order for {category}.\n\nAqualine Dealer Desk")
    messages = [Draft(channel="email", recipient=dealer.email, template_id=f"email-{template}-v{TEMPLATE_VERSION}",
                      subject="Aqualine Dealer Desk | Order follow-up", body=email_body)]
    if dealer.whatsapp_opt_in:
        messages.append(Draft(channel="whatsapp", recipient=dealer.phone,
                              template_id=f"whatsapp-{template}-v{TEMPLATE_VERSION}",
                              body=f"{greeting} {details} Reply if we can help. Aqualine Dealer Desk"))
    # Bind the approval to every reviewed term, template, channel and recipient.
    review = DraftReview(revision="", offer=offer, messages=messages)
    return review.model_copy(update={"revision": sha256(review.model_dump_json().encode()).hexdigest()})


def review_is_current(session: Session, dealer: Dealer, detection: Detection, review: DraftReview, on: date) -> bool:
    offer = None
    if review.offer is not None:
        offer = next((entry for entry in eligible_offers(session, dealer, detection, on)
                      if entry.offer_id == review.offer.offer_id), None)
        if offer is None:
            return False
    return prepare_review(dealer, detection, offer) == review

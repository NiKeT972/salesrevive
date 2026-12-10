"""Integration checks for the fixed-seed synthetic recovery demo."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

BASE = "/api/recovery"


@pytest.fixture(scope="module")
def client(seeded_db):
    from app.main import app

    with TestClient(app) as client:
        yield client


def detection(client, dealer, **params):
    response = client.get(f"{BASE}/detections", params={"dealer_id": dealer, **params})
    assert response.status_code == 200, response.text
    return response.json()[0]


def open_case(client, dealer):
    response = client.post(f"{BASE}/cases", json={"dealer_id": dealer})
    assert response.status_code == 200, response.text
    return response.json()


def test_real_decline_is_ranked_by_priority(client):
    response = client.get(f"{BASE}/detections")
    assert response.status_code == 200, response.text
    results = response.json()
    assert results and all(r["flagged"] for r in results)
    scores = [r["priority"]["score"] for r in results if r["priority"]]
    assert scores == sorted(scores, reverse=True)
    for r in results:
        p = r["priority"]
        if p:  # the score is exactly the two shown factors multiplied
            assert p["score"] == pytest.approx(p["revenue_at_risk"] * p["recovery_likelihood"], rel=1e-3)
            assert 0 < p["recovery_likelihood"] <= 0.95
        assert r["band"] is not None and r["confidence"] in {"high", "medium"}
    item = next(result for result in results if result["dealer_id"] == "D0027")
    assert item["revenue_shortfall"] == pytest.approx(4_804_514)
    assert item["recent"]["seasonal_change_pct"] == pytest.approx(-63.7097)
    assert item["evidence"]["last_order"] == "2026-08-01"
    assert item["high_value_inactive"] and item["hypothesis"] == "inactive"
    assert item["band"] == "high_value_inactive" and item["confidence"] == "high"
    assert item["recent"]["actual"]["orders"] < item["recent"]["seasonal"]["orders"]


def test_noise_level_and_watchlist(client):
    everyone = client.get(f"{BASE}/detections", params={"include_unflagged": True}).json()
    noise = everyone[0]["noise_pct"]
    assert 10 < noise < 30  # healthy dealers swing by ~±19% year on year
    watch = [r for r in everyone if r["watchlist"]]
    assert watch and all(not r["flagged"] and r["confidence"] == "low" for r in watch)
    # A watchlist decline is material but neither stands out from noise nor has two signals.
    for r in watch:
        assert -r["recent"]["seasonal_change_pct"] >= 10
        assert -r["recent"]["seasonal_change_pct"] < 1.5 * noise and len(r["signals"]) < 2
    # Single-dealer lookups use the same population noise level.
    one = client.get(f"{BASE}/detections", params={"dealer_id": watch[0]["dealer_id"]}).json()[0]
    assert one["noise_pct"] == noise and one["watchlist"]


def test_seasonal_dip_does_not_open_a_case(client):
    item = detection(client, "D0171")
    assert item["previous_change_pct"] == pytest.approx(-63.647, abs=0.001)
    assert item["recent"]["seasonal_change_pct"] == pytest.approx(45.006, abs=0.001)
    assert item["hypothesis"] == "seasonal_dip" and not item["flagged"]
    assert client.post(f"{BASE}/cases", json={"dealer_id": "D0171"}).status_code == 409


def test_target_proration_missing_history_and_analysis_bounds(client):
    from app.db.models import Target
    from app.db.session import session_scope

    item = detection(client, "D0171", as_of="2026-09-15")
    with session_scope() as session:
        target = session.get(Target, ("D0171", "2026-09")).target_amount
    assert item["mtd"]["target"] == pytest.approx(round(target / 2, 2))
    assert item["mtd"]["seasonal"]["end"] == "2025-09-15"
    earliest = detection(client, "D0171", as_of="2024-10-01")
    assert earliest["recent"]["seasonal"]["revenue"] is None
    assert earliest["recent"]["seasonal_change_pct"] is None
    assert earliest["revenue_shortfall"] is None
    assert client.get(f"{BASE}/detections", params={"as_of": "2026-10-01"}).status_code == 422


def test_approval_persists_queues_once_and_escalates(client):
    from app.db.session import get_engine
    from app.main import app

    pending = open_case(client, "D0247")
    path = f"{BASE}/cases/{pending['case_id']}"
    outbox = f"{BASE}/outbox"
    params = {"case_id": pending["case_id"]}
    assert pending["owner_id"] == "RSM-N" and pending["review_status"] == "pending"
    assert pending["followup_due_on"] == "2026-10-07"
    assert pending["next_escalation_on"] == "2026-10-15"
    assert [draft["channel"] for draft in pending["review"]["messages"]] == ["email"]
    assert pending["review"]["offer"]["offer_id"] == "UPVC-AGRI-5"
    assert client.get(outbox, params=params).json() == []
    assert open_case(client, "D0247") == pending

    get_engine().dispose()
    with TestClient(app) as reopened:
        assert reopened.get(path).json() == pending

    request = {"decision": "approve", "revision": pending["review"]["revision"], "reviewer": "Demo reviewer"}
    assert client.post(f"{path}/review", json={**request, "on": "2027-04-01"}).status_code == 409
    assert client.post(f"{path}/review", json={**request, "revision": "0" * 64}).status_code == 409
    assert client.get(outbox, params=params).json() == []
    assert client.get(path).json() == pending
    response = client.post(f"{path}/review", json=request)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "engaged"
    assert client.post(f"{path}/review", json=request).json() == response.json()
    assert client.post(f"{path}/review", json={**request, "decision": "reject"}).status_code == 409
    queued = client.get(outbox, params=params).json()
    assert len(queued) == 1 and queued[0]["simulated"] and queued[0]["channel"] == "email"
    assert "₹30,000.00" in queued[0]["body"] and "₹12,000.00" in queued[0]["body"]

    step = {"reviewer": "Demo reviewer"}
    before = client.post(f"{path}/followup", json={**step, "on": "2026-10-14"}).json()
    assert before["owner_id"] == "RSM-N"
    escalated = client.post(f"{path}/followup", json={**step, "on": "2026-10-15"}).json()
    assert escalated["owner_id"] == "NH01" and escalated["status"] == "escalated"
    assert escalated["next_escalation_on"] is None
    assert escalated["history"][-1]["previous_owner_id"] == "RSM-N"
    assert client.post(f"{path}/followup", json={**step, "on": "2026-10-15"}).json() == escalated
    outcome = {**step, "on": "2026-10-18", "outcome": "recovered"}
    assert client.post(f"{path}/followup", json=outcome).status_code == 409
    recovered = client.post(f"{path}/followup", json={**outcome, "note": "Demo reviewer confirmed a new order."})
    assert recovered.json()["status"] == "recovered"


def test_offer_windows_and_withdrawn_consent(client):
    from app.db.models import Dealer
    from app.db.session import session_scope
    from app.recovery_detection import Detection
    from app.recovery_engagement import eligible_offers

    pending = open_case(client, "D0027")
    path = f"{BASE}/cases/{pending['case_id']}"
    assert [draft["channel"] for draft in pending["review"]["messages"]] == ["email", "whatsapp"]
    item = Detection.model_validate(pending["detection"])
    with session_scope() as session:
        dealer = session.get(Dealer, "D0027")
        early = {offer.offer_id for offer in eligible_offers(session, dealer, item, date(2026, 9, 10))}
        snapshot = {offer.offer_id for offer in eligible_offers(session, dealer, item, item.as_of)}
        assert "MONSOON-TANK-8" in early and "MONSOON-TANK-8" not in snapshot
        assert "FESTIVE-ALL-6" not in early and "FESTIVE-ALL-6" in snapshot
        assert "SWR-PROJECT-5" not in snapshot
        dealer.whatsapp_opt_in = False
    try:
        request = {"revision": pending["review"]["revision"], "reviewer": "Demo reviewer"}
        assert client.post(f"{path}/review", json={**request, "decision": "approve"}).status_code == 409
        rejected = client.post(f"{path}/review", json={**request, "decision": "reject"})
        assert rejected.json()["review_status"] == "rejected"
        assert client.get(f"{BASE}/outbox", params={"case_id": pending["case_id"]}).json() == []
    finally:
        with session_scope() as session:
            session.get(Dealer, "D0027").whatsapp_opt_in = True

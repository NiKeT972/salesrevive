"""API smoke tests against a freshly seeded throw-away database."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(seeded_db):
    from app.main import app
    with TestClient(app) as c:  # runs the lifespan (ensure_seeded is a no-op: already seeded)
        yield c


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_config_is_demo_and_has_no_secrets(client):
    cfg = client.get("/api/config").json()
    assert cfg["app_mode"] == "demo"
    assert cfg["llm"]["enabled"] is False
    flat = str(cfg).lower()
    for secret in ("password", "token", "api_key", "groq_api_key"):
        assert secret not in flat


def test_summary(client):
    s = client.get("/api/summary").json()
    assert s["synthetic"] is True
    assert s["counts"]["dealers"] == 300
    assert s["counts"]["employees"] == 57
    assert len(s["monthly_revenue"]) == 24
    assert set(s["dealers_by_zone"]) == {"N", "S", "E", "W"}


def test_dealer_list_filters_and_paging(client):
    r = client.get("/api/dealers", params={"tier": "Platinum", "limit": 5}).json()
    assert r["total"] > 0 and len(r["items"]) <= 5
    assert all(d["tier"] == "Platinum" for d in r["items"])
    one = client.get(f"/api/dealers/{r['items'][0]['dealer_id']}").json()
    assert one["email"].endswith("@example.com")


def test_unknown_dealer_404(client):
    assert client.get("/api/dealers/D9999").status_code == 404


def test_hidden_tables_not_exposed(client):
    paths = list(client.get("/openapi.json").json()["paths"])
    assert "/api/summary" in paths
    assert not any("hidden" in p or "ground" in p or "truth" in p for p in paths)


def test_dashboard_and_assets(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Dealer recovery" in r.text and "Simulated outbox" in r.text
    assert client.get("/dashboard-assets/dashboard.css").headers["content-type"].startswith("text/css")
    assert client.get("/dashboard-assets/dashboard.js").status_code == 200

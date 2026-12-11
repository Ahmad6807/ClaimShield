from __future__ import annotations

from app.config import settings
from app.services.analytics_service import normalize_company, normalize_denial
from tests.utils import promote_admin, setup_ready_case


def test_normalization_rules():
    assert normalize_company("Acme Appliances, Inc.") == "acme appliances"
    assert normalize_company("ACME LLC") == "acme"
    key, label = normalize_denial(
        "Claim denied because the original box was missing."
    )
    assert key == "improper_packaging"
    assert label == "Improper packaging"


async def test_nightly_refresh_and_bad_actor_leaderboard(
    client, auth_headers, monkeypatch
):
    monkeypatch.setattr(settings, "analytics_min_distinct_users", 1)
    monkeypatch.setattr(settings, "analytics_min_incidents", 1)
    monkeypatch.setattr(settings, "analytics_class_action_min_users", 1)
    monkeypatch.setattr(settings, "analytics_window_days", 90)

    await setup_ready_case(client, auth_headers)
    await setup_ready_case(client, auth_headers)
    await promote_admin("alice@example.com")

    refresh = await client.post(
        "/api/v2/admin/analytics/refresh", headers=auth_headers
    )
    assert refresh.status_code == 202, refresh.text
    status = await client.get(
        f"/api/v2/tasks/{refresh.json()['task_id']}", headers=auth_headers
    )
    assert status.status_code == 200
    assert status.json()["status"] == "COMPLETED"

    latest = await client.get(
        "/api/v2/admin/analytics/refresh", headers=auth_headers
    )
    assert latest.status_code == 200
    assert latest.json()["status"] == "COMPLETED"

    leaderboard = await client.get(
        "/api/v2/analytics/bad-actors?state=CA", headers=auth_headers
    )
    assert leaderboard.status_code == 200, leaderboard.text
    rows = leaderboard.json()
    assert len(rows) == 1
    assert rows[0]["company_display"] == "Acme Appliances"
    assert rows[0]["incident_count"] == 2
    assert rows[0]["class_action_candidate"] is True
    assert "Warranty expired" in rows[0]["denial_reasons"]

    patterns = await client.get(
        "/api/v2/analytics/patterns?company=Acme%20Appliances%20Inc",
        headers=auth_headers,
    )
    assert patterns.status_code == 200, patterns.text
    assert patterns.json()[0]["denial_key"] == "warranty_expired"
    assert patterns.json()[0]["total_amount_claimed"] == "3798.00"


async def test_analytics_refresh_is_admin_only(client, auth_headers):
    response = await client.post(
        "/api/v2/admin/analytics/refresh", headers=auth_headers
    )
    assert response.status_code == 403

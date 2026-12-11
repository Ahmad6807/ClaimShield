from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from app.database import AsyncSessionLocal
from app.models import DenialPattern
from tests.utils import promote_admin


async def _seed_patterns() -> None:
    today = date.today()
    async with AsyncSessionLocal() as session:
        for index in range(3):
            session.add(
                DenialPattern(
                    company_key="acme appliances",
                    company_display="Acme Appliances",
                    item_category="appliances",
                    denial_key=f"warranty_expired_{index}",
                    denial_label=f"Warranty expired {index}",
                    state="CA",
                    window_start=today - timedelta(days=90),
                    window_end=today,
                    incident_count=40 + index,
                    distinct_users=30 + index,
                    total_amount_claimed=Decimal("1500.00"),
                    threshold_reached=True,
                    class_action_candidate=False,
                )
            )
        await session.commit()


async def test_materialized_view_reads_and_refresh(client, auth_headers):
    await _seed_patterns()

    patterns = await client.get("/api/v3/analytics/patterns", headers=auth_headers)
    assert patterns.status_code == 200, patterns.text
    rows = patterns.json()
    assert len(rows) == 3
    assert rows[0]["incident_count"] == 42
    assert {row["state"] for row in rows} == {"CA"}

    filtered = await client.get(
        "/api/v3/analytics/patterns?company=Acme&state=CA", headers=auth_headers
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 3

    leaderboard = await client.get(
        "/api/v3/analytics/leaderboard?state=CA", headers=auth_headers
    )
    assert leaderboard.status_code == 200, leaderboard.text
    assert leaderboard.json()[0]["company_name"] == "Acme Appliances"


async def test_admin_can_refresh_materialized_views(client, auth_headers):
    await promote_admin("alice@example.com")
    accepted = await client.post(
        "/api/v3/admin/analytics/materialized-views/refresh", headers=auth_headers
    )
    assert accepted.status_code == 202, accepted.text
    assert accepted.json()["task_id"] == "analytics-views-refresh"

    status = await client.get(
        "/api/v3/admin/analytics/materialized-views", headers=auth_headers
    )
    assert status.status_code == 200, status.text
    assert status.json()["mode"] in {"materialized_view", "app_aggregation"}

    forbidden = await client.post(
        "/api/v3/admin/analytics/materialized-views/refresh",
        headers={"Authorization": "Bearer invalid"},
    )
    assert forbidden.status_code == 401

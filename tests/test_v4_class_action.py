from __future__ import annotations

from tests.utils import promote_admin


async def test_flag_and_law_firm_response(client, auth_headers):
    await promote_admin("alice@example.com")
    # flag lead
    flag = await client.post(
        "/api/v4/class-actions/leads",
        headers=auth_headers,
        json={"total_estimated_users": 150, "estimated_damages_cents": 7500000},
    )
    assert flag.status_code == 201, flag.text
    lead_id = flag.json()["id"]
    assert flag.json()["status"] == "PITCHED"

    # law firm accepts via webhook
    resp = await client.post(
        "/api/v4/webhooks/law-firm-lead-response",
        json={"lead_id": lead_id, "accepted": True},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["lead_status"] == "OPT_IN_SENT"

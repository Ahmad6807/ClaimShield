from __future__ import annotations

from app.database import AsyncSessionLocal
from app.models import Organization
from sqlalchemy import select
from tests.utils import promote_admin


async def test_b2b_org_and_case(client, auth_headers):
    await promote_admin("alice@example.com")
    # create organization
    org_resp = await client.post(
        "/api/v4/b2b/organizations",
        headers=auth_headers,
        json={"name": "Tenant Union", "billing_tier": "pro"},
    )
    assert org_resp.status_code == 201, org_resp.text
    org_body = org_resp.json()
    api_key = org_body["api_key"]
    org_id = org_body["organization"]["id"]

    # create case via B2B API
    headers = {**auth_headers, "X-Organization-ID": org_id, "X-API-Key": api_key}
    case_payload = {
        "item_description": "Broken heater",
        "company_name": "HeatCo",
        "claim_amount": 500.0,
        "zip_code": "10001",
    }
    case_resp = await client.post("/api/v4/b2b/cases", headers=headers, json=case_payload)
    assert case_resp.status_code == 201, case_resp.text
    assert case_resp.json()["company_name"] == "HeatCo"

    async with AsyncSessionLocal() as session:
        orgs = (await session.execute(select(Organization))).scalars().all()
    assert len(orgs) == 1


async def test_b2b_org_creation_requires_admin(client, auth_headers):
    response = await client.post(
        "/api/v4/b2b/organizations",
        headers=auth_headers,
        json={"name": "Tenant Union", "billing_tier": "pro"},
    )
    assert response.status_code == 403, response.text

    async with AsyncSessionLocal() as session:
        orgs = (await session.execute(select(Organization))).scalars().all()
    assert len(orgs) == 0

from __future__ import annotations

from tests.utils import create_case


async def test_validate_and_submit_efiling(client, auth_headers):
    case = await create_case(client, auth_headers, zip_code="90001", claim_amount="100.00")
    # validate
    val = await client.post(
        f"/api/v4/cases/{case['id']}/efile/validate",
        headers=auth_headers,
        json={},
    )
    assert val.status_code == 201, val.text
    sub = val.json()
    assert sub["status"] == "VALIDATED"
    submission_id = sub["id"]

    submit = await client.post(
        f"/api/v4/cases/{case['id']}/efile/submit",
        headers=auth_headers,
        json={"submission_id": submission_id},
    )
    assert submit.status_code == 202, submit.text
    body = submit.json()
    assert body["tracking_number"].startswith("EFILE-")
    assert body["status"] == "SUBMITTED"

    status = await client.get(
        f"/api/v4/cases/{case['id']}/efile/{submission_id}/status",
        headers=auth_headers,
    )
    assert status.status_code == 200
    assert status.json()["status"] == "ACCEPTED"


async def test_validate_rejects_missing_fields(client, auth_headers):
    case = await create_case(client, auth_headers)  # no zip_code/claim_amount? claim_amount set by default 1899
    # remove zip not possible; force by creating minimal? Use default case has claim_amount. zip_code None.
    val = await client.post(
        f"/api/v4/cases/{case['id']}/efile/validate",
        headers=auth_headers,
        json={},
    )
    assert val.status_code == 201
    assert val.json()["status"] == "REJECTED"

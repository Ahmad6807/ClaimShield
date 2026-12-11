from __future__ import annotations

from app.database import AsyncSessionLocal
from app.models import LegalKnowledge
from tests.utils import promote_admin, setup_sent_case


async def test_company_response_analysis_and_admin_review(client, auth_headers):
    async with AsyncSessionLocal() as session:
        session.add(
            LegalKnowledge(
                chunk_text=(
                    "The Magnuson-Moss Warranty Act, 15 U.S.C. § 2304, requires "
                    "a warrantor to remedy a consumer product that fails to "
                    "conform within a reasonable time."
                ),
                statute_name="Magnuson-Moss Warranty Act, 15 U.S.C. § 2304",
                jurisdiction="US",
                category="WARRANTY",
                source_document="test-source.pdf",
            )
        )
        await session.commit()

    case_id = await setup_sent_case(client, auth_headers)
    upload = await client.post(
        f"/api/v2/cases/{case_id}/responses",
        headers=auth_headers,
        files={
            "file": (
                "company-response.txt",
                (
                    "ACME APPLIANCES\n"
                    "We reviewed your claim and can offer $500.00 as a goodwill "
                    "gesture. Please allow 30 days for further review by our "
                    "warranty department.\n"
                ).encode(),
                "text/plain",
            )
        },
    )
    assert upload.status_code == 202, upload.text
    body = upload.json()
    assert body["task_id"] == f"response-{body['id']}"

    task = await client.get(
        f"/api/v2/tasks/{body['task_id']}", headers=auth_headers
    )
    assert task.status_code == 200
    assert task.json()["status"] == "COMPLETED"

    strategy = await client.get(
        f"/api/v2/cases/{case_id}/responses/{body['id']}/strategy",
        headers=auth_headers,
    )
    assert strategy.status_code == 200, strategy.text
    analysis = strategy.json()
    assert analysis["classification"] == "PARTIAL_OFFER"
    assert analysis["offer_amount"] == "500.00"
    assert analysis["response_deadline"] is not None
    assert any("further review" in item for item in analysis["stall_tactics"])
    assert "$500.00" in analysis["counter_letter_draft"]
    assert "not legal advice" in analysis["counter_letter_draft"].lower()
    assert analysis["review_status"] == "PENDING"
    assert analysis["citations"]

    detail = await client.get(f"/api/v1/cases/{case_id}", headers=auth_headers)
    assert detail.json()["status"] == "RESPONSE_RECEIVED"

    await promote_admin("alice@example.com")
    review = await client.post(
        f"/api/v2/admin/responses/{body['id']}/analyses/{analysis['id']}/review",
        headers=auth_headers,
        json={"status": "APPROVED", "note": "Reviewed by ops"},
    )
    assert review.status_code == 200, review.text
    assert review.json()["review_status"] == "APPROVED"


async def test_broken_response_is_reported_as_failed(client, auth_headers):
    case_id = await setup_sent_case(client, auth_headers)
    upload = await client.post(
        f"/api/v2/cases/{case_id}/responses",
        headers=auth_headers,
        files={
            "file": (
                "broken.pdf",
                b"%PDF-1.4\nthis is not a readable pdf",
                "application/pdf",
            )
        },
    )
    assert upload.status_code == 202, upload.text
    body = upload.json()

    task = await client.get(
        f"/api/v2/tasks/{body['task_id']}", headers=auth_headers
    )
    assert task.status_code == 200
    assert task.json()["status"] == "FAILED"

    strategy = await client.get(
        f"/api/v2/cases/{case_id}/responses/{body['id']}/strategy",
        headers=auth_headers,
    )
    assert strategy.status_code == 404


async def test_responses_are_isolated_between_users(
    client, auth_headers, second_auth_headers
):
    case_id = await setup_sent_case(client, auth_headers)
    upload = await client.post(
        f"/api/v2/cases/{case_id}/responses",
        headers=auth_headers,
        files={"file": ("reply.txt", b"We deny the claim.\n", "text/plain")},
    )
    response_id = upload.json()["id"]

    other = await client.get(
        f"/api/v2/cases/{case_id}/responses/{response_id}/strategy",
        headers=second_auth_headers,
    )
    assert other.status_code == 404

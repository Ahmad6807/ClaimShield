from __future__ import annotations

import io
import json

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from scripts.seed_court_forms import seed
from tests.utils import promote_admin, setup_sent_case


def make_demo_pdf(fields: tuple[str, ...] = ("plaintiff_name", "claim_amount")) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(100, 750, "Demo Court Form")
    y = 700
    for field in fields:
        pdf.drawString(80, y + 4, field.replace("_", " ").title())
        pdf.acroForm.textfield(
            name=field, x=260, y=y, width=250, height=20, borderStyle="inset"
        )
        y -= 40
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


async def test_eligible_courts_generation_and_download(client, auth_headers):
    await seed()
    case_id = await setup_sent_case(client, auth_headers)

    eligible = await client.get(
        f"/api/v2/cases/{case_id}/eligible-courts", headers=auth_headers
    )
    assert eligible.status_code == 200, eligible.text
    courts = eligible.json()
    assert len(courts) == 1
    assert courts[0]["state"] == "CA"
    assert len(courts[0]["forms"]) == 2
    form_ids = [form["id"] for form in courts[0]["forms"]]

    generated = await client.post(
        f"/api/v2/cases/{case_id}/generate-court-forms",
        headers=auth_headers,
        json={"court_form_ids": form_ids},
    )
    assert generated.status_code == 202, generated.text
    assert len(generated.json()) == 2

    listed = await client.get(
        f"/api/v2/cases/{case_id}/court-forms", headers=auth_headers
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert len(rows) == 2
    assert {row["status"] for row in rows} <= {"READY", "NEEDS_REVIEW"}
    assert all(row["download_url"] for row in rows)

    pdf = await client.get(rows[0]["download_url"], headers=auth_headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages) == 2
    fields = reader.get_fields() or {}
    assert fields["plaintiff_name"]["/V"] == "Alice Example"
    assert fields["court_name"]["/V"].startswith("Los Angeles")
    assert fields["claim_amount"]["/V"] == "1,899.00"

    task = await client.get(
        f"/api/v2/tasks/court-form-{rows[0]['id']}", headers=auth_headers
    )
    assert task.status_code == 200
    assert task.json()["status"] == "COMPLETED"


async def test_court_forms_are_isolated_between_users(
    client, auth_headers, second_auth_headers
):
    await seed()
    case_id = await setup_sent_case(client, auth_headers)
    eligible = await client.get(
        f"/api/v2/cases/{case_id}/eligible-courts", headers=auth_headers
    )
    form_ids = [form["id"] for form in eligible.json()[0]["forms"]]
    await client.post(
        f"/api/v2/cases/{case_id}/generate-court-forms",
        headers=auth_headers,
        json={"court_form_ids": form_ids},
    )
    rows = (
        await client.get(
            f"/api/v2/cases/{case_id}/court-forms", headers=auth_headers
        )
    ).json()

    other = await client.get(rows[0]["download_url"], headers=second_auth_headers)
    assert other.status_code == 404
    other_list = await client.get(
        f"/api/v2/cases/{case_id}/court-forms", headers=second_auth_headers
    )
    assert other_list.status_code == 404


async def test_admin_can_upload_and_approve_court_form(client, auth_headers):
    await promote_admin("alice@example.com")
    payload = make_demo_pdf()
    mapping = json.dumps(
        {
            "plaintiff_name": {"source": "user.full_name", "required": True},
            "claim_amount": {
                "source": "case.claim_amount",
                "format": "money",
                "required": True,
            },
        }
    )
    created = await client.post(
        "/api/v2/admin/court-forms",
        headers=auth_headers,
        data={
            "state": "CA",
            "county": "Test County",
            "court_name": "Test Small Claims Court",
            "form_type": "plaintiff_claim",
            "title": "Test Claim",
            "source_url": "https://example.invalid/form.pdf",
            "mapping": mapping,
        },
        files={"file": ("form.pdf", payload, "application/pdf")},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["review_status"] == "DRAFT"

    approved = await client.post(
        f"/api/v2/admin/court-forms/versions/{body['version_id']}/approve",
        headers=auth_headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["review_status"] == "APPROVED"

    listed = await client.get("/api/v2/admin/court-forms", headers=auth_headers)
    assert listed.status_code == 200
    assert any(
        item["court_name"] == "Test Small Claims Court" for item in listed.json()
    )


async def test_non_admin_cannot_upload_court_form(client, auth_headers):
    response = await client.post(
        "/api/v2/admin/court-forms",
        headers=auth_headers,
        data={
            "state": "CA",
            "court_name": "Nope",
            "form_type": "plaintiff_claim",
            "title": "Nope",
            "mapping": "{}",
        },
        files={"file": ("form.pdf", make_demo_pdf(), "application/pdf")},
    )
    assert response.status_code == 403

"""Seed demo court-form templates and eligibility rules.

These are DEMO forms generated locally, not official court forms. They exist so
the V2 workflow can be exercised offline. Replace them with approved official
forms through the admin API before any real filing.

Usage:
    python -m scripts.seed_court_forms
"""

from __future__ import annotations

import asyncio
import hashlib
import io
from datetime import date

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.database import AsyncSessionLocal, dispose_engine
from app.models.court_form import (
    CourtEligibilityRule,
    CourtFormTemplate,
    CourtFormVersion,
)
from app.models.enums import CourtFormReviewStatus
from app.services.storage_service import get_storage

DEMO_COURTS = [
    {
        "state": "CA",
        "county": "Los Angeles",
        "court_name": "Los Angeles County Superior Court - Small Claims (DEMO)",
        "zip_prefixes": ["900", "901", "902", "903", "904", "905", "906", "907", "908", "910", "911", "912", "913", "914", "915", "916", "917", "918"],
        "max_claim_amount": "12500.00",
        "notes": "Demo data. Verify the current official California small-claims forms before filing.",
    },
    {
        "state": "NY",
        "county": "New York",
        "court_name": "New York City Civil Court - Small Claims (DEMO)",
        "zip_prefixes": ["100", "101", "102", "103", "104"],
        "max_claim_amount": "10000.00",
        "notes": "Demo data. Verify the current official New York small-claims forms before filing.",
    },
    {
        "state": "TX",
        "county": "Travis",
        "court_name": "Travis County Justice Court - Small Claims (DEMO)",
        "zip_prefixes": ["787", "786"],
        "max_claim_amount": "20000.00",
        "notes": "Demo data. Verify the current official Texas small-claims forms before filing.",
    },
    {
        "state": "FL",
        "county": "Miami-Dade",
        "court_name": "Miami-Dade County Court - Small Claims (DEMO)",
        "zip_prefixes": ["330", "331", "332"],
        "max_claim_amount": "8000.00",
        "notes": "Demo data. Verify the current official Florida small-claims forms before filing.",
    },
    {
        "state": "IL",
        "county": "Cook",
        "court_name": "Circuit Court of Cook County - Small Claims (DEMO)",
        "zip_prefixes": ["606", "607", "608"],
        "max_claim_amount": "10000.00",
        "notes": "Demo data. Verify the current official Illinois small-claims forms before filing.",
    },
]

FORM_TYPES = [
    ("plaintiff_claim", "Plaintiff's Claim"),
    ("summons", "Summons / Notice of Hearing"),
]


def _demo_pdf(court_name: str, title: str) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=LETTER)
    width, height = LETTER
    pdf.setTitle(f"{title} - {court_name} (DEMO)")
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(0.9 * inch, height - 1.0 * inch, "DEMO COURT FORM")
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(0.9 * inch, height - 1.25 * inch, title[:90])
    pdf.setFont("Helvetica", 9)
    pdf.drawString(0.9 * inch, height - 1.45 * inch, court_name[:100])
    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawString(
        0.9 * inch,
        height - 1.62 * inch,
        "Generated demo template. Not an official court form. Replace before filing.",
    )

    fields = [
        ("plaintiff_name", "Plaintiff name", height - 2.2 * inch),
        ("plaintiff_address", "Plaintiff street address", height - 2.55 * inch),
        ("plaintiff_city_state_zip", "Plaintiff city, state, ZIP", height - 2.9 * inch),
        ("defendant_name", "Defendant name", height - 3.4 * inch),
        ("defendant_address", "Defendant street address", height - 3.75 * inch),
        ("claim_amount", "Claim amount", height - 4.25 * inch),
        ("item_description", "Item or dispute description", height - 4.6 * inch),
        ("court_name", "Court", height - 5.05 * inch),
        ("case_number", "Case number (clerk use)", height - 5.4 * inch),
        ("date", "Date", height - 5.75 * inch),
        ("signature", "Plaintiff signature", height - 6.4 * inch),
    ]
    pdf.setFont("Helvetica", 8.5)
    for name, label, y in fields:
        pdf.drawString(0.9 * inch, y + 4, label)
        pdf.acroForm.textfield(
            name=name,
            x=3.0 * inch,
            y=y - 4,
            width=4.0 * inch,
            height=20,
            borderStyle="inset",
            forceBorder=True,
        )
    pdf.setFont("Helvetica", 7.5)
    pdf.drawString(
        0.9 * inch,
        0.75 * inch,
        "Demo template created by ClaimShield AI for local development only.",
    )
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _mapping() -> dict:
    common = {
        "court_name": {"source": "court.court_name", "required": True, "max_length": 120},
        "date": {"source": "today", "format": "date", "required": True},
        "plaintiff_name": {"source": "user.full_name", "required": True},
        "plaintiff_address": {"source": "address.line1", "required": False},
        "plaintiff_city_state_zip": {"source": "literal", "literal": "", "required": False},
    }
    claim = {
        **common,
        "defendant_name": {"source": "case.company_name", "required": True},
        "defendant_address": {"source": "literal", "literal": "", "required": False},
        "claim_amount": {"source": "case.claim_amount", "format": "money", "required": True},
        "item_description": {"source": "case.item_description", "required": True, "max_length": 250},
        "case_number": {"source": "literal", "literal": "", "required": False},
        "signature": {"source": "literal", "literal": "", "required": False},
    }
    return claim


async def seed() -> None:
    storage = get_storage()
    async with AsyncSessionLocal() as session:
        inserted = 0
        for court in DEMO_COURTS:
            for form_type, title in FORM_TYPES:
                existing = (
                    await session.execute(
                        select(CourtFormTemplate).where(
                            CourtFormTemplate.state == court["state"],
                            CourtFormTemplate.county == court["county"],
                            CourtFormTemplate.court_name == court["court_name"],
                            CourtFormTemplate.form_type == form_type,
                        )
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    continue

                template = CourtFormTemplate(
                    state=court["state"],
                    county=court["county"],
                    court_name=court["court_name"],
                    form_type=form_type,
                    title=f"[DEMO] {title}",
                    source_url="https://example.invalid/demo-court-form",
                    jurisdiction_notes=court["notes"],
                    is_active=True,
                )
                session.add(template)
                await session.flush()

                data = _demo_pdf(court["court_name"], title)
                key = f"court-forms/{template.id}/v1.pdf"
                url = await storage.save(key, data, "application/pdf")
                version = CourtFormVersion(
                    court_form_id=template.id,
                    version=1,
                    s3_url=url,
                    s3_key=key,
                    sha256=hashlib.sha256(data).hexdigest(),
                    page_count=1,
                    field_mapping=_mapping(),
                    field_schema=None,
                    effective_date=date.today(),
                    review_status=CourtFormReviewStatus.APPROVED.value,
                )
                session.add(version)
                inserted += 1

            rule = (
                await session.execute(
                    select(CourtEligibilityRule).where(
                        CourtEligibilityRule.state == court["state"],
                        CourtEligibilityRule.court_name == court["court_name"],
                    )
                )
            ).scalar_one_or_none()
            if rule is None:
                session.add(
                    CourtEligibilityRule(
                        state=court["state"],
                        county=court["county"],
                        zip_prefixes=court["zip_prefixes"],
                        court_name=court["court_name"],
                        max_claim_amount=court["max_claim_amount"],
                        required_form_types=[form_type for form_type, _ in FORM_TYPES],
                        notes=court["notes"],
                        is_active=True,
                    )
                )
        await session.commit()

    print(f"Seeded {inserted} demo court-form templates across {len(DEMO_COURTS)} courts.")
    print("These are DEMO forms, not official court documents.")


async def main() -> None:
    try:
        await seed()
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())

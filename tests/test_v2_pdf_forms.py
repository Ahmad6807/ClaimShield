from __future__ import annotations

import io

from pypdf import PdfReader, PdfWriter
from pypdf.actions import JavaScript
from reportlab.pdfgen import canvas

from app.services.pdf_form_service import (
    add_disclaimer_page,
    fill_form,
    list_fields,
    sanitize_pdf,
)


def _blank_pdf() -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, "Court form")
    pdf.acroForm.textfield(name="plaintiff_name", x=72, y=680, width=200, height=20)
    pdf.acroForm.textfield(name="claim_amount", x=72, y=640, width=200, height=20)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_sanitize_strips_active_content_and_preserves_fields():
    reader = PdfReader(io.BytesIO(_blank_pdf()))
    writer = PdfWriter()
    writer.append(reader)
    writer.add_open_action(JavaScript("app.alert('owned')"))
    writer.add_attachment("payload.txt", b"not a form")
    malicious = io.BytesIO()
    writer.write(malicious)

    clean, pages = sanitize_pdf(malicious.getvalue())
    assert pages == 1
    assert set(list_fields(clean)) == {"plaintiff_name", "claim_amount"}

    cleaned = PdfReader(io.BytesIO(clean))
    root = cleaned.trailer["/Root"]
    assert "/OpenAction" not in root
    names = root.get("/Names") or {}
    assert "/JavaScript" not in names
    assert "/EmbeddedFiles" not in names


def test_fill_and_cover_page_preserve_acroform_values():
    filled = fill_form(
        _blank_pdf(), {"plaintiff_name": "Alice", "claim_amount": "100.00"}
    )
    covered = add_disclaimer_page(
        filled,
        title="Test Claim",
        disclaimer="Not legal advice.\nAutomated document assistant.",
    )
    reader = PdfReader(io.BytesIO(covered))
    assert len(reader.pages) == 2
    fields = reader.get_fields() or {}
    assert fields["plaintiff_name"]["/V"] == "Alice"
    assert fields["claim_amount"]["/V"] == "100.00"
    assert "Not legal advice" in reader.pages[0].extract_text()

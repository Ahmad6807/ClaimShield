"""Demand letter PDF rendering."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
)
from reportlab.pdfgen import canvas

from app.models.case import Case

NAVY = colors.HexColor("#0F2742")
SLATE = colors.HexColor("#5A6B7B")
RULE = colors.HexColor("#D7DEE5")


def _pdf_safe(text: str) -> str:
    # Built-in PDF fonts cover Windows-1252, not the full Unicode range.
    return text.encode("cp1252", "replace").decode("cp1252")


def _footer(case_id: str):
    def draw(canvas_obj: canvas.Canvas, doc) -> None:
        canvas_obj.saveState()
        canvas_obj.setStrokeColor(RULE)
        canvas_obj.setLineWidth(0.5)
        canvas_obj.line(0.9 * inch, 0.72 * inch, LETTER[0] - 0.9 * inch, 0.72 * inch)
        canvas_obj.setFont("Helvetica", 7.5)
        canvas_obj.setFillColor(SLATE)
        canvas_obj.drawString(
            0.9 * inch,
            0.55 * inch,
            _pdf_safe(f"ClaimShield AI  |  Confidential  |  Case {case_id}"),
        )
        canvas_obj.setFont("Helvetica", 6.5)
        canvas_obj.drawCentredString(
            LETTER[0] / 2,
            0.4 * inch,
            _pdf_safe(
                "ClaimShield AI is an automated document assistant, not a law firm, "
                "and does not provide legal advice."
            ),
        )
        canvas_obj.drawRightString(
            LETTER[0] - 0.9 * inch, 0.55 * inch, f"Page {doc.page}"
        )
        canvas_obj.restoreState()

    return draw


def build_demand_letter_pdf(case: Case, letter_text: str, version: int) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.95 * inch,
        rightMargin=0.95 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.95 * inch,
        title=f"Demand Letter - Case {case.id}",
        author="ClaimShield AI",
        subject="Consumer warranty demand letter",
    )

    styles = getSampleStyleSheet()
    brand = ParagraphStyle(
        "Brand",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=NAVY,
        leading=14,
    )
    meta = ParagraphStyle(
        "Meta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        textColor=SLATE,
        leading=11,
    )
    body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.3,
        leading=14.5,
        textColor=colors.HexColor("#1B2733"),
        spaceAfter=8,
    )

    story = []
    header_table_data = [
        [
            Paragraph("ClaimShield AI", brand),
            Paragraph(
                _pdf_safe(
                    f"DEMAND LETTER<br/>Version {version} &nbsp;|&nbsp; "
                    f"{datetime.now(UTC).strftime('%B %d, %Y')}"
                ),
                meta,
            ),
        ]
    ]

    header = Table(header_table_data, colWidths=[3.6 * inch, 2.4 * inch])
    header.setStyle(
        [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ]
    )
    story.append(header)
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=1.2, color=NAVY))
    story.append(Spacer(1, 18))

    blocks = [block.strip() for block in letter_text.split("\n\n") if block.strip()]
    for block in blocks:
        safe = _pdf_safe(block)
        safe = escape(safe).replace("\n", "<br/>")
        # Avoid reportlab parsing accidental markup from document text.
        story.append(Paragraph(safe, body))

    doc.build(story, onFirstPage=_footer(str(case.id)), onLaterPages=_footer(str(case.id)))
    return buffer.getvalue()

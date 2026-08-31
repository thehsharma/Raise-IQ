"""Quotation and job card PDFs (Modules J and L).

Built with ReportLab's platypus layout engine: content flows into a page
template, so a quotation with 2 lines and one with 30 both come out correctly
without any manual page arithmetic.

Two deliberate choices:

- **Nothing is invented on the page.** Company details come from configuration.
  If they have not been supplied, the field is left blank rather than filled
  with a plausible-looking address.
- **Demo data is stamped.** If a quotation was built from placeholder rates,
  the PDF says so on its face. A convincing PDF is exactly the artefact most
  likely to be mistaken for a real offer.
"""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import get_settings

# A restrained industrial palette: one accent, plenty of white space, no
# decoration that does not carry information.
_INK = colors.HexColor("#1a2332")
_MUTED = colors.HexColor("#5b6b7f")
_ACCENT = colors.HexColor("#1e4d6b")
_RULE = colors.HexColor("#c8d2dc")
_BAND = colors.HexColor("#eef2f6")
_WARNING = colors.HexColor("#b45309")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "company": ParagraphStyle(
            "company", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=16, textColor=_ACCENT, leading=19,
        ),
        "company_detail": ParagraphStyle(
            "company_detail", parent=base["Normal"], fontSize=8,
            textColor=_MUTED, leading=11,
        ),
        "doc_title": ParagraphStyle(
            "doc_title", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=15, textColor=_INK, alignment=TA_RIGHT, leading=18,
        ),
        "meta": ParagraphStyle(
            "meta", parent=base["Normal"], fontSize=8.5,
            textColor=_INK, alignment=TA_RIGHT, leading=12,
        ),
        "section": ParagraphStyle(
            "section", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=8.5, textColor=_ACCENT, leading=12, spaceAfter=3,
        ),
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=8.5, leading=12),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontSize=8, leading=10.5),
        "cell_right": ParagraphStyle(
            "cell_right", parent=base["Normal"], fontSize=8, leading=10.5, alignment=TA_RIGHT
        ),
        "small": ParagraphStyle(
            "small", parent=base["Normal"], fontSize=7.5, textColor=_MUTED, leading=10
        ),
        "small_right": ParagraphStyle(
            "small_right", parent=base["Normal"], fontSize=7.5, textColor=_MUTED,
            leading=10, alignment=TA_RIGHT,
        ),
        "banner": ParagraphStyle(
            "banner", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5,
            textColor=_WARNING, alignment=TA_CENTER, leading=11,
        ),
    }


def _money(value: Decimal | float | None) -> str:
    """Format a rupee amount with thousands separators."""
    if value is None:
        return "-"
    return f"{Decimal(str(value)):,.2f}"


def _company_block(styles) -> Table:
    """The letterhead. Blank where details have not been configured."""
    settings = get_settings()
    lines = [settings.company_address]
    contact = " | ".join(p for p in (settings.company_phone, settings.company_email) if p)
    if contact:
        lines.append(contact)
    if settings.company_gst:
        lines.append(f"GSTIN: {settings.company_gst}")

    left = [Paragraph(settings.company_name, styles["company"])]
    left += [Paragraph(line, styles["company_detail"]) for line in lines if line]
    return left


def _header(styles, title: str, meta_rows: list[tuple[str, str]]) -> Table:
    """Letterhead on the left, document identity on the right."""
    meta_html = "<br/>".join(f"<b>{label}</b>&nbsp;&nbsp;{value}" for label, value in meta_rows)
    right = [
        Paragraph(title, styles["doc_title"]),
        Spacer(1, 4),
        Paragraph(meta_html, styles["meta"]),
    ]
    table = Table([[_company_block(styles), right]], colWidths=[105 * mm, 65 * mm])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, _ACCENT),
            ]
        )
    )
    return table


def _party_block(styles, heading: str, lines: list[str]) -> list:
    content = [Paragraph(heading, styles["section"])]
    content += [Paragraph(line, styles["body"]) for line in lines if line]
    return content


def _terms_table(styles, rows: list[tuple[str, str]], width: float) -> Table:
    data = [
        [Paragraph(f"<b>{label}</b>", styles["cell"]), Paragraph(value or "-", styles["cell"])]
        for label, value in rows
    ]
    table = Table(data, colWidths=[width * 0.32, width * 0.68])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


def build_quotation_pdf(quotation, items, *, is_demo_data: bool = False) -> bytes:
    """Render a quotation to PDF bytes."""
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"Quotation {quotation.quotation_number}",
        author=get_settings().company_name,
    )
    usable_width = doc.width
    story: list = []

    if is_demo_data:
        story.append(
            Paragraph(
                "DEMONSTRATION DOCUMENT - built from placeholder rates. "
                "NOT A VALID COMMERCIAL OFFER.",
                styles["banner"],
            )
        )
        story.append(Spacer(1, 6))

    story.append(
        _header(
            styles,
            "QUOTATION",
            [
                ("Quotation No.", quotation.quotation_number),
                ("Date", quotation.quotation_date.strftime("%d %b %Y")),
                (
                    "Valid until",
                    quotation.valid_until.strftime("%d %b %Y") if quotation.valid_until else "-",
                ),
            ],
        )
    )
    story.append(Spacer(1, 10))

    # --- Customer -----------------------------------------------------------
    customer = quotation.customer
    bill_to = _party_block(
        styles,
        "BILL TO",
        [
            f"<b>{customer.company_name}</b>",
            customer.contact_person or "",
            customer.billing_address or "",
            f"GSTIN: {customer.gst_number}" if customer.gst_number else "",
        ],
    )
    ship_to = _party_block(
        styles,
        "DELIVER TO",
        [customer.delivery_address or customer.billing_address or "As advised", ""],
    )
    parties = Table([[bill_to, ship_to]], colWidths=[usable_width * 0.55, usable_width * 0.45])
    parties.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(parties)
    story.append(Spacer(1, 6))

    # --- Line items ---------------------------------------------------------
    header = ["#", "Description", "Grade", "Size", "Tol.", "Length", "Qty (kg)", "Rate/kg", "Amount"]
    data = [[Paragraph(f"<b>{h}</b>", styles["cell"] if i < 6 else styles["cell_right"])
             for i, h in enumerate(header)]]

    for item in items:
        data.append(
            [
                Paragraph(str(item.line_number), styles["cell"]),
                Paragraph(item.description, styles["cell"]),
                Paragraph(item.material_grade or "-", styles["cell"]),
                Paragraph(item.size_description or "-", styles["cell"]),
                Paragraph(item.tolerance or "-", styles["cell"]),
                Paragraph(f"{item.length_mm:g} mm" if item.length_mm else "-", styles["cell"]),
                Paragraph(f"{Decimal(item.quantity_kg):,.3f}", styles["cell_right"]),
                Paragraph(_money(item.rate_per_kg), styles["cell_right"]),
                Paragraph(_money(item.amount), styles["cell_right"]),
            ]
        )

    widths = [8, 44, 18, 22, 13, 19, 22, 20, 26]
    scale = usable_width / sum(widths)
    table = Table(data, colWidths=[w * scale for w in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _ACCENT),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.4, _RULE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _BAND]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 8))

    # --- Totals -------------------------------------------------------------
    totals_rows = [
        ("Subtotal", _money(quotation.subtotal)),
        ("Tax", _money(quotation.tax_amount)),
        ("Total", _money(quotation.total_value)),
    ]
    totals_data = [
        [
            Paragraph(f"<b>{label}</b>" if label == "Total" else label, styles["cell_right"]),
            Paragraph(f"<b>{value}</b>" if label == "Total" else value, styles["cell_right"]),
        ]
        for label, value in totals_rows
    ]
    totals = Table(totals_data, colWidths=[usable_width * 0.22, usable_width * 0.18])
    totals.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, _ACCENT),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    totals_wrapper = Table([["", totals]], colWidths=[usable_width * 0.60, usable_width * 0.40])
    totals_wrapper.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(totals_wrapper)
    story.append(Spacer(1, 12))

    # --- Terms --------------------------------------------------------------
    story.append(Paragraph("TERMS AND CONDITIONS", styles["section"]))
    story.append(
        _terms_table(
            styles,
            [
                ("Delivery", quotation.delivery_terms or "-"),
                ("Payment", quotation.payment_terms or "-"),
                ("Freight", quotation.freight_terms or "-"),
                (
                    "Validity",
                    quotation.valid_until.strftime("%d %b %Y") if quotation.valid_until else "-",
                ),
            ],
            usable_width,
        )
    )

    if quotation.notes:
        story.append(Spacer(1, 8))
        story.append(Paragraph("NOTES", styles["section"]))
        story.append(Paragraph(quotation.notes, styles["body"]))

    # --- Signature ----------------------------------------------------------
    story.append(Spacer(1, 22))
    approver = quotation.approved_by.full_name if quotation.approved_by else "Pending approval"
    signature = Table(
        [
            [
                Paragraph(
                    "This is a computer-generated quotation. Prices are subject to "
                    "the terms above.",
                    styles["small"],
                ),
                [
                    Paragraph(f"for <b>{get_settings().company_name}</b>", styles["cell_right"]),
                    Spacer(1, 18),
                    Paragraph(approver, styles["cell_right"]),
                    Paragraph("Authorised Signatory", styles["small_right"]),
                ],
            ]
        ],
        colWidths=[usable_width * 0.58, usable_width * 0.42],
    )
    signature.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0)])
    )
    story.append(signature)

    doc.build(story, onFirstPage=_page_furniture, onLaterPages=_page_furniture)
    return buffer.getvalue()


def build_job_card_pdf(job, *, is_demo_data: bool = False) -> bytes:
    """Render a production job card to PDF bytes (Module L)."""
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"Job Card {job.job_number}",
        author=get_settings().company_name,
    )
    usable_width = doc.width
    story: list = []

    if is_demo_data:
        story.append(
            Paragraph("DEMONSTRATION DOCUMENT - not a live production instruction.", styles["banner"])
        )
        story.append(Spacer(1, 6))

    story.append(
        _header(
            styles,
            "PRODUCTION JOB CARD",
            [
                ("Job No.", job.job_number),
                ("Order No.", job.order.order_number),
                ("Status", job.status.value.replace("_", " ").title()),
            ],
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("MATERIAL AND SPECIFICATION", styles["section"]))
    story.append(
        _terms_table(
            styles,
            [
                ("Grade", job.material_grade or "-"),
                ("Raw material", job.raw_material_description or "-"),
                ("Final dimensions", job.final_dimensions or "-"),
                ("Tolerance", job.tolerance or "-"),
                ("Quantity", f"{job.quantity_kg:,.3f} kg" if job.quantity_kg else "-"),
            ],
            usable_width,
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("PROCESS PLAN", styles["section"]))
    story.append(
        _terms_table(
            styles,
            [
                ("Process route", job.process_route or "-"),
                ("Planned input", f"{job.planned_input_kg:,.3f} kg" if job.planned_input_kg else "-"),
                (
                    "Planned output",
                    f"{job.planned_output_kg:,.3f} kg" if job.planned_output_kg else "-",
                ),
                ("Machine", job.assigned_machine or "To be allocated"),
                (
                    "Planned start",
                    job.planned_start.strftime("%d %b %Y") if job.planned_start else "-",
                ),
                (
                    "Planned completion",
                    job.planned_completion.strftime("%d %b %Y") if job.planned_completion else "-",
                ),
            ],
            usable_width,
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("QUALITY AND DISPATCH", styles["section"]))
    story.append(
        _terms_table(
            styles,
            [
                ("Quality checks", job.quality_checkpoints or "-"),
                ("Testing", job.testing_requirements or "-"),
                ("Packaging", job.packaging_instructions or "-"),
            ],
            usable_width,
        )
    )

    if job.operator_notes:
        story.append(Spacer(1, 8))
        story.append(Paragraph("OPERATOR NOTES", styles["section"]))
        story.append(Paragraph(job.operator_notes, styles["body"]))

    # Space for the shop floor to sign off by hand.
    story.append(Spacer(1, 20))
    signoff = Table(
        [
            [
                Paragraph("<b>Produced by</b>", styles["cell"]),
                Paragraph("<b>Inspected by</b>", styles["cell"]),
                Paragraph("<b>Approved by</b>", styles["cell"]),
            ],
            ["", "", ""],
        ],
        colWidths=[usable_width / 3] * 3,
        rowHeights=[16, 30],
    )
    signoff.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, _RULE),
                ("BACKGROUND", (0, 0), (-1, 0), _BAND),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(signoff)

    doc.build(story, onFirstPage=_page_furniture, onLaterPages=_page_furniture)
    return buffer.getvalue()


def _page_furniture(canvas, doc) -> None:
    """Footer rule, generation date and page number on every page."""
    canvas.saveState()
    canvas.setStrokeColor(_RULE)
    canvas.setLineWidth(0.4)
    canvas.line(20 * mm, 14 * mm, A4[0] - 20 * mm, 14 * mm)

    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(_MUTED)
    canvas.drawString(20 * mm, 10 * mm, f"Generated {date.today().strftime('%d %b %Y')} by RaiseIQ")
    canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {canvas.getPageNumber()}")
    canvas.restoreState()

"""Printable job cards (Repairs Service Form) and waybills, laid out like the paper books."""
from __future__ import annotations

import io
import os
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

import config
from utils import documents

INK = colors.HexColor("#1f2328")
GREY = colors.HexColor("#5b6270")
BAND = colors.HexColor("#2b2f36")
LIGHT = colors.HexColor("#d9dde3")
PAGE_W, PAGE_H = A4
MARGIN = 14 * mm
WIDTH = PAGE_W - 2 * MARGIN

S = {
    "company": ParagraphStyle("company", fontName="Helvetica-Bold", fontSize=19, leading=22,
                              textColor=INK, alignment=TA_CENTER),
    "addr": ParagraphStyle("addr", fontName="Helvetica", fontSize=7.6, leading=9.6,
                           textColor=INK, alignment=TA_CENTER),
    "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=8.6, leading=11, textColor=INK),
    "value": ParagraphStyle("value", fontName="Helvetica", fontSize=9.6, leading=12, textColor=INK),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=10, textColor=INK),
    "head": ParagraphStyle("head", fontName="Helvetica-BoldOblique", fontSize=9.6, leading=12, textColor=INK),
    "box_title": ParagraphStyle("box_title", fontName="Helvetica-Bold", fontSize=11, leading=14,
                                textColor=INK, alignment=TA_CENTER),
    "band": ParagraphStyle("band", fontName="Helvetica-Bold", fontSize=12, leading=14,
                           textColor=colors.white),
    "no": ParagraphStyle("no", fontName="Helvetica-Bold", fontSize=14, leading=16,
                         textColor=colors.HexColor("#b3261e"), alignment=TA_RIGHT),
    "foot": ParagraphStyle("foot", fontName="Helvetica", fontSize=6.8, leading=8, textColor=GREY),
}


def _p(text, style="value"):
    return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), S[style])


def _logo(width_mm: float):
    path = config.LOGO_PATH
    if not os.path.exists(path):
        return Spacer(1, 1)
    try:
        img = Image(path)
        ratio = img.imageHeight / float(img.imageWidth or 1)
        img.drawWidth = width_mm * mm
        img.drawHeight = width_mm * mm * ratio
        return img
    except Exception:
        return Spacer(1, 1)


def _field(label, value, label_w):
    """'LABEL: value' with a dotted rule under the value, like the printed form."""
    return [_p(label + ":", "label"), _p(value)]


def _fields_table(rows, col_widths):
    t = Table(rows, colWidths=col_widths)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 1),
    ]
    for r in range(len(rows)):
        for c in range(1, len(col_widths), 2):
            style.append(("LINEBELOW", (c, r), (c, r), 0.5, GREY, None, (1, 2)))
    t.setStyle(TableStyle(style))
    return t


def _box(ticked: bool) -> str:
    return "[X]" if ticked else "[  ]"


def _checks(options, chosen, cols, width, extra=None):
    """Tick-box grid. extra: list of (label, value) shown as extra cells."""
    chosen = {c.lower() for c in chosen}
    cells = [_p(f"{_box(o.lower() in chosen)}  {o.upper()}", "small") for o in options]
    for label, value in (extra or []):
        cells.append(_p(f"{_box(bool(value))}  {label.upper()}{(': ' + str(value)) if value else ''}", "small"))
    rows = [cells[i:i + cols] for i in range(0, len(cells), cols)]
    if rows and len(rows[-1]) < cols:
        rows[-1] += [""] * (cols - len(rows[-1]))
    t = Table(rows, colWidths=[width / cols] * cols)
    t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                           ("LEFTPADDING", (0, 0), (-1, -1), 1)]))
    return t


def _header(form_title: str, number: str):
    logo = _logo(30)
    company = [
        logo,
        Paragraph("GEO-TECH SYSTEMS LIMITED", S["company"]),
        Paragraph(escape(config.COMPANY_ADDRESS), S["addr"]),
        Paragraph(escape(config.COMPANY_TELS), S["addr"]),
        Paragraph(escape(config.COMPANY_EMAILS), S["addr"]),
    ]
    top = Table([[company]], colWidths=[WIDTH])
    top.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    band = Table([[Paragraph(escape(form_title), S["band"]), Paragraph(f"N<u>o</u>  {escape(number)}", S["no"])]],
                 colWidths=[WIDTH * 0.68, WIDTH * 0.32])
    band.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), BAND),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (0, 0), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return [top, Spacer(1, 3 * mm), band, Spacer(1, 3 * mm)]


def _fmt_date(value) -> str:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return str(value or "")


def _footer(canvas, doc, printed_by: str, label: str):
    canvas.saveState()
    canvas.setFont("Helvetica", 6.8)
    canvas.setFillColor(GREY)
    canvas.drawString(MARGIN, 8 * mm, f"{label} · printed {datetime.now():%d %b %Y %H:%M} by {printed_by}")
    canvas.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


# ======================= JOB CARD =======================
def job_card_pdf(card: dict, items: list, printed_by: str = "") -> bytes:
    number = documents.card_number(card.get("card_no"))
    story = _header("TOPCON  SOKKIA - REPAIRS SERVICE FORM", number)

    date_s = _fmt_date(card.get("date"))
    lw, vw = 34 * mm, WIDTH - 34 * mm
    story.append(_fields_table([_field("CUSTOMER", card.get("customer_name"), lw)], [lw, vw]))
    story.append(_fields_table(
        [_field("ADDRESS", card.get("address"), lw) + _field("TEL", card.get("phone"), 12 * mm)],
        [lw, WIDTH * 0.62 - lw, 12 * mm, WIDTH * 0.38 - 12 * mm]))
    story.append(_fields_table([_field("CONTACT PERSON", card.get("contact_person"), lw)], [lw, vw]))
    story.append(_fields_table(
        [_field("DATE", date_s, 12 * mm) + _field("ORDER NO", card.get("order_no"), 20 * mm)],
        [12 * mm, WIDTH * 0.4 - 12 * mm, 20 * mm, WIDTH * 0.6 - 20 * mm]))
    story.append(Spacer(1, 3 * mm))

    for n, job in enumerate(items, start=1):
        acc = documents.load_json(job.get("accessories", ""), {})
        flt = documents.load_json(job.get("faults", ""), {})
        reasons = [r.strip() for r in str(job.get("reason_type", "")).split(",") if r.strip()]
        title = "INSTRUMENT DETAILS" + (f"  ({n} of {len(items)})" if len(items) > 1 else "")
        details = Table([
            [_p(title, "head"), ""],
            _field("INSTRUMENT MAKE", job.get("brand"), 0),
            _field("MODEL", job.get("model"), 0),
            _field("INSTRUMENT TYPE", job.get("instrument_type"), 0),
            _field("SERIAL No.", job.get("serial_number"), 0),
            _field("JOB No.", job.get("job_id"), 0),
        ], colWidths=[34 * mm, WIDTH * 0.4 - 34 * mm])
        details.setStyle(TableStyle([
            ("SPAN", (0, 0), (1, 0)),
            ("LINEBELOW", (1, 1), (1, -1), 0.5, GREY, None, (1, 2)),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 1),
        ]))
        accessories = [_p("ACCESSORIES", "head"),
                       _checks(config.ACCESSORIES, acc.get("items", []), 3, WIDTH * 0.6,
                               extra=[("No. of battery", acc.get("batteries") or ""),
                                      ("Others", acc.get("other", ""))])]
        top = Table([[details, accessories]], colWidths=[WIDTH * 0.4, WIDTH * 0.6])
        top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 0)]))

        fault_rows = [_p("FAULT DESCRIPTION", "head"),
                      _checks(config.FAULTS, flt.get("items", []), 2, WIDTH)]
        if flt.get("notes"):
            fault_rows.append(_p(flt["notes"]))

        work = [_p("WORK REQUESTED BY CUSTOMER", "head"),
                _checks(config.REASON_TYPES, reasons, 5, WIDTH)]
        if job.get("description"):
            work.append(_p(job["description"]))

        block = Table([[top], [fault_rows], [work]], colWidths=[WIDTH])
        block.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, LIGHT),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story += [KeepTogether(block), Spacer(1, 3 * mm)]

    agreement = _p("Please carry out the above repairs, I/we agree that the bill is due for payment on "
                   "completion of the job or advance payment where necessary.", "small")
    sign = Table([
        [_p(card.get("prepared_by"), "value"), "", ""],
        [_p("PREPARED BY", "head"), "", _p("CUSTOMER'S SIGNATURE", "head")],
    ], colWidths=[WIDTH * 0.45, WIDTH * 0.15, WIDTH * 0.4], rowHeights=[10 * mm, None])
    sign.setStyle(TableStyle([
        ("LINEABOVE", (0, 1), (0, 1), 0.5, GREY, None, (1, 2)),
        ("LINEABOVE", (2, 1), (2, 1), 0.5, GREY, None, (1, 2)),
        ("VALIGN", (0, 0), (-1, 0), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1),
    ]))

    lines = Table([[_p(f"{i}.", "small"), ""] for i in range(1, 7)],
                  colWidths=[9 * mm, WIDTH * 0.58 - 9 * mm], rowHeights=[6.5 * mm] * 6)
    lines.setStyle(TableStyle([("LINEBELOW", (1, 0), (1, -1), 0.5, GREY, None, (1, 2)),
                               ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    found = Table([[_p("I have tested this apparatus on completion of the work requested and found:-", "small")],
                   [""], [""], [""], [_p("ENGINEER/TECHNICIAN", "head")]],
                  colWidths=[WIDTH * 0.36], rowHeights=[None, 7 * mm, 7 * mm, 7 * mm, None])
    found.setStyle(TableStyle([("LINEBELOW", (0, 1), (0, 3), 0.5, GREY, None, (1, 2))]))
    engineer = Table([[Paragraph("WORK CARRIED OUT BY ENGINEER", S["box_title"]), ""], [lines, found]],
                     colWidths=[WIDTH * 0.6, WIDTH * 0.4 - 2])
    engineer.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)),
        ("BOX", (0, 0), (-1, -1), 1.2, INK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(KeepTogether([agreement, Spacer(1, 2 * mm), sign, Spacer(1, 4 * mm), engineer]))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=10 * mm, bottomMargin=14 * mm,
                            title=f"Job card {number}", author=config.COMPANY_NAME)
    label = f"Job card {number}"
    doc.build(story, onFirstPage=lambda c, d: _footer(c, d, printed_by, label),
              onLaterPages=lambda c, d: _footer(c, d, printed_by, label))
    return buf.getvalue()


# ======================= WAYBILL =======================
WAYBILL_ROWS = 14


def waybill_pdf(waybill: dict, printed_by: str = "") -> bytes:
    number = documents.waybill_number(waybill.get("waybill_no"))
    logo = _logo(42)
    contact = Paragraph("<br/>".join(escape(x) for x in (
        "27 Samora Machel Road, Asylum Down,", "P. O. Box GP 14727, Accra-Ghana",
        "Tel: 233-0302-245945 / 226049 / 245747 / 233717", "Fax: 233-0302-236475 / 233707",
        "E-mail: stephen@geotechsys.com / geotech@geotechsys.com", "www.geotechsys.com")),
        ParagraphStyle("c", parent=S["small"], textColor=colors.white, fontSize=7.8, leading=10))
    top = Table([[logo, contact]], colWidths=[WIDTH * 0.45, WIDTH * 0.55])
    top.setStyle(TableStyle([("BACKGROUND", (1, 0), (1, 0), BAND), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                             ("LEFTPADDING", (1, 0), (1, 0), 8), ("TOPPADDING", (1, 0), (1, 0), 6),
                             ("BOTTOMPADDING", (1, 0), (1, 0), 6)]))
    title = Table([[Paragraph("WAYBILL", ParagraphStyle("w", fontName="Times-Bold", fontSize=20, leading=22,
                                                        textColor=INK)),
                    Paragraph(escape(number), ParagraphStyle("n", fontName="Courier-Bold", fontSize=15,
                                                             leading=18, textColor=INK)),
                    _p("Date:", "label"), _p(_fmt_date(waybill.get("date")))]],
                  colWidths=[WIDTH * 0.3, WIDTH * 0.32, 12 * mm, WIDTH * 0.38 - 12 * mm])
    title.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), LIGHT), ("BOX", (0, 0), (0, 0), 0.8, INK),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("LINEBELOW", (3, 0), (3, 0), 0.5, GREY, None, (1, 2))]))

    story = [top, Spacer(1, 4 * mm), title, Spacer(1, 3 * mm)]
    lw = 26 * mm
    story.append(_fields_table([_field("To", waybill.get("to_name"), lw)], [lw, WIDTH - lw]))
    story.append(_fields_table([_field("Address", waybill.get("address"), lw)], [lw, WIDTH - lw]))
    story.append(_fields_table(
        [_field("Driver's Name", waybill.get("driver_name"), lw) + _field("L.P.O. No.", waybill.get("lpo_no"), 20 * mm)],
        [lw, WIDTH * 0.6 - lw, 20 * mm, WIDTH * 0.4 - 20 * mm]))
    story.append(Spacer(1, 3 * mm))

    items = documents.waybill_items(waybill)
    hdr = ParagraphStyle("h", parent=S["label"], alignment=TA_CENTER, fontSize=9.5)
    rows = [[Paragraph("No.", hdr), Paragraph("Description of Goods", hdr), Paragraph("Qty.<br/>Ordered", hdr),
             Paragraph("Qty.<br/>Supplied", hdr), Paragraph("Back<br/>Order", hdr)]]
    for i, it in enumerate(items, start=1):
        rows.append([_p(i), _p(it.get("description")), _p(it.get("qty_ordered")),
                     _p(it.get("qty_supplied")), _p(it.get("back_order"))])
    while len(rows) < WAYBILL_ROWS + 1:
        rows.append(["", "", "", "", ""])
    goods = Table(rows, colWidths=[12 * mm, WIDTH - 12 * mm - 3 * 23 * mm, 23 * mm, 23 * mm, 23 * mm],
                  repeatRows=1, minRowHeights=[0] + [7.5 * mm] * (len(rows) - 1))
    goods.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("BOX", (0, 0), (-1, -1), 1, INK),
        ("LINEAFTER", (0, 0), (-2, -1), 0.8, INK),
        ("LINEBELOW", (0, 0), (-1, 0), 1, INK),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, GREY, None, (2, 2)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 1), (-1, -1), "CENTER"), ("ALIGN", (0, 1), (0, -1), "CENTER"),
    ]))
    story += [goods, Spacer(1, 4 * mm)]

    half = WIDTH / 2
    left = Table([
        [_p("Dispatched by:", "label"), _p(waybill.get("dispatched_by"))],
        ["", ""],
        [_p("Driver's Sign:", "label"), ""],
        [_p("Date:", "label"), _p(_fmt_date(waybill.get("date")))],
        [_p("Vehicle No.:", "label"), _p(waybill.get("vehicle_no"))],
    ], colWidths=[27 * mm, half - 27 * mm - 4], rowHeights=[9 * mm] * 5)
    right = Table([
        [_p("Received by:", "label"), ""],
        ["", ""],
        [_p("I certify that I have received the above items in good order and condition", "small"), ""],
        [_p("Date:", "label"), ""],
        [_p("Signature:", "label"), ""],
    ], colWidths=[25 * mm, half - 25 * mm - 4], rowHeights=[9 * mm] * 5)
    for t in (left, right):
        t.setStyle(TableStyle([("LINEBELOW", (1, 0), (1, -1), 0.5, GREY, None, (1, 2)),
                               ("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 1)]))
    right.setStyle(TableStyle([("SPAN", (0, 2), (1, 2)), ("LINEBELOW", (0, 2), (1, 2), 0.6, colors.white),
                               ("VALIGN", (0, 2), (1, 2), "MIDDLE")]))
    sig = Table([[left, right]], colWidths=[half, half])
    sig.setStyle(TableStyle([("LINEAFTER", (0, 0), (0, 0), 0.8, INK), ("LINEABOVE", (0, 0), (-1, 0), 1, INK),
                             ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(sig)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=12 * mm, bottomMargin=14 * mm,
                            title=f"Waybill {number}", author=config.COMPANY_NAME)
    label = f"Waybill {number}"
    doc.build(story, onFirstPage=lambda c, d: _footer(c, d, printed_by, label),
              onLaterPages=lambda c, d: _footer(c, d, printed_by, label))
    return buf.getvalue()

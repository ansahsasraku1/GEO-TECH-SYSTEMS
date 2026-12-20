"""Branded PDF reports (activity log, attendance, customer messages).

Every page carries:
  * the company logo and name at the top left, the report title and period at the right;
  * the company logo faded in the middle of the page (opacity is adjustable);
  * "Printed by <name> (<role>) on <date time>" and "Page x of y" at the bottom.
"""
from __future__ import annotations

import io
import os
from functools import lru_cache

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

import config

BLUE = colors.HexColor("#0b3d91")
BLUE_50 = colors.HexColor("#eef3fb")
RED = colors.HexColor("#d62828")
TEXT = colors.HexColor("#16213a")
MUTED = colors.HexColor("#5d6a82")
BORDER = colors.HexColor("#d5dcea")
ZEBRA = colors.HexColor("#f6f8fc")

_HEADER_H = 26 * mm
_FOOTER_H = 16 * mm

_cell = ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10, textColor=TEXT,
                       alignment=TA_LEFT)
_head = ParagraphStyle("head", parent=_cell, fontName="Helvetica-Bold", textColor=colors.white)
_h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=BLUE,
                     spaceBefore=4, spaceAfter=6)
_note = ParagraphStyle("note", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTED)
_kpi_value = ParagraphStyle("kv", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=BLUE)
_kpi_label = ParagraphStyle("kl", fontName="Helvetica", fontSize=7.5, leading=9, textColor=MUTED)


@lru_cache(maxsize=8)
def _logo(path: str, mtime: float, opacity: float):
    """Logo as an ImageReader; opacity < 1 makes it faded (alpha channel scaled)."""
    with Image.open(path) as im:
        im = im.convert("RGBA")
        im.thumbnail((900, 900))
        if opacity < 1:
            # Make the white background transparent so the faded mark looks clean.
            pixels = [
                (r, g, b, 0) if r > 240 and g > 240 and b > 240 else (r, g, b, int(a * opacity))
                for (r, g, b, a) in im.getdata()
            ]
            im.putdata(pixels)
        buf = io.BytesIO()
        im.save(buf, "PNG")
    buf.seek(0)
    return ImageReader(buf), im.size


def _logo_for(opacity: float):
    path = config.LOGO_PATH
    try:
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return _logo(path, os.path.getmtime(path), round(float(opacity), 2))
    except Exception:
        pass
    return None


MAX_CELL_CHARS = 450        # longer text (e.g. whole email bodies) is shortened in print


def _fit(value, limit: int = MAX_CELL_CHARS) -> str:
    """One table cell must never be taller than a page: shorten very long text."""
    text = "" if value is None else str(value)
    if text in ("nan", "None", "NaT"):
        return ""
    text = " ".join(text.split())          # line breaks inside a cell waste a whole page
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def _esc(value) -> str:
    text = "" if value is None else str(value)
    if text in ("nan", "None", "NaT"):
        text = ""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class _NumberedCanvas(rl_canvas.Canvas):
    """Canvas that knows the total page count when it draws the footer."""

    footer = None       # set per document: callable(canvas, page, total)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            if self.footer:
                self.footer(self, self._pageNumber, total)
            super().showPage()
        super().save()


def build_pdf(*, title: str, period: str, printed_by: dict, printed_at: str,
              sections: list, kpis: list | None = None, opacity: float = 0.08,
              note: str = "", portrait: bool = False) -> bytes:
    """Build the PDF; if a row still cannot fit on a page, retry with shorter cells."""
    from reportlab.platypus.doctemplate import LayoutError

    last_error = None
    for limit in (MAX_CELL_CHARS, 180, 60):
        try:
            return _build_pdf(title=title, period=period, printed_by=printed_by,
                              printed_at=printed_at, sections=sections, kpis=kpis,
                              opacity=opacity, note=note, portrait=portrait, cell_limit=limit)
        except LayoutError as exc:
            last_error = exc
    raise ValueError("Some rows are too long to print. Narrow the filters and try again.") from last_error


def _build_pdf(*, title, period, printed_by, printed_at, sections, kpis, opacity, note,
               portrait, cell_limit) -> bytes:
    """Build a branded PDF.

    sections: [{"heading": str, "columns": [..], "rows": [[..], ..],
                "widths": [relative widths] (optional)}]
    kpis: [(label, value), ...] shown as cards on the first page.
    """
    pagesize = A4 if portrait else landscape(A4)
    page_w, page_h = pagesize
    margin = 14 * mm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize, leftMargin=margin, rightMargin=margin,
        topMargin=_HEADER_H + 6 * mm, bottomMargin=_FOOTER_H + 4 * mm,
        title=f"{title} — {config.COMPANY_NAME}", author=config.COMPANY_NAME,
        subject=period, creator=config.COMPANY_NAME,
    )
    usable_w = page_w - 2 * margin
    faded = _logo_for(opacity) if opacity > 0 else None
    solid = _logo_for(1.0)
    who = printed_by.get("full_name") or printed_by.get("username") or "Unknown"
    role = printed_by.get("role", "")
    printed_line = f"Printed by {who}{f' ({role})' if role else ''} on {printed_at}"

    def draw_page(c, _doc):
        c.saveState()
        # Watermark: faded logo in the middle of the page.
        if faded:
            reader, (w, h) = faded
            size = min(page_w, page_h) * 0.55
            scale = size / max(w, h)
            dw, dh = w * scale, h * scale
            c.drawImage(reader, (page_w - dw) / 2, (page_h - dh) / 2 - 6 * mm, dw, dh,
                        mask="auto", preserveAspectRatio=True)
        # Header band.
        top = page_h - 10 * mm
        x = margin
        if solid:
            reader, (w, h) = solid
            lh = 15 * mm
            lw = lh * w / h
            c.drawImage(reader, x, top - lh, lw, lh, mask="auto", preserveAspectRatio=True)
            x += lw + 4 * mm
        c.setFillColor(BLUE)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(x, top - 6 * mm, config.COMPANY_NAME)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8)
        c.drawString(x, top - 11 * mm, getattr(config, "COMPANY_TAGLINE", "") or "Official company record")
        c.setFillColor(TEXT)
        c.setFont("Helvetica-Bold", 12)
        c.drawRightString(page_w - margin, top - 5 * mm, title)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8.5)
        c.drawRightString(page_w - margin, top - 10 * mm, period)
        c.setStrokeColor(BLUE)
        c.setLineWidth(1.6)
        c.line(margin, top - 17 * mm, page_w - margin, top - 17 * mm)
        c.setStrokeColor(RED)
        c.setLineWidth(1.6)
        c.line(page_w - margin - 30 * mm, top - 17 * mm, page_w - margin, top - 17 * mm)
        c.restoreState()

    def draw_footer(c, page, total):
        c.saveState()
        y = 10 * mm
        c.setStrokeColor(BORDER)
        c.setLineWidth(0.6)
        c.line(margin, y + 5 * mm, page_w - margin, y + 5 * mm)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 7.5)
        c.drawString(margin, y, printed_line)
        c.drawCentredString(page_w / 2, y, f"{config.COMPANY_NAME} · Confidential")
        c.setFillColor(BLUE)
        c.setFont("Helvetica-Bold", 8)
        c.drawRightString(page_w - margin, y, f"Page {page} of {total}")
        c.restoreState()

    story = []
    if kpis:
        n = len(kpis)
        cells = [[Paragraph(_esc(v), _kpi_value) for _, v in kpis],
                 [Paragraph(_esc(label), _kpi_label) for label, _ in kpis]]
        kpi_table = Table(cells, colWidths=[usable_w / n] * n)
        kpi_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BLUE_50),
            ("LINEBEFORE", (1, 0), (-1, -1), 2, colors.white),
            ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story += [kpi_table, Spacer(1, 6 * mm)]
    if note:
        story += [Paragraph(_esc(note), _note), Spacer(1, 4 * mm)]

    for section in sections:
        cols = section["columns"]
        rows = section["rows"]
        heading = Paragraph(_esc(section.get("heading", "")), _h2) if section.get("heading") else None
        if not rows:
            block = [heading] if heading else []
            block.append(Paragraph("No records for this period.", _note))
            story += [KeepTogether(block), Spacer(1, 5 * mm)]
            continue
        rel = section.get("widths") or [1] * len(cols)
        total = float(sum(rel))
        widths = [usable_w * r / total for r in rel]
        data = [[Paragraph(_esc(c), _head) for c in cols]]
        data += [[Paragraph(_esc(_fit(v, cell_limit)), _cell) for v in r] for r in rows]
        table = Table(data, colWidths=widths, repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), BLUE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]
        for i in range(1, len(data)):
            if i % 2 == 0:
                # Light zebra rows, semi-transparent so the watermark still shows through.
                style.append(("BACKGROUND", (0, i), (-1, i), colors.Color(0.96, 0.97, 0.99, alpha=0.6)))
        table.setStyle(TableStyle(style))
        if heading:
            story.append(heading)
        story += [table, Spacer(1, 6 * mm)]

    canvas_cls = type("BrandedCanvas", (_NumberedCanvas,), {"footer": staticmethod(draw_footer)})
    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page, canvasmaker=canvas_cls)
    return buf.getvalue()


def page_count(pdf: bytes) -> int:
    import pypdfium2 as pdfium

    return len(pdfium.PdfDocument(pdf))


def preview_images(pdf: bytes, pages: list, scale: float = 1.3) -> list:
    """PNG bytes for the requested (0-based) pages."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf)
    out = []
    for i in pages:
        if 0 <= i < len(doc):
            img = doc[i].render(scale=scale).to_pil()
            b = io.BytesIO()
            img.save(b, "PNG")
            out.append(b.getvalue())
    return out

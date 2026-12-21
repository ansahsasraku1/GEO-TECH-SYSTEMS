"""
estimate.py - Repair Estimate form + printable estimate sheet (Streamlit)

Workshop staff fill a form -> click "Save & Preview" -> click "Print" and get
the estimate sheet (with the company logo as a watermark).

Use in your app:
    from estimate import render_estimate_page, render_estimate_settings
    render_estimate_page(prepared_by_default="Rennie Agyekum")   # Workshop page
    render_estimate_settings()                                   # Admin page

Needs: streamlit, pandas, openpyxl   (optional: weasyprint for a PDF download)
"""

import base64
import html
import json
from datetime import date, datetime
from pathlib import Path
from string import Template

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from utils import storage

# --------------------------------------------------------------------------
# PATHS  (PROJECT_ROOT = the folder that contains your app's main file.
# If estimate.py lives in a sub-folder such as modules/, change to
# Path(__file__).resolve().parent.parent)
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS_DIR = PROJECT_ROOT / "assets"

DEFAULT_CHECKLIST = [
    "Check All Operation Functions Of The Instrument",
    "Checking & Alignment of Recticle",
    "Checking Focusing Tube",
    "Cleaning of Lenses",
    "Check & Lubricate All Moving Parts",
    "Inspection Of Parts For Wear & Tear",
    "Inspection With Collimators & Adjust to Factory Specification",
    "General Cleaning Of Instrument",
]

DEFAULT_DISCLAIMER = (
    "<b>Estimate is based on the reported fault and initial assessment.</b> "
    "Further diagnosis may identify additional faults requiring extra parts, "
    "labour, or repairs. Any additional costs will be communicated and require "
    "customer approval before work proceeds.<br><br>"
    "<b>Diagnostic Fee:</b> If the instrument cannot be repaired, or the customer "
    "declines the recommended repair, the applicable diagnostic fee remains payable "
    "and non refundable. This fee covers the time and expertise required for "
    "inspection, testing, and fault diagnosis, regardless of whether the repair proceeds."
)

DEFAULT_SETTINGS = {
    "company_name": "GEO-TECH SYSTEMS LTD.",
    "company_lines": [
        "27 SAMORA MACHEL ROAD",
        "ASYLUM DOWN",
        "P. O. BOX 14727",
        "ACCRA GHANA",
        "TEL : +233-302-245945 / +233-302-226049",
        "MOB : +233-244-314606",
        "FAX : +233-302-236475",
        "E-MAIL : stephen@ghana.com",
    ],
    "brand_label": "SOKKIA",          # big text top-left (leave blank to hide)
    "number_prefix": "GSL",
    "next_wi_number": 4863,
    "levy_label": "NHIL & GETFUND",
    "levy_rate": 5.0,
    "vat_rate": 15.0,
    "accent_color": "#c2188f",
    "logo_file": "",                   # file name inside assets/
    "logo_opacity": 30,                # percent
    "logo_width_percent": 55,          # watermark size as % of page width
    "disclaimer_html": DEFAULT_DISCLAIMER,
}


# --------------------------------------------------------------------------
# SETTINGS + LOGO
# --------------------------------------------------------------------------
def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    saved_settings = storage.read_app_setting("estimate_settings", {})
    if not isinstance(saved_settings, dict):
        raise storage.StorageError("Estimate settings must be a JSON object.")
    settings.update(saved_settings)
    return settings


def save_settings(settings: dict) -> None:
    storage.write_app_setting("estimate_settings", settings)


def save_logo(uploaded_file) -> str:
    """Save an uploaded logo into assets/ and return the stored file name."""
    ext = Path(uploaded_file.name).suffix.lower() or ".png"
    name = f"estimate_logo{ext}"
    data = uploaded_file.getvalue()
    if storage.uses_postgres():
        mime = {
            ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(ext)
        if mime is None:
            raise storage.StorageError("Upload a PNG, JPG, or WebP logo.")
        storage.write_app_asset("estimate_logo", mime, data)
    else:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        (ASSETS_DIR / name).write_bytes(data)
    return name


def logo_data_uri(settings: dict) -> str:
    """Return the logo as a base64 data URI ('' if none)."""
    name = settings.get("logo_file")
    if not name:
        return ""
    if storage.uses_postgres():
        asset = storage.read_app_asset("estimate_logo")
        if asset is None:
            return ""
        mime, data = asset
        return f"data:{mime};base64," + base64.b64encode(data).decode()
    path = ASSETS_DIR / name
    if not path.exists():
        return ""
    mime = {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".webp": "image/webp", ".svg": "image/svg+xml", ".gif": "image/gif",
    }.get(path.suffix.lower(), "image/png")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


# --------------------------------------------------------------------------
# HELPERS
# --------------------------------------------------------------------------
def fmt_money(x: float) -> str:
    return f"{x:,.2f}"


def fmt_date(d: date) -> str:
    """5TH OCTOBER, 2026"""
    if 11 <= d.day % 100 <= 13:
        suffix = "TH"
    else:
        suffix = {1: "ST", 2: "ND", 3: "RD"}.get(d.day % 10, "TH")
    return f"{d.day}{suffix} {d.strftime('%B').upper()}, {d.year}"


def make_estimate_number(settings: dict, d: date) -> str:
    return f"{settings['number_prefix']}/{d:%y%m}/WI {settings['next_wi_number']}"


def clean_rows(df: pd.DataFrame) -> list:
    """Turn the editor dataframe into clean row dicts with computed amounts."""
    rows = []
    if df is None or df.empty:
        return rows
    for _, r in df.iterrows():
        desc = str(r.get("Description") or "").strip()
        if not desc or desc.lower() == "nan":
            continue
        qty = float(pd.to_numeric(r.get("Qty"), errors="coerce") or 0)
        price = float(pd.to_numeric(r.get("Unit Price"), errors="coerce") or 0)
        disc = float(pd.to_numeric(r.get("Discount %"), errors="coerce") or 0)
        amount = round(qty * price * (1 - disc / 100), 2)
        rows.append({"description": desc, "qty": qty, "unit_price": price,
                     "discount": disc, "amount": amount})
    return rows


def calc_totals(rows: list, levy_rate: float, vat_rate: float) -> dict:
    subtotal = round(sum(r["amount"] for r in rows), 2)
    levy = round(subtotal * levy_rate / 100, 2)
    vat = round(subtotal * vat_rate / 100, 2)   # VAT on subtotal, as on the sheet
    return {"subtotal": subtotal, "levy": levy, "vat": vat,
            "total": round(subtotal + levy + vat, 2)}


def _qty_text(q: float) -> str:
    return str(int(q)) if float(q).is_integer() else f"{q:g}"


# --------------------------------------------------------------------------
# PRINTABLE HTML
# --------------------------------------------------------------------------
PAGE_TEMPLATE = Template("""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Estimate $number</title>
<style>
  @page { size: A4; margin: 12mm; }
  * { box-sizing: border-box; }
  body { font-family: Arial, Helvetica, sans-serif; font-size: 12px; color: #111;
         margin: 0; padding: 12px; background: #fff; }
  .toolbar { text-align: right; margin-bottom: 8px; }
  .toolbar button { background: $accent; color: #fff; border: 0; padding: 8px 22px;
         font-size: 14px; border-radius: 4px; cursor: pointer; }
  .watermark { position: fixed; top: 50%; left: 50%; width: $wm_width%;
         transform: translate(-50%, -50%); opacity: $opacity; z-index: 0;
         pointer-events: none; text-align: center; }
  .watermark img { max-width: 100%; max-height: 70vh; }
  .sheet { position: relative; z-index: 1; }
  .head { display: flex; justify-content: space-between; align-items: flex-start; }
  .brand { font-size: 30px; font-weight: bold; letter-spacing: 1px; padding-top: 18px; }
  .company { text-align: left; font-weight: bold; font-size: 12px; line-height: 1.45; }
  .company .name { font-size: 17px; }
  h1 { text-align: center; font-size: 22px; margin: 14px 0 10px; }
  .meta { display: flex; justify-content: space-between; gap: 30px; margin-bottom: 10px; }
  .meta > div { width: 50%; }
  .row { display: flex; border-bottom: 1px solid #555; padding: 3px 0; min-height: 22px; }
  .row .k { width: 95px; font-size: 11px; color: #333; }
  .row .v { font-weight: bold; flex: 1; }
  table.items { width: 100%; border-collapse: collapse; border: 1.5px solid #000; }
  table.items th { background: $accent; color: #fff; padding: 6px 4px; font-size: 11px;
         border: 1px solid #000; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  table.items td { padding: 3px 6px; vertical-align: top; border-left: 1.5px solid #000;
         border-right: 1.5px solid #000; background: transparent; }
  td.num { text-align: right; white-space: nowrap; }
  td.qty { text-align: center; }
  tr.svc td.d { font-weight: bold; text-decoration: underline; text-transform: uppercase; }
  tr.chk td.d { padding-left: 24px; }
  tr.sect td.d { font-weight: bold; text-decoration: underline; padding-top: 10px; }
  tr.fill td { height: 90px; }
  .totals { width: 52%; margin: 8px 0 0 auto; border-collapse: collapse; }
  .totals td { padding: 4px 4px; font-weight: bold; border-bottom: 2px solid #000; }
  .totals td.a { text-align: right; font-weight: normal; }
  .totals tr.grand td { font-size: 14px; }
  .totals tr.grand td.a { font-weight: bold; }
  .disclaimer { border: 1px solid #000; padding: 8px 10px; margin-top: 16px;
         font-size: 11.5px; line-height: 1.4; }
  .disclaimer .t { font-weight: bold; font-size: 12.5px; margin-bottom: 8px; }
  .foot { display: flex; justify-content: space-between; align-items: flex-end;
         margin-top: 14px; font-weight: bold; }
  .sign { text-align: center; min-width: 230px; border-top: 1px dotted #000; padding-top: 3px;
         font-weight: normal; }
  @media print { .no-print { display: none !important; } body { padding: 0; } }
</style></head>
<body>
<div class="toolbar no-print"><button onclick="window.print()">&#128424; Print</button></div>
$watermark
<div class="sheet">
  <div class="head">
    <div class="brand">$brand</div>
    <div class="company"><div class="name">$company_name</div>$company_lines</div>
  </div>
  <h1>ESTIMATE</h1>
  <div class="meta">
    <div>
      <div class="row"><span class="k">To</span><span class="v">$customer</span></div>
      <div class="row"><span class="k">Address</span><span class="v">$address</span></div>
      <div class="row"><span class="k">ATTN</span><span class="v">$attn</span></div>
      <div class="row"><span class="k"></span><span class="v">$phone</span></div>
      <div class="row"><span class="k">Country</span><span class="v">$country</span></div>
    </div>
    <div>
      <div class="row"><span class="k">No.</span><span class="v">$number</span></div>
      <div class="row"><span class="k">Date</span><span class="v">$date</span></div>
      <div class="row"><span class="k">Purchase Order No.</span><span class="v">$po</span></div>
      <div class="row"><span class="k">Job Ref.</span><span class="v">$job_ref</span></div>
    </div>
  </div>

  <table class="items">
    <thead><tr>
      <th style="width:52%">Description of Goods</th><th style="width:7%">Qty</th>
      <th style="width:14%">Unit Price<br>GH&cent;</th><th style="width:11%">DISCOUNT<br>%</th>
      <th style="width:16%">Amount<br>GH&cent;</th>
    </tr></thead>
    <tbody>
      <tr><td colspan="5" style="text-align:center;font-weight:bold;font-size:15px;
          text-decoration:underline;border-bottom:1.5px solid #000;">ESTIMATE</td></tr>
      $service_rows
      $checklist_rows
      <tr class="sect"><td class="d">FAULTY PARTS</td><td></td><td></td><td></td><td></td></tr>
      $faulty_rows
      <tr class="fill"><td></td><td></td><td></td><td></td><td></td></tr>
    </tbody>
  </table>

  <table class="totals">
    <tr><td>SUBTOTAL</td><td class="a">$subtotal</td></tr>
    <tr><td>$levy_label $levy_rate%</td><td class="a">$levy</td></tr>
    <tr><td>VAT $vat_rate%</td><td class="a">$vat</td></tr>
    <tr class="grand"><td>TOTAL COST OF REPAIR</td><td class="a">$total</td></tr>
  </table>

  <div class="disclaimer">
    <div class="t">Important: Service Estimate &amp; Diagnostic Fee Disclaimer</div>
    $disclaimer
  </div>
  <div class="foot"><span>-E.O.E-</span>
    <div class="sign">$prepared_by<br>$prepared_role</div></div>
</div>
</body></html>
""")


def _item_row(r: dict, css: str = "svc") -> str:
    disc = "" if not r["discount"] else f"{r['discount']:g}"
    return (
        f'<tr class="{css}"><td class="d">{html.escape(r["description"])}</td>'
        f'<td class="qty">{_qty_text(r["qty"])}</td>'
        f'<td class="num">{fmt_money(r["unit_price"])}</td>'
        f'<td class="num">{disc}</td>'
        f'<td class="num">{fmt_money(r["amount"])}</td></tr>'
    )


def build_estimate_html(data: dict, services: list, faulty: list, checklist: list,
                        totals: dict, settings: dict) -> str:
    esc = lambda s: html.escape(str(s or ""))
    logo = logo_data_uri(settings)
    watermark = (
        f'<div class="watermark"><img src="{logo}" alt=""></div>' if logo else ""
    )
    company_lines = "".join(f"<div>{esc(l)}</div>" for l in settings["company_lines"])
    checklist_rows = "".join(
        f'<tr class="chk"><td class="d">{esc(c)}</td><td></td><td></td><td></td><td></td></tr>'
        for c in checklist
    )
    return PAGE_TEMPLATE.substitute(
        number=esc(data["number"]), date=esc(data["date_text"]),
        accent=settings["accent_color"],
        wm_width=int(settings["logo_width_percent"]),
        opacity=f"{int(settings['logo_opacity']) / 100:.2f}",
        watermark=watermark,
        brand=esc(settings["brand_label"]),
        company_name=esc(settings["company_name"]), company_lines=company_lines,
        customer=esc(data["customer"]), address=esc(data["address"]),
        attn=esc(data["attn"]), phone=esc(data["phone"]), country=esc(data["country"]),
        po=esc(data["po"]), job_ref=esc(data["job_ref"]),
        service_rows="".join(_item_row(r) for r in services),
        checklist_rows=checklist_rows,
        faulty_rows="".join(_item_row(r, "svc") for r in faulty),
        subtotal=fmt_money(totals["subtotal"]),
        levy_label=esc(settings["levy_label"]), levy_rate=f"{settings['levy_rate']:g}",
        levy=fmt_money(totals["levy"]),
        vat_rate=f"{settings['vat_rate']:g}", vat=fmt_money(totals["vat"]),
        total=fmt_money(totals["total"]),
        disclaimer=settings["disclaimer_html"],
        prepared_by=esc(data["prepared_by"]), prepared_role=esc(data["prepared_role"]),
    )


def html_to_pdf_bytes(page_html: str):
    """Optional: PDF via WeasyPrint. Returns None if it is not installed/working."""
    try:
        from weasyprint import HTML
        return HTML(string=page_html).write_pdf()
    except Exception:
        return None


# --------------------------------------------------------------------------
# SAVING
# --------------------------------------------------------------------------
def save_estimate_record(data: dict, services: list, faulty: list, totals: dict,
                         checklist: list | None = None) -> None:
    record = {
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "number": data["number"], "date": data["date_text"],
        "customer": data["customer"], "attn": data["attn"], "phone": data["phone"],
        "job_ref": data["job_ref"], "prepared_by": data["prepared_by"],
        "subtotal": totals["subtotal"], "levy": totals["levy"],
        "vat": totals["vat"], "total": totals["total"],
        "items_json": json.dumps({"services": services, "faulty": faulty,
                                  "checklist": list(checklist or [])}),
        # kept so the estimate can be printed again from the archive
        "address": data.get("address", ""), "country": data.get("country", ""),
        "po": data.get("po", ""), "prepared_role": data.get("prepared_role", ""),
    }
    storage.append_estimate(record)


def render_estimate_history() -> None:
    """Show saved estimate summaries without exposing the estimate editor."""
    st.subheader("Saved repair estimates")
    try:
        estimates = storage.read_estimates()
    except storage.StorageError as exc:
        st.error(str(exc))
        return
    if estimates.empty:
        st.info("No saved repair estimates.")
        return
    columns = [
        column for column in (
            "number", "date", "customer", "attn", "phone", "job_ref",
            "prepared_by", "total",
        )
        if column in estimates.columns
    ]
    st.dataframe(
        estimates[columns],
        alt="Saved repair estimate summaries",
        hide_index=True,
    )


def estimate_html_from_record(record: dict) -> str:
    """Rebuild a saved estimate's printable page (for the archive)."""
    settings = load_settings()
    try:
        items = json.loads(record.get("items_json") or "{}")
    except (TypeError, ValueError):
        items = {}
    services, faulty = items.get("services", []), items.get("faulty", [])
    checklist = items.get("checklist") or DEFAULT_CHECKLIST

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    totals = {k: num(record.get(k)) for k in ("subtotal", "levy", "vat", "total")}
    data = {k: str(record.get(k, "") or "") for k in (
        "number", "customer", "address", "attn", "phone", "country", "po", "job_ref",
        "prepared_by", "prepared_role")}
    data["date_text"] = str(record.get("date", "") or "")
    return build_estimate_html(data, services, faulty, checklist, totals, settings)


def render_estimate_archive() -> None:
    """Search saved estimates and print one again."""
    import calendar
    try:
        est = storage.read_estimates()
    except storage.StorageError as exc:
        st.error(str(exc))
        return
    if est.empty:
        st.info("No saved repair estimates yet. They appear here once the Workshop saves one.")
        return
    est = est.copy()
    for col in ("saved_at", "number", "date", "customer", "attn", "phone", "job_ref",
                "prepared_by", "total"):
        if col not in est.columns:
            est[col] = ""
    est["saved_at"] = est["saved_at"].astype(str)
    years = sorted({v[:4] for v in est["saved_at"] if v[:4].isdigit()}, reverse=True)
    c1, c2, c3 = st.columns([2.2, 1, 1])
    q = c1.text_input("Search", key="arc_est_q", placeholder="Customer, estimate no. or job ref")
    year = c2.selectbox("Year", ["All"] + years, key="arc_est_year")
    month = c3.selectbox("Month", ["All"] + list(range(1, 13)), key="arc_est_month",
                         format_func=lambda m: m if m == "All" else calendar.month_name[m])
    if year != "All":
        est = est[est["saved_at"].str[:4] == year]
    if month != "All":
        est = est[est["saved_at"].str[5:7] == f"{month:02d}"]
    if q.strip():
        hay = est[["customer", "number", "job_ref", "attn", "phone"]].astype(str).agg(" ".join, axis=1)
        est = est[hay.str.lower().str.contains(q.strip().lower(), regex=False)]
    est = est.sort_values("saved_at", ascending=False)
    if est.empty:
        st.info("Nothing matches these filters.")
        return
    page = est.head(200).reset_index(drop=True)
    st.caption(f"{len(est)} found" + (" — showing the latest 200" if len(est) > 200 else ""))
    view = page[["number", "date", "customer", "attn", "job_ref", "prepared_by", "total"]].rename(columns={
        "number": "Estimate No.", "date": "Date", "customer": "Customer", "attn": "Attention",
        "job_ref": "Job ref", "prepared_by": "Prepared by", "total": "Total (GH¢)"})
    event = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun",
                         selection_mode="single-row", key="arc_est_table")
    rows = event.selection.rows if event and event.selection else []
    if not rows:
        st.caption("Click a row to open the estimate and print it again.")
        return
    record = page.iloc[rows[0]].to_dict()
    page_html = estimate_html_from_record(record)
    safe = str(record.get("number", "estimate")).replace("/", "-").replace(" ", "_")
    with st.container(border=True):
        st.markdown(f"**Estimate {html.escape(str(record.get('number', '')))}** — "
                    f"{html.escape(str(record.get('customer', '')))}")
        st.caption("Use the Print button at the top of the preview, or download it.")
        d1, d2 = st.columns(2)
        d1.download_button("Download as HTML", page_html, file_name=f"estimate_{safe}.html",
                           mime="text/html", key=f"arc_est_html_{safe}")
        pdf = html_to_pdf_bytes(page_html)
        if pdf:
            d2.download_button("Download as PDF", pdf, file_name=f"estimate_{safe}.pdf",
                               mime="application/pdf", key=f"arc_est_pdf_{safe}")
        components.html(page_html, height=1250, scrolling=True)


# --------------------------------------------------------------------------
# STREAMLIT PAGES
# --------------------------------------------------------------------------
def render_estimate_page(prepared_by_default: str = "", prepared_role_default: str = "Service Centre"):
    """The form the workshop staff see."""
    settings = load_settings()
    st.subheader("Repair Estimate")

    c1, c2 = st.columns(2)
    with c1:
        customer = st.text_input("Customer / Company (To)", key="est_customer")
        address = st.text_input("Address", key="est_address")
        attn = st.text_input("Attention (contact person)", key="est_attn")
        phone = st.text_input("Contact phone", key="est_phone")
        country = st.text_input("Country", value="GHANA", key="est_country")
    with c2:
        est_date = st.date_input("Date", value=date.today(), key="est_date")
        number = st.text_input(
            "Estimate No.", value=make_estimate_number(settings, est_date), key="est_number"
        )
        po = st.text_input("Purchase Order No. (optional)", key="est_po")
        job_ref = st.text_input("Job reference (optional)", key="est_jobref")
        prepared_by = st.text_input("Prepared by", value=prepared_by_default, key="est_by")
        prepared_role = st.text_input("Role", value=prepared_role_default, key="est_role")

    cols = {
        "Description": st.column_config.TextColumn("Description", width="large"),
        "Qty": st.column_config.NumberColumn("Qty", min_value=0, step=1, default=1),
        "Unit Price": st.column_config.NumberColumn("Unit Price (GH¢)", min_value=0.0, format="%.2f"),
        "Discount %": st.column_config.NumberColumn("Discount %", min_value=0.0, max_value=100.0, default=0.0),
    }
    blank = pd.DataFrame({"Description": [""], "Qty": [1], "Unit Price": [0.0], "Discount %": [0.0]})

    st.markdown("**Services / items** (add rows with the + at the bottom of the table)")
    services_df = st.data_editor(blank, num_rows="dynamic", column_config=cols,
                                 use_container_width=True, key="est_services")

    checklist_text = st.text_area(
        "Work checklist (one line per item - printed under the items)",
        value="\n".join(DEFAULT_CHECKLIST), height=190, key="est_checklist",
    )

    st.markdown("**Faulty parts** (optional)")
    faulty_df = st.data_editor(blank, num_rows="dynamic", column_config=cols,
                               use_container_width=True, key="est_faulty")

    services = clean_rows(services_df)
    faulty = clean_rows(faulty_df)
    totals = calc_totals(services + faulty, settings["levy_rate"], settings["vat_rate"])

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Subtotal", fmt_money(totals["subtotal"]))
    m2.metric(f"{settings['levy_label']} {settings['levy_rate']:g}%", fmt_money(totals["levy"]))
    m3.metric(f"VAT {settings['vat_rate']:g}%", fmt_money(totals["vat"]))
    m4.metric("Total", fmt_money(totals["total"]))

    if st.button("Save & Preview for Print", type="primary"):
        if not customer.strip():
            st.error("Enter the customer name.")
        elif not services:
            st.error("Add at least one item with a description.")
        else:
            data = {
                "number": number, "date_text": fmt_date(est_date), "customer": customer,
                "address": address, "attn": attn, "phone": phone, "country": country,
                "po": po, "job_ref": job_ref, "prepared_by": prepared_by,
                "prepared_role": prepared_role,
            }
            checklist = [l.strip() for l in checklist_text.splitlines() if l.strip()]
            page_html = build_estimate_html(data, services, faulty, checklist, totals, settings)
            try:
                save_estimate_record(data, services, faulty, totals, checklist)
                # bump the running number only if the auto-number was used
                if number == make_estimate_number(settings, est_date):
                    settings["next_wi_number"] += 1
                    save_settings(settings)
            except PermissionError:
                st.warning("Could not save to estimates.xlsx (is the file open in Excel?). "
                           "The preview below is still ready to print.")
            st.session_state["estimate_html"] = page_html
            st.session_state["estimate_number"] = number

    page_html = st.session_state.get("estimate_html")
    if page_html:
        st.success("Estimate ready. Click the Print button at the top of the preview.")
        components.html(page_html, height=1250, scrolling=True)
        d1, d2 = st.columns(2)
        safe_name = st.session_state["estimate_number"].replace("/", "-").replace(" ", "_")
        d1.download_button("Download as HTML", page_html, file_name=f"estimate_{safe_name}.html",
                           mime="text/html")
        pdf = html_to_pdf_bytes(page_html)
        if pdf:
            d2.download_button("Download as PDF", pdf, file_name=f"estimate_{safe_name}.pdf",
                               mime="application/pdf")


def render_estimate_settings():
    """Admin page: logo upload, opacity, tax rates, company details."""
    settings = load_settings()
    st.subheader("Estimate Sheet Settings")

    up = st.file_uploader("Company logo (PNG / JPG)", type=["png", "jpg", "jpeg", "webp"])
    if up is not None:
        settings["logo_file"] = save_logo(up)
        save_settings(settings)
        st.success("Logo saved.")

    settings["logo_opacity"] = st.slider("Logo opacity (%)", 5, 100, int(settings["logo_opacity"]))
    settings["logo_width_percent"] = st.slider("Logo size (% of page width)", 20, 90,
                                               int(settings["logo_width_percent"]))
    uri = logo_data_uri(settings)
    if uri:
        st.markdown(
            f'<div style="padding:12px;border:1px solid #ccc;text-align:center;background:#fff">'
            f'<img src="{uri}" style="max-height:160px;opacity:{settings["logo_opacity"]/100}"></div>',
            unsafe_allow_html=True,
        )

    st.markdown("**Company details and rates**")
    settings["company_name"] = st.text_input("Company name", settings["company_name"])
    settings["brand_label"] = st.text_input("Brand text (top-left, e.g. SOKKIA)", settings["brand_label"])
    lines = st.text_area("Company address / contact lines (one per line)",
                         "\n".join(settings["company_lines"]), height=170)
    settings["company_lines"] = [l.strip() for l in lines.splitlines() if l.strip()]
    r1, r2, r3 = st.columns(3)
    settings["levy_label"] = r1.text_input("Levy label", settings["levy_label"])
    settings["levy_rate"] = r2.number_input("Levy %", 0.0, 100.0, float(settings["levy_rate"]), 0.5)
    settings["vat_rate"] = r3.number_input("VAT %", 0.0, 100.0, float(settings["vat_rate"]), 0.5)
    n1, n2, n3 = st.columns(3)
    settings["number_prefix"] = n1.text_input("Number prefix", settings["number_prefix"])
    settings["next_wi_number"] = int(n2.number_input("Next WI number", 1, 999999,
                                                     int(settings["next_wi_number"])))
    settings["accent_color"] = n3.color_picker("Header colour", settings["accent_color"])

    if st.button("Save settings", type="primary"):
        save_settings(settings)
        st.success("Settings saved.")


if __name__ == "__main__":      # quick standalone test:  streamlit run estimate.py
    st.set_page_config(page_title="Estimate", layout="wide")
    tab1, tab2 = st.tabs(["Estimate", "Settings"])
    with tab1:
        render_estimate_page()
    with tab2:
        render_estimate_settings()

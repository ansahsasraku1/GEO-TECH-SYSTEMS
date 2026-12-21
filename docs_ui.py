"""Screens for job cards and waybills: create (Reception), print, and the shared archive."""
from __future__ import annotations

import calendar
from datetime import date

import pandas as pd
import streamlit as st

import config
from utils import documents, forms_pdf, storage

ITEMS_KEY = "jc_items"


def _flash(msg: str) -> None:
    st.session_state["_docs_flash"] = msg


def _show_flash() -> None:
    msg = st.session_state.pop("_docs_flash", None)
    if msg:
        st.success(msg)


def _bump(name: str) -> None:
    st.session_state[name] = st.session_state.get(name, 0) + 1


def _preview(pdf: bytes, key: str) -> None:
    if st.toggle("Show preview", key=f"prev_{key}"):
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(pdf)
            for i in range(len(doc)):
                st.image(doc[i].render(scale=1.4).to_pil(), width="stretch")
        except Exception as e:  # preview is a nicety; printing still works
            st.caption(f"Preview unavailable ({e}). Download the PDF to view it.")


def print_panel(kind: str, record: dict, user: dict, key: str) -> None:
    """Download (to print) a job card or waybill, and show a preview."""
    printer = user.get("full_name") or user.get("username", "")
    if kind == "card":
        pdf = forms_pdf.job_card_pdf(record, documents.card_jobs(record["card_id"]), printer)
        name = f"Job card {documents.card_number(record['card_no'])} {record.get('customer_name', '')}"
        table, rid = "job_cards", record["card_id"]
    else:
        pdf = forms_pdf.waybill_pdf(record, printer)
        name = f"Waybill {documents.waybill_number(record['waybill_no'])} {record.get('to_name', '')}"
        table, rid = "waybills", record["waybill_id"]
    safe = "".join(ch for ch in name if ch.isalnum() or ch in " -_").strip()
    st.download_button(
        "Download PDF to print", pdf, file_name=f"{safe}.pdf", mime="application/pdf",
        type="primary", icon=":material/print:", key=f"dl_{key}",
        on_click=documents.mark_printed, args=(table, rid),
        help="Opens the PDF; print it from your PDF viewer (Ctrl+P).",
    )
    _preview(pdf, key)


# ======================= JOB CARD BUILDER (Reception) =======================
def _instrument_options(customer_id: str, instruments: pd.DataFrame, jobs: pd.DataFrame) -> dict:
    mine = instruments[instruments["customer_id"] == customer_id]
    busy = set(jobs[jobs["status"] != config.STATUS_FINISHED]["instrument_id"])
    out = {}
    for _, r in mine.iterrows():
        label = f"{documents.instrument_label(r.to_dict())} · S/N {r['serial_number']}"
        if r["instrument_id"] in busy:
            label += " (already in the workshop)"
        out[r["instrument_id"]] = label
    return out


def _item_summary(item: dict, inst_labels: dict) -> str:
    if item.get("instrument_id"):
        head = inst_labels.get(item["instrument_id"], item["instrument_id"])
    else:
        n = item["new"]
        head = f"{documents.instrument_label(n)} · S/N {n['serial_number']} (new)"
    return f"**{head}** — {', '.join(item['reasons'])}"


def render_job_card_builder(user: dict, customers: pd.DataFrame, instruments: pd.DataFrame,
                            jobs: pd.DataFrame) -> None:
    _show_flash()
    last = st.session_state.get("jc_last")
    if last:
        cards = storage.read_table("job_cards")
        row = cards[cards["card_id"] == last]
        if not row.empty:
            card = row.iloc[0].to_dict()
            with st.container(border=True):
                st.markdown(f"#### Job card No. {documents.card_number(card['card_no'])} saved")
                st.caption("It is in the archive and its instruments are on the Workshop board. "
                           "Print it for the customer to sign. The customer is sent a thank-you "
                           "message automatically.")
                print_panel("card", card, user, f"new_{last}")
                if st.button("Start another job card", icon=":material/add:"):
                    st.session_state.pop("jc_last", None)
                    st.rerun()
            return

    st.subheader("New job card")
    if customers.empty:
        st.info("Register the customer first (Customers).")
        return
    labels = {r["customer_id"]: " · ".join(x for x in (r["name"], r["phone"], r["company"]) if x)
              for _, r in customers.iterrows()}
    cid = st.selectbox("Customer", list(labels), index=None, placeholder="Search for a customer",
                       format_func=labels.get, key="jc_customer")
    if not cid:
        st.caption("Pick the customer to start the card.")
        return
    if st.session_state.get("jc_for") != cid:          # new customer -> fresh card
        st.session_state["jc_for"] = cid
        st.session_state[ITEMS_KEY] = []
        _bump("jc_head")
    cust = customers.set_index("customer_id").loc[cid].to_dict()
    cust["customer_id"] = cid
    items = st.session_state.setdefault(ITEMS_KEY, [])
    h = st.session_state.get("jc_head", 0)

    c1, c2, c3 = st.columns([2, 1.2, 1])
    phone = c1.text_input("Tel", value=cust.get("phone", ""), key=f"jc_phone_{h}")
    contact = c2.text_input("Contact person", key=f"jc_contact_{h}")
    card_date = c3.date_input("Date", value=storage.now().date(), format="DD/MM/YYYY", key=f"jc_date_{h}")
    c1, c2, c3 = st.columns([2, 1.2, 1])
    address = c1.text_input("Address", value=cust.get("address", ""), key=f"jc_addr_{h}")
    order_no = c2.text_input("Order no.", key=f"jc_order_{h}")
    prepared = c3.text_input("Prepared by", value=user.get("full_name", ""), key=f"jc_prep_{h}")

    inst_labels = _instrument_options(cid, instruments, jobs)
    st.markdown(f"##### Instruments on this card ({len(items)})")
    if not items:
        st.caption("Add each instrument the customer brought. They can be different types with different work.")
    for i, item in enumerate(items):
        a, b = st.columns([6, 1], vertical_alignment="center")
        a.markdown(_item_summary(item, inst_labels))
        if b.button("Remove", key=f"jc_rm_{i}", icon=":material/close:"):
            items.pop(i)
            st.rerun()

    _add_instrument_form(cid, inst_labels, items)

    st.divider()
    if st.button("Save job card", type="primary", icon=":material/save:", disabled=not items,
                 help="Saves the card to the archive and sends each instrument to the Workshop."):
        try:
            card = documents.create_job_card(
                cust,
                {"phone": phone.strip(), "address": address.strip(), "contact_person": contact.strip(),
                 "order_no": order_no.strip(), "date": card_date, "prepared_by": prepared.strip()},
                items, user)
        except (ValueError, storage.StorageError) as e:
            st.error(str(e))
            return
        from utils import notify
        notify.thank_you_for_card(card["card_id"])
        st.session_state["jc_last"] = card["card_id"]
        st.session_state[ITEMS_KEY] = []
        st.session_state.pop("jc_for", None)
        st.session_state.pop("jc_customer", None)
        _bump("jc_head")
        st.rerun()


def _add_instrument_form(cid: str, inst_labels: dict, items: list) -> None:
    n = st.session_state.get("jc_item_n", 0)
    with st.container(border=True, key="jc_add"):
        st.markdown("**Add an instrument**")
        choices = ["__new__"] + list(inst_labels)
        pick = st.selectbox(
            "Instrument", choices, key=f"jc_pick_{n}",
            format_func=lambda k: "➕ New instrument (register it now)" if k == "__new__" else inst_labels[k],
            index=1 if inst_labels else 0,
        )
        new = {}
        if pick == "__new__":
            c1, c2 = st.columns(2)
            new["brand"] = c1.text_input("Make / brand *", placeholder="e.g. Topcon, Sokkia, Leica",
                                         key=f"jc_brand_{n}")
            new["model"] = c2.text_input("Model", placeholder="e.g. AT-B4A", key=f"jc_model_{n}")
            itype = c1.selectbox("Instrument type *", config.INSTRUMENT_TYPES, key=f"jc_type_{n}")
            if itype == "Other":
                itype = c1.text_input("Type name *", key=f"jc_type_other_{n}")
            new["instrument_type"] = itype
            new["serial_number"] = c2.text_input("Serial number *", key=f"jc_serial_{n}")

        reasons = st.pills("Work requested *", config.REASON_TYPES, selection_mode="multi",
                           key=f"jc_reasons_{n}")
        accessories = st.pills("Accessories received", config.ACCESSORIES, selection_mode="multi",
                               key=f"jc_acc_{n}")
        c1, c2 = st.columns([1, 3])
        batteries = c1.number_input("No. of batteries", 0, 20, 0, key=f"jc_bat_{n}")
        other_acc = c2.text_input("Other accessories", key=f"jc_otheracc_{n}")
        faults = st.pills("Fault description", config.FAULTS, selection_mode="multi", key=f"jc_faults_{n}")
        fault_notes = st.text_input("Fault — details", key=f"jc_faultnotes_{n}",
                                    placeholder="What the customer says is wrong")

        if st.button("Add to job card", icon=":material/playlist_add:", key=f"jc_addbtn_{n}"):
            err = None
            if not reasons:
                err = "Pick at least one item under Work requested."
            elif pick == "__new__":
                if not new["brand"].strip() or not new["serial_number"].strip() or not str(itype).strip():
                    err = "Make, type and serial number are required for a new instrument."
            elif "(already in the workshop)" in inst_labels[pick]:
                err = "That instrument already has an open job in the Workshop."
            if not err:
                key_id = pick if pick != "__new__" else documents._norm_serial(new["serial_number"])
                for it in items:
                    other = it.get("instrument_id") or documents._norm_serial(it["new"]["serial_number"])
                    if other == key_id:
                        err = "That instrument is already on this card."
            if err:
                st.error(err)
                return
            items.append({
                "instrument_id": "" if pick == "__new__" else pick,
                "new": {k: str(v).strip() for k, v in new.items()} if pick == "__new__" else None,
                "reasons": list(reasons),
                "accessories": list(accessories or []), "batteries": int(batteries),
                "other_accessories": other_acc, "faults": list(faults or []), "fault_notes": fault_notes,
            })
            st.session_state["jc_item_n"] = n + 1
            st.rerun()


# ======================= WAYBILL BUILDER (Reception) =======================
def render_waybill_builder(user: dict, customers: pd.DataFrame) -> None:
    _show_flash()
    last = st.session_state.get("wb_last")
    if last:
        wbs = storage.read_table("waybills")
        row = wbs[wbs["waybill_id"] == last]
        if not row.empty:
            wb = row.iloc[0].to_dict()
            with st.container(border=True):
                st.markdown(f"#### Waybill No. {documents.waybill_number(wb['waybill_no'])} saved")
                st.caption("It is in the archive. Print it for the driver and the receiver to sign.")
                print_panel("waybill", wb, user, f"new_{last}")
                if st.button("Write another waybill", icon=":material/add:"):
                    st.session_state.pop("wb_last", None)
                    st.rerun()
            return

    st.subheader("New waybill")
    n = st.session_state.get("wb_n", 0)
    cards = storage.read_table("job_cards").sort_values("created_at", ascending=False)
    card_labels = {r["card_id"]: f"No. {documents.card_number(r['card_no'])} · {r['customer_name']} · "
                                 f"{r['date']}" for _, r in cards.head(300).iterrows()}
    card_id = st.selectbox("Fill from a job card (optional)", list(card_labels), index=None,
                           format_func=card_labels.get, placeholder="Type a customer name or card number",
                           key=f"wb_card_{n}",
                           help="Fills in the customer and lists the instruments on that card.")
    card = cards[cards["card_id"] == card_id].iloc[0].to_dict() if card_id else {}
    sig = f"{n}_{card_id or 'none'}"

    c1, c2 = st.columns([2, 1])
    to_name = c1.text_input("To *", value=card.get("customer_name", ""), key=f"wb_to_{sig}")
    day = c2.date_input("Date", value=storage.now().date(), format="DD/MM/YYYY", key=f"wb_date_{sig}")
    address = c1.text_input("Address", value=card.get("address", ""), key=f"wb_addr_{sig}")
    lpo = c2.text_input("L.P.O. No.", value=card.get("order_no", ""), key=f"wb_lpo_{sig}")
    c1, c2, c3 = st.columns(3)
    driver = c1.text_input("Driver's name", key=f"wb_driver_{sig}")
    vehicle = c2.text_input("Vehicle No.", key=f"wb_vehicle_{sig}")
    dispatched = c3.text_input("Dispatched by", value=user.get("full_name", ""), key=f"wb_disp_{sig}")

    start = documents.items_from_card(card_id) if card_id else []
    start += [{"description": "", "qty_ordered": "", "qty_supplied": "", "back_order": ""}] * (
        max(3, len(start) + 1) - len(start))
    st.markdown("**Description of goods**")
    edited = st.data_editor(
        pd.DataFrame(start), num_rows="dynamic", hide_index=True, width="stretch", key=f"wb_items_{sig}",
        column_config={
            "description": st.column_config.TextColumn("Description of goods", width="large"),
            "qty_ordered": st.column_config.TextColumn("Qty. ordered", width="small"),
            "qty_supplied": st.column_config.TextColumn("Qty. supplied", width="small"),
            "back_order": st.column_config.TextColumn("Back order", width="small"),
        },
    )
    if st.button("Save waybill", type="primary", icon=":material/save:"):
        try:
            wb = documents.create_waybill(
                {"date": day, "to_name": to_name, "address": address, "driver_name": driver,
                 "lpo_no": lpo, "vehicle_no": vehicle, "dispatched_by": dispatched,
                 "card_id": card_id or "", "customer_id": card.get("customer_id", "")},
                edited.fillna("").to_dict("records"), user)
        except (ValueError, storage.StorageError) as e:
            st.error(str(e))
            return
        if card_id:                 # instruments leaving on a waybill have been handed over
            documents.mark_card_collected(card_id, user)
        st.session_state["wb_last"] = wb["waybill_id"]
        _bump("wb_n")
        st.rerun()


# ======================= ARCHIVE (Reception, Workshop, Manager) =======================
def _period_filters(prefix: str, dates: pd.Series, with_type: bool = False):
    years = sorted({str(d)[:4] for d in dates if str(d)[:4].isdigit()}, reverse=True)
    cols = st.columns([2.2, 0.9, 1, 1.3] if with_type else [2.2, 1, 1])
    search = cols[0].text_input("Search", key=f"{prefix}_q", placeholder="Customer name, serial or number")
    year = cols[1].selectbox("Year", ["All"] + years, key=f"{prefix}_year")
    month = cols[2].selectbox("Month", ["All"] + list(range(1, 13)), key=f"{prefix}_month",
                              format_func=lambda m: m if m == "All" else calendar.month_name[m])
    itype = "All"
    if with_type:
        itype = cols[3].selectbox("Instrument type", ["All"] + config.INSTRUMENT_TYPES[:-1],
                                  key=f"{prefix}_type")
    return (search, (None if year == "All" else year), (None if month == "All" else month),
            "" if itype == "All" else itype)


def _pick_and_print(df: pd.DataFrame, kind: str, user: dict, key: str, label) -> None:
    if df.empty:
        st.info("Nothing matches these filters.")
        return
    page = df.head(200)
    st.caption(f"{len(df)} found" + (" — showing the latest 200" if len(df) > 200 else ""))
    event = st.dataframe(
        page[list(label["cols"])].rename(columns=label["cols"]), hide_index=True, width="stretch",
        on_select="rerun", selection_mode="single-row", key=f"{key}_table",
    )
    rows = event.selection.rows if event and event.selection else []
    if not rows:
        st.caption("Click a row to open it and print it again.")
        return
    record = page.iloc[rows[0]].to_dict()
    with st.container(border=True):
        st.markdown(label["title"](record))
        if kind == "card":
            items = documents.card_jobs(record["card_id"])
            st.dataframe(pd.DataFrame([{
                "Job": j["job_id"], "Instrument": documents.instrument_label(j),
                "Serial": j["serial_number"], "Work requested": j["reason_type"],
                "Status": j["status"], "Next service": j.get("next_service_date", ""),
            } for j in items]), hide_index=True, width="stretch")
        else:
            st.dataframe(pd.DataFrame(documents.waybill_items(record)).rename(columns={
                "description": "Description", "qty_ordered": "Ordered", "qty_supplied": "Supplied",
                "back_order": "Back order"}), hide_index=True, width="stretch")
        print_panel(kind, record, user, f"{key}_{record.get('card_id') or record.get('waybill_id')}")


def render_archive(user: dict) -> None:
    st.subheader("Archive")
    card_tab, wb_tab, est_tab = st.tabs(["Job cards", "Waybills", "Repair estimates"])
    with est_tab:
        from estimate import render_estimate_archive
        render_estimate_archive()
    with card_tab:
        all_cards = storage.read_table("job_cards")
        search, year, month, itype = _period_filters("arc_jc", all_cards["date"], with_type=True)
        df = documents.job_card_archive(search, year, month, itype)
        if not df.empty:
            df = df.assign(no=df["card_no"].map(documents.card_number),
                           printed=df["printed_at"].map(lambda v: "Yes" if v else "Not yet"))
        _pick_and_print(df, "card", user, "arc_jc", {
            "cols": {"no": "No.", "date": "Date", "customer_name": "Customer", "contact_person": "Contact",
                     "instrument_types": "Instruments", "serials": "Serial numbers",
                     "prepared_by": "Prepared by", "printed": "Printed"},
            "title": lambda r: f"**Job card No. {documents.card_number(r['card_no'])}** — "
                               f"{r['customer_name']} · {r['date']}",
        })
    with wb_tab:
        all_wb = storage.read_table("waybills")
        search, year, month, _ = _period_filters("arc_wb", all_wb["date"])
        df = documents.waybill_archive(search, year, month)
        if not df.empty:
            df = df.assign(no=df["waybill_no"].map(documents.waybill_number),
                           printed=df["printed_at"].map(lambda v: "Yes" if v else "Not yet"))
        _pick_and_print(df, "waybill", user, "arc_wb", {
            "cols": {"no": "No.", "date": "Date", "to_name": "To", "address": "Address", "goods": "Goods",
                     "dispatched_by": "Dispatched by", "printed": "Printed"},
            "title": lambda r: f"**Waybill No. {documents.waybill_number(r['waybill_no'])}** — "
                               f"{r['to_name']} · {r['date']}",
        })

"""Job cards (Repairs Service Form) and waybills: creating, numbering and finding them.

A job card is one customer visit. Each instrument on it becomes its own row in the
``jobs`` table (with the card's ``card_id``), so the Workshop still handles every
instrument as a separate job. Checklist details are stored as small JSON documents.
"""
from __future__ import annotations

import json
from datetime import date

import pandas as pd

import config
from utils import activity, storage


# ---------- helpers ----------
def _norm_serial(value: str) -> str:
    return "".join(str(value or "").split()).upper()


def _next_number(table: str, column: str, first: int) -> int:
    df = storage.read_table(table)
    numbers = pd.to_numeric(df[column], errors="coerce").dropna() if not df.empty else pd.Series([], dtype=float)
    return max(int(numbers.max()) + 1 if not numbers.empty else first, first)


def card_number(value) -> str:
    try:
        return f"{int(float(value)):06d}"
    except (TypeError, ValueError):
        return str(value or "")


def waybill_number(value) -> str:
    try:
        return f"{int(float(value)):07d}"
    except (TypeError, ValueError):
        return str(value or "")


def load_json(text, default):
    try:
        value = json.loads(text) if text else default
        return value if isinstance(value, type(default)) else default
    except (TypeError, ValueError):
        return default


def accessories_text(job: dict) -> str:
    acc = load_json(job.get("accessories", ""), {})
    parts = list(acc.get("items", []))
    if acc.get("batteries"):
        parts.append(f"Batteries: {acc['batteries']}")
    if acc.get("other"):
        parts.append(acc["other"])
    return ", ".join(parts)


def faults_text(job: dict) -> str:
    f = load_json(job.get("faults", ""), {})
    parts = list(f.get("items", []))
    if f.get("notes"):
        parts.append(f["notes"])
    return "; ".join(parts)


def instrument_label(inst: dict) -> str:
    """'Topcon AT-B4A Auto Level' (whatever parts are known)."""
    parts = [str(inst.get(k, "") or "").strip() for k in ("brand", "model", "instrument_type")]
    return " ".join(p for p in parts if p) or "Instrument"


# ---------- job cards ----------
def create_job_card(customer: dict, header: dict, items: list, user: dict) -> dict:
    """Save a job card and one workshop job per instrument. Returns the card row.

    header: phone, address, contact_person, order_no, date (date), prepared_by
    items:  [{instrument_id | new: {brand, model, instrument_type, serial_number},
              accessories: [..], batteries: int, other_accessories: str,
              faults: [..], fault_notes: str, reasons: [..], work_notes: str}]
    """
    if not items:
        raise ValueError("Add at least one instrument to the job card.")
    instruments = storage.read_table("instruments")
    jobs = storage.read_table("jobs")
    open_jobs = jobs[jobs["status"] != config.STATUS_FINISHED]

    resolved, seen = [], set()
    for n, item in enumerate(items, start=1):
        if not item.get("reasons"):
            raise ValueError(f"Instrument {n}: tick at least one item under work requested.")
        if item.get("instrument_id"):
            match = instruments[instruments["instrument_id"] == item["instrument_id"]]
            if match.empty:
                raise ValueError(f"Instrument {n} no longer exists.")
            inst = match.iloc[0].to_dict()
        else:
            new = item.get("new") or {}
            serial = (new.get("serial_number") or "").strip()
            if not serial or not (new.get("instrument_type") or "").strip():
                raise ValueError(f"Instrument {n}: serial number and type are required.")
            dup = instruments[instruments["serial_number"].map(_norm_serial) == _norm_serial(serial)]
            if not dup.empty and dup.iloc[0]["customer_id"] != customer["customer_id"]:
                raise ValueError(f"Serial number {serial} is registered to another customer.")
            inst = dup.iloc[0].to_dict() if not dup.empty else {"new": new}
        serial_key = _norm_serial(inst.get("serial_number") or (inst.get("new") or {}).get("serial_number"))
        if serial_key in seen:
            raise ValueError(f"Instrument {n} is already on this job card.")
        seen.add(serial_key)
        if inst.get("instrument_id"):
            busy = open_jobs[open_jobs["instrument_id"] == inst["instrument_id"]]
            if not busy.empty:
                raise ValueError(
                    f"{inst['serial_number']} already has an open job ({busy.iloc[0]['job_id']}, "
                    f"{busy.iloc[0]['status']})."
                )
        resolved.append((item, inst))

    stamp = storage.now_str()
    card_date = header.get("date") or storage.now().date()
    with activity.acting_as(user):
        # Keep the customer's address for next time.
        if header.get("address") and header["address"] != customer.get("address", ""):
            storage.update_row("customers", customer["customer_id"], {"address": header["address"]})
        card = storage.append_row("job_cards", {
            "card_no": _next_number("job_cards", "card_no", config.JOB_CARD_FIRST_NUMBER),
            "date": card_date.isoformat() if isinstance(card_date, date) else str(card_date),
            "customer_id": customer["customer_id"],
            "customer_name": customer.get("name", ""),
            "phone": header.get("phone", "") or customer.get("phone", ""),
            "address": header.get("address", ""),
            "contact_person": header.get("contact_person", ""),
            "order_no": header.get("order_no", ""),
            "prepared_by": header.get("prepared_by", "") or user.get("full_name", ""),
            "created_at": stamp,
            "created_by": user.get("username", ""),
        })
        for item, inst in resolved:
            if not inst.get("instrument_id"):
                new = inst["new"]
                inst = storage.append_row("instruments", {
                    "customer_id": customer["customer_id"],
                    "serial_number": new["serial_number"].strip(),
                    "instrument_type": new["instrument_type"].strip(),
                    "brand": (new.get("brand") or "").strip(),
                    "model": (new.get("model") or "").strip(),
                })
            storage.append_job_with_status(
                {
                    "customer_id": customer["customer_id"],
                    "instrument_id": inst["instrument_id"],
                    "serial_number": inst["serial_number"],
                    "reason_type": ", ".join(item["reasons"]),
                    "description": (item.get("work_notes") or "").strip(),
                    "status": config.STATUS_AWAITING,
                    "logged_by": user.get("username", ""),
                    "logged_at": stamp,
                    "card_id": card["card_id"],
                    "accessories": json.dumps({
                        "items": list(item.get("accessories") or []),
                        "batteries": int(item.get("batteries") or 0),
                        "other": (item.get("other_accessories") or "").strip(),
                    }),
                    "faults": json.dumps({
                        "items": list(item.get("faults") or []),
                        "notes": (item.get("fault_notes") or "").strip(),
                    }),
                },
                {
                    "serial_number": inst["serial_number"],
                    "old_status": "",
                    "new_status": config.STATUS_AWAITING,
                    "changed_by": user.get("username", ""),
                    "changed_at": stamp,
                },
            )
    return card


def card_jobs(card_id: str) -> list:
    """The instruments on a job card, each with its instrument details merged in."""
    jobs = storage.read_table("jobs")
    instruments = storage.read_table("instruments").set_index("instrument_id").to_dict("index")
    rows = jobs[jobs["card_id"] == card_id].sort_values("job_id").to_dict("records")
    for r in rows:
        inst = instruments.get(r["instrument_id"], {})
        r["brand"] = inst.get("brand", "")
        r["model"] = inst.get("model", "")
        r["instrument_type"] = inst.get("instrument_type", "")
    return rows


def mark_collected(job_id: str, user: dict) -> None:
    with activity.acting_as(user):
        storage.update_row("jobs", job_id, {"collected_at": storage.now_str(),
                                             "collected_by": user.get("username", "")})


def mark_card_collected(card_id: str, user: dict) -> int:
    """Finished instruments on this card that are going back to the customer."""
    jobs = storage.read_table("jobs")
    ready = jobs[(jobs["card_id"] == card_id) & (jobs["status"] == config.STATUS_FINISHED)
                 & (jobs["collected_at"] == "")]
    for jid in ready["job_id"]:
        mark_collected(jid, user)
    return len(ready)


def mark_printed(table: str, record_id: str) -> None:
    try:
        storage.update_row(table, record_id, {"printed_at": storage.now_str()})
    except storage.StorageError:
        pass


def job_card_archive(search: str = "", year=None, month=None, instrument_type: str = "") -> pd.DataFrame:
    cards = storage.read_table("job_cards")
    if cards.empty:
        return cards
    jobs = storage.read_table("jobs")
    instruments = storage.read_table("instruments").set_index("instrument_id")
    types = jobs.assign(_type=jobs["instrument_id"].map(instruments["instrument_type"]).fillna(""))
    per_card = types.groupby("card_id")["_type"].apply(lambda s: ", ".join(sorted(set(x for x in s if x))))
    serials = jobs.groupby("card_id")["serial_number"].apply(lambda s: ", ".join(s))
    cards = cards.copy()
    cards["instrument_types"] = cards["card_id"].map(per_card).fillna("")
    cards["serials"] = cards["card_id"].map(serials).fillna("")
    return _filter(cards, search, year, month, ["customer_name", "contact_person", "serials", "card_no"],
                   instrument_type and ("instrument_types", instrument_type))


# ---------- waybills ----------
def create_waybill(header: dict, items: list, user: dict) -> dict:
    """header: date, to_name, address, driver_name, lpo_no, vehicle_no, dispatched_by,
    card_id, customer_id.  items: [{description, qty_ordered, qty_supplied, back_order}]"""
    to_name = (header.get("to_name") or "").strip()
    if not to_name:
        raise ValueError("Fill in who the goods are going to.")
    clean = []
    for it in items:
        desc = str(it.get("description") or "").strip()
        if not desc:
            continue
        clean.append({
            "description": desc,
            "qty_ordered": str(it.get("qty_ordered") or "").strip(),
            "qty_supplied": str(it.get("qty_supplied") or "").strip(),
            "back_order": str(it.get("back_order") or "").strip(),
        })
    if not clean:
        raise ValueError("Add at least one item to the waybill.")
    day = header.get("date") or storage.now().date()
    with activity.acting_as(user):
        return storage.append_row("waybills", {
            "waybill_no": _next_number("waybills", "waybill_no", config.WAYBILL_FIRST_NUMBER),
            "date": day.isoformat() if isinstance(day, date) else str(day),
            "card_id": header.get("card_id", ""),
            "customer_id": header.get("customer_id", ""),
            "to_name": to_name,
            "address": (header.get("address") or "").strip(),
            "driver_name": (header.get("driver_name") or "").strip(),
            "lpo_no": (header.get("lpo_no") or "").strip(),
            "vehicle_no": (header.get("vehicle_no") or "").strip(),
            "items": json.dumps(clean),
            "dispatched_by": (header.get("dispatched_by") or user.get("full_name", "")).strip(),
            "created_at": storage.now_str(),
            "created_by": user.get("username", ""),
        })


def waybill_items(waybill: dict) -> list:
    return load_json(waybill.get("items", ""), [])


def items_from_card(card_id: str) -> list:
    """Waybill lines for the instruments on a job card."""
    out = []
    for j in card_jobs(card_id):
        out.append({
            "description": f"{instrument_label(j)} S/N {j['serial_number']}",
            "qty_ordered": "1", "qty_supplied": "1", "back_order": "",
        })
    return out


def waybill_archive(search: str = "", year=None, month=None) -> pd.DataFrame:
    wb = storage.read_table("waybills")
    if wb.empty:
        return wb
    wb = wb.copy()
    wb["goods"] = wb["items"].map(lambda t: "; ".join(i.get("description", "") for i in load_json(t, [])))
    return _filter(wb, search, year, month, ["to_name", "address", "goods", "waybill_no", "driver_name"])


def _filter(df, search, year, month, search_cols, contains=None) -> pd.DataFrame:
    if year:
        df = df[df["date"].astype(str).str[:4] == str(year)]
    if month:
        df = df[df["date"].astype(str).str[5:7] == f"{int(month):02d}"]
    if search and search.strip():
        needle = search.strip().lower()
        hay = df[search_cols].astype(str).agg(" ".join, axis=1).str.lower()
        df = df[hay.str.contains(needle, regex=False)]
    if contains:
        col, value = contains
        df = df[df[col].str.contains(value, case=False, regex=False)]
    return df.sort_values(["date", "created_at"], ascending=False)

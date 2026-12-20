"""
reminders.py - Service-due tracking + Email (Gmail) + SMS (Wigal FROG)

Pages you can drop into your dashboards:
    from reminders import (render_due_reminders_page,   # Reception: list + Send Email / Send SMS buttons
                           render_due_overview,          # Workshop / Manager: read-only "due for service" list
                           render_set_next_due,          # Workshop: lock in the next due date after servicing
                           render_send_sms_page,         # Anyone allowed: free-text SMS to a customer
                           render_global_reminder_status) # Shared notification/appointment overview

Needs: streamlit, pandas, openpyxl, requests
Email/SMS credentials go in Streamlit secrets; see the example at the bottom.
"""

import json
import re
import smtplib
from datetime import datetime
from email.message import EmailMessage

import pandas as pd
import requests
import streamlit as st

import config
from utils import storage

# ==========================================================================
# 1. CONFIG
# ==========================================================================
LOG_COLUMNS = ["sent_at", "channel", "serial", "customer", "company", "instrument",
               "recipient", "message", "sent_by", "status"]

# The app keeps customer and instrument details in separate CSV tables.
COLS = {
    "job": "job_id",
    "customer": "_customer",
    "company": "_company",
    "contact": "_phone",
    "email": "_email",
    "brand": "_brand",
    "model": "_model",
    "serial": "serial_number",
    "instrument": "_instrument",
    "serviced": "finished_at",
    "interval": "service_interval_months",
    "next_due": "next_service_date",
    "state": "status",
}

DUE_SOON_DAYS = 14                      # how far ahead a reminder list looks
COMPANY_NAME = "Geo-Tech Systems Ltd."
COMPANY_PHONE = "+233-244-314606"
COMPANY_EMAIL = "stephen@ghana.com"     # shown at the bottom of reminder emails

# --- FROG (Wigal) SMS. CONFIRM the endpoint path and header names in your FROG API docs ---
FROG_SEND_ENDPOINT = "/api/v3/sms/send"
FROG_HEADER_USERNAME = "USERNAME"
FROG_HEADER_APIKEY = "API-KEY"


# ==========================================================================
# 2. DATA HELPERS
# ==========================================================================
def _clean_text(v) -> str:
    return "" if pd.isna(v) else str(v).strip()


def load_jobs() -> pd.DataFrame:
    """Load app jobs with their customer and instrument details."""
    jobs = storage.read_table("jobs")
    customers = storage.read_table("customers").rename(columns={
        "name": COLS["customer"], "phone": COLS["contact"], "email": COLS["email"],
        "company": COLS["company"],
    })
    instruments = storage.read_table("instruments").rename(columns={
        "instrument_type": COLS["instrument"],
    })
    return (
        jobs        .merge(customers[["customer_id", COLS["customer"], COLS["company"],
                          COLS["contact"], COLS["email"]]],
                   on="customer_id", how="left")
        .merge(instruments[["instrument_id", COLS["instrument"]]],
               on="instrument_id", how="left")
    )


def latest_instruments(df: pd.DataFrame) -> pd.DataFrame:
    """One row per serial number: the record with the latest next-due date."""
    c = COLS
    if df.empty or c["serial"] not in df.columns or c["next_due"] not in df.columns:
        return pd.DataFrame()
    d = df.copy()
    d["_due"] = pd.to_datetime(d[c["next_due"]], errors="coerce")
    serials = d[c["serial"]].fillna("").astype(str).str.strip()
    d = d[d["_due"].notna() & serials.ne("")]
    d = d.sort_values("_due").drop_duplicates(c["serial"], keep="last")
    today = pd.Timestamp(storage.now().date())
    d["_days_left"] = (d["_due"].dt.normalize() - today).dt.days
    return d


def due_list(days_ahead: int = DUE_SOON_DAYS) -> pd.DataFrame:
    d = latest_instruments(load_jobs())
    if d.empty:
        return d
    return d[d["_days_left"] <= days_ahead].sort_values("_days_left")


def normalize_gh_phone(text) -> str:
    """Return a local Ghana number like 0556083768, or '' if none found."""
    cleaned = re.sub(r"[\s\-()]", "", _clean_text(text))
    m = re.search(r"(?:\+?233|0)(\d{9})", cleaned)
    return "0" + m.group(1) if m else ""


def get_email(row) -> str:
    c = COLS
    for key in (c["email"], c["contact"]):
        v = _clean_text(row.get(key, ""))
        m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", v)
        if m:
            return m.group(0)
    return ""


def when_text(days_left: int) -> str:
    if days_left < 0:
        n = abs(days_left)
        return f"{n} day{'s' if n != 1 else ''} ago (overdue)"
    if days_left == 0:
        return "today"
    if days_left == 1:
        return "tomorrow"
    return f"in {days_left} days"


# ==========================================================================
# 3. LOG  (who sent what, to whom, when)
# ==========================================================================
def log_send(channel, row, recipient, message, sent_by, status) -> None:
    c = COLS
    record = {
        "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "channel": channel,
        "serial": _clean_text(row.get(c["serial"], "")) if row is not None else "",
        "customer": _clean_text(row.get(c["customer"], "")) if row is not None else "",
        "company": _clean_text(row.get(c["company"], "")) if row is not None else "",
        "instrument": _clean_text(row.get(c["instrument"], "")) if row is not None else "",
        "recipient": recipient, "message": message, "sent_by": sent_by, "status": status,
    }
    try:
        storage.append_reminder_log(record, LOG_COLUMNS)
    except storage.StorageError as exc:
        st.warning(f"Could not save reminder history: {exc}")


def read_reminder_log() -> pd.DataFrame:
    """Read the reminder history, including the earlier workbook with a .csv suffix."""
    return storage.read_reminder_logs(LOG_COLUMNS)


def last_reminder(serial: str) -> str:
    log = read_reminder_log()
    if log.empty:
        return ""
    log = log[(log["serial"].astype(str) == str(serial)) & (log["status"] == "sent")]
    if log.empty:
        return ""
    r = log.iloc[-1]
    return f"{str(r['sent_at'])[:10]} by {r['channel']}"


def _reminder_status_data(log: pd.DataFrame, jobs: pd.DataFrame,
                          visits: pd.DataFrame) -> pd.DataFrame:
    """Enrich notification history with company details and confirmed visit dates."""
    details = jobs.drop_duplicates("serial_number", keep="last").set_index("serial_number")
    visit_dates = visits.set_index("serial_number")["expected_date"].to_dict()
    rows = log.copy()

    def details_for(serial, field):
        serial = _clean_text(serial)
        if serial and serial in details.index:
            return _clean_text(details.loc[serial].get(field, ""))
        return ""

    rows["Company"] = rows.apply(
        lambda r: _clean_text(r.get("company", ""))
        or details_for(r.get("serial", ""), COLS["company"])
        or _clean_text(r.get("customer", ""))
        or _clean_text(r.get("recipient", "")),
        axis=1,
    )
    rows["Customer"] = rows.apply(
        lambda r: _clean_text(r.get("customer", ""))
        or details_for(r.get("serial", ""), COLS["customer"]),
        axis=1,
    )
    rows["Instrument"] = rows.apply(
        lambda r: _clean_text(r.get("instrument", ""))
        or details_for(r.get("serial", ""), COLS["instrument"]),
        axis=1,
    )
    rows["Expected visit"] = rows["serial"].map(visit_dates).fillna("")
    rows["Notified / attempted"] = rows["sent_at"]
    rows["Channel"] = rows["channel"]
    rows["Status"] = rows["status"]
    rows["Recipient"] = rows["recipient"]
    rows["Sent by"] = rows["sent_by"]
    rows["Message"] = rows["message"]
    return rows.sort_values("sent_at", ascending=False, kind="stable")


def _may_message_customers() -> bool:
    user = st.session_state.get("user") or {}
    return config.can_message_customers(user.get("role", ""))


def render_global_reminder_status(user) -> None:
    """Show collapsible reminder history and expected visits on staff pages."""
    is_open_key = "global_reminder_status_open"
    is_open = st.session_state.get(is_open_key, False)
    button_label = (
        "Hide customer reminders and expected visits"
        if is_open else "Customer reminders and expected visits"
    )
    if st.button(button_label, key="global_reminder_status_toggle", type="secondary"):
        is_open = not is_open
        st.session_state[is_open_key] = is_open
    if not is_open:
        return

    try:
        log = read_reminder_log()
        jobs = load_jobs()
        visits = storage.read_table("expected_visits")
    except (storage.StorageError, ImportError, OSError, ValueError) as e:
        st.error(f"Could not load reminder status: {e}")
        return

    status = _reminder_status_data(log, jobs, visits)
    flash = st.session_state.pop("expected_visit_flash", None)
    if flash:
        st.success(flash)
    if status.empty:
        st.info("No customer reminders have been logged yet.")
    else:
        display_columns = [
            "Company", "Customer", "Instrument", "Notified / attempted", "Channel",
            "Status", "Expected visit",
        ]
        st.dataframe(status[display_columns].head(100), width="stretch", hide_index=True)
        if len(status) > 100:
            st.caption("Showing the 100 most recent entries. The download includes the full history.")

    roles_with_actions = {
        config.ROLE_RECEPTIONIST, config.ROLE_MANAGER, config.ROLE_ADMIN,
    }
    if user.get("role") not in roles_with_actions:
        return

    sendable = status[
        (status["status"].astype(str).str.lower() == "sent")
        & status["serial"].astype(str).str.strip().ne("")
    ] if not status.empty else pd.DataFrame()
    if not sendable.empty:
        serial_labels = {}
        for _, row in sendable.drop_duplicates("serial").iterrows():
            serial = _clean_text(row["serial"])
            serial_labels[serial] = " · ".join(
                part for part in (
                    row["Company"], row["Customer"], row["Instrument"],
                    f"notified {str(row['Notified / attempted'])[:16]}",
                ) if part
            )
        serials = list(serial_labels)
        selected = st.selectbox(
            "Instrument (set after customer confirms)", serials,
            format_func=lambda serial: serial_labels[serial],
            key="global_expected_visit_serial",
        )
        current_date = visits.loc[
            visits["serial_number"] == selected, "expected_date"
        ]
        default_date = storage.now().date()
        if not current_date.empty and current_date.iloc[-1]:
            parsed_date = pd.to_datetime(current_date.iloc[-1], errors="coerce")
            if not pd.isna(parsed_date):
                default_date = parsed_date.date()
        expected_date = st.date_input(
            "Expected visit date", value=default_date,
            key=f"global_expected_visit_date_{selected}",
        )
        if st.button("Save expected visit", key="global_save_expected_visit"):
            instrument = details_for_serial(jobs, selected, COLS["instrument"]) or "instrument"
            visit_row = {
                "serial_number": selected,
                "customer_id": details_for_serial(jobs, selected, "customer_id"),
                "expected_date": expected_date.isoformat(),
                "updated_by": user.get("full_name", user.get("username", "")),
                "updated_at": storage.now_str(),
            }
            try:
                storage.upsert_expected_visit(visit_row)
            except storage.StorageError as e:
                st.error(f"Could not save the expected visit: {e}")
                return
            st.session_state["expected_visit_flash"] = (
                f"Expected visit saved for {instrument} on {expected_date:%d %b %Y}."
            )
            st.rerun()

        if st.button("Clear expected visit", key="global_clear_expected_visit"):
            if storage.update_row("expected_visits", selected, {
                "expected_date": "",
                "updated_by": user.get("full_name", user.get("username", "")),
                "updated_at": storage.now_str(),
            }):
                instrument = details_for_serial(jobs, selected, COLS["instrument"]) or "instrument"
                st.session_state["expected_visit_flash"] = f"Expected visit cleared for {instrument}."
                st.rerun()
            else:
                st.info("There is no expected visit date saved for this instrument.")

    if user.get("role") in {config.ROLE_RECEPTIONIST, config.ROLE_MANAGER, config.ROLE_ADMIN}:
        export = status[[
            "Company", "Customer", "Instrument", "Notified / attempted", "Channel",
            "Status", "Recipient", "Sent by", "Expected visit", "Message",
        ]] if not status.empty else pd.DataFrame(columns=[
            "Company", "Customer", "Instrument", "Notified / attempted", "Channel",
            "Status", "Recipient", "Sent by", "Expected visit", "Message",
        ])
        from utils import pdf_reports, report_ui

        def _build_reminder_pdf(opacity, printed_at):
            rows = export.fillna("").astype(str).values.tolist()
            sent = int(export["Status"].astype(str).str.lower().str.contains("sent").sum()) if not export.empty else 0
            return pdf_reports.build_pdf(
                title="Customer Reminder Log", period=f"As of {storage.now():%d %b %Y}",
                printed_by=report_ui.printed_by(), printed_at=printed_at, opacity=opacity,
                kpis=[("Entries", len(export)), ("Sent", sent),
                      ("Customers", export["Customer"].nunique() if not export.empty else 0)],
                sections=[{"heading": "", "columns": list(export.columns), "rows": rows,
                           "widths": [1.3, 1.3, 1.2, 1.2, 0.8, 0.8, 1.3, 1.1, 1.0, 2.6]}],
            )

        report_ui.render_pdf_panel(
            "reminder_log", "Customer reminder log", _build_reminder_pdf,
            file_stem="reminder_log", signature=str(len(export)),
        )


def details_for_serial(jobs: pd.DataFrame, serial: str, column: str) -> str:
    matches = jobs[jobs["serial_number"].astype(str) == str(serial)]
    return _clean_text(matches.iloc[-1].get(column, "")) if not matches.empty else ""


# ==========================================================================
# 4. SENDING - EMAIL (Gmail) and SMS (FROG)
# ==========================================================================
def send_email(to_addr: str, subject: str, body: str):
    """Gmail SMTP with an App Password. Returns (ok, message)."""
    try:
        cfg = st.secrets["email"]
    except Exception:
        return False, "Email is not configured: add [email] to .streamlit/secrets.toml"
    msg = EmailMessage()
    msg["From"] = f"{cfg.get('from_name', COMPANY_NAME)} <{cfg['username']}>"
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(cfg.get("host", "smtp.gmail.com"), int(cfg.get("port", 465)), timeout=30) as s:
            s.login(cfg["username"], cfg["app_password"])
            s.send_message(msg)
        return True, "Email sent."
    except Exception as e:
        return False, f"Email failed: {e}"


def send_sms_many(pairs: list) -> tuple[bool, str]:
    """Send several SMS in one request: pairs = [(phone_local, message), ...].
    Returns (ok, message). Works outside a page run (e.g. in a background thread)."""
    pairs = [(p, m) for p, m in pairs if re.fullmatch(r"0\d{9}", p or "") and m]
    if not pairs:
        return False, "No valid phone numbers."
    try:
        cfg = st.secrets["sms"]
    except Exception:
        return False, "SMS is not configured: add [sms] to .streamlit/secrets.toml"
    url = cfg.get("base_url", "https://frogapi.wigal.com.gh").rstrip("/") + FROG_SEND_ENDPOINT
    headers = {
        FROG_HEADER_USERNAME: cfg["username"],
        FROG_HEADER_APIKEY: cfg["api_key"],
        "Content-Type": "application/json",
    }
    stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    results = []
    for start in range(0, len(pairs), 100):          # keep each request a sensible size
        chunk = pairs[start:start + 100]
        payload = {
            "senderid": cfg["sender_id"],
            "destinations": [{"destination": p, "message": m, "msgid": f"{stamp}{start + i:03d}",
                              "smstype": "text"} for i, (p, m) in enumerate(chunk)],
        }
        try:
            r = requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)
            results.append((200 <= r.status_code < 300, r.status_code, r.text[:200]))
        except Exception as e:
            results.append((False, 0, str(e)[:200]))
    if all(ok for ok, _, _ in results):
        return True, f"SMS accepted for {len(pairs)} number(s)."
    bad = next(r for r in results if not r[0])
    return False, f"SMS failed [{bad[1]}]: {bad[2]}"


def send_sms(phone_local: str, message: str):
    """Send one SMS through Wigal FROG. Returns (ok, message)."""
    try:
        cfg = st.secrets["sms"]
    except Exception:
        return False, "SMS is not configured: add [sms] to .streamlit/secrets.toml"
    if not re.fullmatch(r"0\d{9}", phone_local or ""):
        return False, "Invalid phone number."
    url = cfg.get("base_url", "https://frogapi.wigal.com.gh").rstrip("/") + FROG_SEND_ENDPOINT
    headers = {
        FROG_HEADER_USERNAME: cfg["username"],
        FROG_HEADER_APIKEY: cfg["api_key"],
        "Content-Type": "application/json",
    }
    payload = {
        "senderid": cfg["sender_id"],
        "destinations": [{"destination": phone_local, "message": message,
                          "msgid": datetime.now().strftime("%Y%m%d%H%M%S%f"), "smstype": "text"}],
    }
    try:
        r = requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)
        ok = 200 <= r.status_code < 300
        return ok, (f"SMS accepted. ({r.text[:200]})" if ok else f"SMS failed [{r.status_code}]: {r.text[:300]}")
    except Exception as e:
        return False, f"SMS failed: {e}"


# ==========================================================================
# 5. MESSAGE TEMPLATES
# ==========================================================================
def _item_name(row) -> str:
    c = COLS
    parts = [_clean_text(row.get(c["brand"], "")), _clean_text(row.get(c["model"], "")),
             _clean_text(row.get(c["instrument"], ""))]
    return " ".join(p for p in parts if p) or "instrument"


def build_email(row, extra: str, sender_name: str, sender_role: str = "Reception"):
    c = COLS
    due = row["_due"].strftime("%d %B %Y")
    subject = f"Service reminder: {_item_name(row)} (S/N {_clean_text(row[c['serial']])})"
    body = (
        f"Dear {_clean_text(row.get(c['customer'], 'Customer'))},\n\n"
        f"This is a friendly reminder that your {_item_name(row)} "
        f"(Serial No. {_clean_text(row[c['serial']])}) is due for servicing {when_text(int(row['_days_left']))} "
        f"(next due date: {due}).\n\n"
        f"{COMPANY_NAME} is expecting the instrument at our workshop for its scheduled servicing and "
        f"calibration, as was done at its last service. Regular servicing keeps your instrument "
        f"accurate and reliable.\n\n"
        + (f"{extra.strip()}\n\n" if extra.strip() else "")
        + f"Kind regards,\n{sender_name or 'Reception'}\n{sender_role}\n{COMPANY_NAME}\n"
        f"Tel: {COMPANY_PHONE}\nEmail: {COMPANY_EMAIL}\n"
    )
    return subject, body


def build_sms(row, extra: str) -> str:
    c = COLS
    due = row["_due"].strftime("%d %b %Y")
    msg = (f"Dear {_clean_text(row.get(c['customer'], 'Customer'))}, your {_item_name(row)} "
           f"(S/N {_clean_text(row[c['serial']])}) is due for servicing on {due}. "
           f"Please bring it to {COMPANY_NAME} Tel {COMPANY_PHONE}.")
    if extra.strip():
        msg += " " + extra.strip()
    return msg


# ==========================================================================
# 6. STREAMLIT PAGES
# ==========================================================================
def _due_metrics(d: pd.DataFrame):
    m1, m2, m3 = st.columns(3)
    m1.metric("Overdue", int((d["_days_left"] < 0).sum()))
    m2.metric("Due in 7 days", int(((d["_days_left"] >= 0) & (d["_days_left"] <= 7)).sum()))
    m3.metric(
        f"Due in {DUE_SOON_DAYS} days",
        int(((d["_days_left"] >= 0) & (d["_days_left"] <= DUE_SOON_DAYS)).sum()),
    )


def render_due_overview(days_ahead: int = DUE_SOON_DAYS):
    """Read-only list for Workshop / Manager dashboards."""
    c = COLS
    st.subheader("Instruments due for service")
    days = st.slider("Look ahead (days)", 7, 90, days_ahead, key="due_overview_days")
    try:
        d = due_list(days)
    except storage.StorageError as e:
        st.error(str(e))
        return
    if d.empty:
        st.info("No instruments due in this period.")
        return
    _due_metrics(d)
    show = pd.DataFrame({
        "Customer": d[c["customer"]], "Instrument": d.apply(_item_name, axis=1),
        "Serial No.": d[c["serial"]], "Next Due": d["_due"].dt.strftime("%d %b %Y"),
        "Days left": d["_days_left"],
        "Last reminded": d[c["serial"]].astype(str).map(last_reminder),
    })
    st.dataframe(
        show,
        width="stretch",
        alt="Instruments due for service in the selected period",
        hide_index=True,
    )


def render_due_reminders_page(
    sent_by: str = "Reception",
    sender_role: str = "Reception",
    allow_sms: bool = True,
):
    """Let staff send due-service reminders with their name and dashboard in the signature."""
    c = COLS
    if not _may_message_customers():
        st.info("Service reminders are sent by Reception.")
        return
    st.subheader("Service reminders")
    st.caption(f"Email signature: {sent_by} · {sender_role}")
    days = st.slider("Look ahead (days)", 7, 90, DUE_SOON_DAYS, key="due_rem_days")
    try:
        d = due_list(days)
    except storage.StorageError as e:
        st.error(str(e))
        return
    if d.empty:
        st.info("No instruments due in this period.")
        return
    _due_metrics(d)

    for _, row in d.iterrows():
        serial = _clean_text(row[c["serial"]])
        flag = "Overdue" if row["_days_left"] < 0 else ("Due soon" if row["_days_left"] <= 7 else "Upcoming")
        title = (f"{flag}: {_clean_text(row.get(c['customer'], ''))} - {_item_name(row)} "
                 f"(S/N {serial}) - due {row['_due'].strftime('%d %b %Y')}")
        with st.expander(title):
            email = get_email(row)
            phone = normalize_gh_phone(row.get(c["contact"], ""))
            st.write(f"**Due:** {when_text(int(row['_days_left']))}   |   "
                     f"**Email:** {email or 'none on file'}   |   **Phone:** {phone or 'none on file'}")
            lr = last_reminder(serial)
            if lr:
                st.caption(f"Last reminder sent: {lr}")
            extra = st.text_area("Additional note (optional)", key=f"extra_{serial}", height=70)

            if allow_sms:
                b1, b2 = st.columns(2)
            else:
                b1, b2 = st.container(), None
            if b1.button("Send Email", key=f"em_{serial}", disabled=not email):
                subject, body = build_email(row, extra, sent_by, sender_role)
                ok, msg = send_email(email, subject, body)
                sender = f"{sender_role} - {sent_by}"
                log_send("email", row, email, body, sender, "sent" if ok else "failed")
                (st.success if ok else st.error)(msg)
            if allow_sms and b2.button("Send SMS", key=f"sm_{serial}", disabled=not phone):
                text = build_sms(row, extra)
                ok, msg = send_sms(phone, text)
                sender = f"{sender_role} - {sent_by}"
                log_send("sms", row, phone, text, sender, "sent" if ok else "failed")
                (st.success if ok else st.error)(msg)
            with st.popover("Preview messages"):
                st.text(build_email(row, extra, sent_by, sender_role)[1])
                if allow_sms:
                    st.divider()
                    sms = build_sms(row, extra)
                    st.text(sms)
                    st.caption(f"SMS length: {len(sms)} characters (160 = 1 SMS part)")


def render_set_next_due():
    """Workshop: after servicing, lock in the next due date."""
    c = COLS
    st.subheader("Set next service due date")
    try:
        df = load_jobs()
    except storage.StorageError as e:
        st.error(str(e))
        return
    completed = df[df[c["state"]] == config.STATUS_FINISHED]
    if completed.empty:
        st.info("No finished jobs are available to schedule.")
        return
    completed = completed.sort_values("finished_at", ascending=False)
    job_labels = {
        row[c["job"]]: (
            f"{row[c['job']]} · {_clean_text(row.get(c['customer'], ''))} · "
            f"{_clean_text(row.get(c['serial'], ''))}"
        )
        for _, row in completed.iterrows()
    }
    job = st.selectbox(
        "Finished job", list(job_labels),
        format_func=lambda job_id: job_labels[job_id], key="nd_job",
    )
    row = completed[completed[c["job"]] == job].iloc[0]
    st.write(f"**{_clean_text(row.get(c['customer'], ''))}** - {_item_name(row)} "
             f"(S/N {_clean_text(row.get(c['serial'], ''))})")

    intervals = [3, 6, 12, 24]
    try:
        previous_interval = int(float(row.get(c["interval"], "")))
    except (TypeError, ValueError):
        previous_interval = intervals[0]
    interval_index = intervals.index(previous_interval) if previous_interval in intervals else 0
    months = st.selectbox(
        "Service interval (months)", intervals, index=interval_index, key=f"nd_months_{job}",
    )
    serviced = pd.to_datetime(row.get(c["serviced"], ""), errors="coerce")
    base_date = serviced.date() if not pd.isna(serviced) else storage.now().date()
    suggested = (pd.Timestamp(base_date) + pd.DateOffset(months=months)).date()
    current_due = pd.to_datetime(row.get(c["next_due"], ""), errors="coerce")
    due_value = current_due.date() if not pd.isna(current_due) else suggested
    due = st.date_input("Next due date (you can change it)", value=due_value,
                        key=f"nd_date_{job}")
    if st.button("Lock in next due date", type="primary"):
        try:
            if not storage.update_row("jobs", job, {
                c["interval"]: months, c["next_due"]: due.isoformat(),
            }):
                st.error(f"Finished job {job} was not found. Refresh and try again.")
            else:
                st.success(f"Next due date set to {due.strftime('%d %B %Y')}.")
        except storage.StorageError as e:
            st.error(str(e))


GSM_7 = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM_7_EXT = set("^{}\\[~]|€")
MAX_SMS_RECIPIENTS = 50


def sms_parts(text: str) -> tuple[int, int, bool]:
    """(characters, SMS parts, uses_unicode). Characters outside the GSM alphabet
    (₵, curly quotes, emoji...) switch the whole message to Unicode: 70/67 per part."""
    if not text:
        return 0, 0, False
    if all(ch in GSM_7 or ch in GSM_7_EXT for ch in text):
        units = sum(2 if ch in GSM_7_EXT else 1 for ch in text)
        return len(text), (1 if units <= 160 else -(-units // 153)), False
    n = len(text)
    return n, (1 if n <= 70 else -(-n // 67)), True


def _sms_customers() -> dict:
    """{phone: label} for every customer with a valid Ghana mobile number."""
    customers = storage.read_table("customers")
    out = {}
    for r in customers.sort_values("name").to_dict("records"):
        phone = normalize_gh_phone(r.get("phone", ""))
        if phone and phone not in out:
            label = " · ".join(x for x in (_clean_text(r.get("name", "")),
                                            _clean_text(r.get("company", "")), phone) if x)
            out[phone] = {"label": label, "name": _clean_text(r.get("name", ""))}
    return out


def render_send_sms_page(sent_by: str = "Reception"):
    """Custom SMS to one or more customers, sent under the company Sender ID (Reception only)."""
    if not _may_message_customers():
        st.info("Customer text messages are sent by Reception.")
        return
    st.subheader("Send SMS")
    st.caption("Write your own text message to one or more customers. "
               "It is sent under the company Sender ID and saved in the reminder history.")
    try:
        people = _sms_customers()
    except storage.StorageError as e:
        st.error(str(e))
        return

    def _send():
        chosen = list(st.session_state.get("sms_to", []))
        extra = re.split(r"[,;\n]+", st.session_state.get("sms_extra", "") or "")
        bad = [x.strip() for x in extra if x.strip() and not normalize_gh_phone(x)]
        numbers = list(dict.fromkeys(chosen + [normalize_gh_phone(x) for x in extra if normalize_gh_phone(x)]))
        text = (st.session_state.get("sms_text", "") or "").strip()
        if bad:
            st.session_state["sms_result"] = ("error", "Not a valid Ghana number: " + ", ".join(bad))
            return
        if not numbers:
            st.session_state["sms_result"] = ("error", "Choose at least one customer or type a number.")
            return
        if not text:
            st.session_state["sms_result"] = ("error", "Type the message first.")
            return
        if len(numbers) > MAX_SMS_RECIPIENTS:
            st.session_state["sms_result"] = (
                "error", f"Send to at most {MAX_SMS_RECIPIENTS} numbers at a time.")
            return
        sent, failed = 0, []
        for phone in numbers:
            name = people.get(phone, {}).get("name", "")
            message = text.replace("{name}", name or "Customer")
            ok, info = send_sms(phone, message)
            row = {"serial_number": "", "_customer": name, "_company": "", "_instrument": ""}
            log_send("sms", row, phone, message, sent_by, "sent" if ok else "failed")
            if ok:
                sent += 1
            else:
                failed.append(f"{phone}: {info}")
        if failed:
            st.session_state["sms_result"] = (
                "warning", f"Sent {sent} of {len(numbers)}. Not sent: " + "; ".join(failed[:5]))
        else:
            st.session_state["sms_result"] = (
                "success", f"SMS sent to {sent} number{'s' if sent != 1 else ''}.")
            st.session_state["sms_text"] = ""        # sent: empty the boxes
            st.session_state["sms_to"] = []
            st.session_state["sms_extra"] = ""

    st.multiselect("Customers", list(people), key="sms_to",
                   format_func=lambda ph: people[ph]["label"],
                   placeholder="Search by name, company or number")
    st.text_input("Other numbers (optional)", key="sms_extra",
                  placeholder="e.g. 0241234567, 0551234567")
    st.text_area("Message", height=140, key="sms_text", max_chars=900,
                 placeholder="Type your message. Write {name} to insert each customer's name.")
    chars, parts, unicode = sms_parts(st.session_state.get("sms_text", ""))
    n_to = len(st.session_state.get("sms_to", [])) + len(
        [x for x in re.split(r"[,;\n]+", st.session_state.get("sms_extra", "") or "") if normalize_gh_phone(x)])
    note = " Special characters such as ₵ or emoji make each part shorter." if unicode else ""
    st.caption(f"{chars} characters · {parts} SMS part{'s' if parts != 1 else ''} per person"
               f"{f' · {n_to} recipient' + ('s' if n_to != 1 else '') if n_to else ''}.{note}")
    st.button("Send SMS", type="primary", icon=":material/sms:", key="sms_send", on_click=_send)
    result = st.session_state.pop("sms_result", None)
    if result:
        getattr(st, result[0])(result[1])


# --------------------------------------------------------------------------
# Standalone test:  streamlit run reminders.py
# --------------------------------------------------------------------------
if __name__ == "__main__":
    st.set_page_config(page_title="Reminders", layout="wide")
    t1, t2, t3, t4 = st.tabs(["Reception reminders", "Due overview", "Set next due", "Send SMS"])
    with t1:
        render_due_reminders_page()
    with t2:
        render_due_overview()
    with t3:
        render_set_next_due()
    with t4:
        render_send_sms_page()

# ==========================================================================
# .streamlit/secrets.toml  (create this file in your project; DO NOT commit it to GitHub)
# --------------------------------------------------------------------------
# [email]
# username = "yourcompany@gmail.com"
# app_password = "xxxx xxxx xxxx xxxx"     # Gmail App Password (needs 2-step verification)
# from_name = "Geo-Tech Systems Ltd."
#
# [sms]
# base_url = "https://frogapi.wigal.com.gh"
# username = "your FROG account username"
# api_key = "your FROG API key"
# sender_id = "GEOTECH"                    # must be an approved Sender ID
# ==========================================================================

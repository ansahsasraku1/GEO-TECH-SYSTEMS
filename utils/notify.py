"""Automatic messages to customers, sent by the system in the company's name.

* Thank-you when Reception receives instruments on a job card.
* "Work done" when the Workshop confirms a job is finished.
* Service reminders before the next service date the Workshop picked:
  when a third of the time is left, then 2 weeks, 1 week and 1 day before.
  Reminders stop as soon as the instrument is brought in again.

Every message is first written to ``auto_messages`` (one row per job, kind and stage),
so the same message is never sent twice, even if two computers run the check at once.
"""
from __future__ import annotations

import re
import threading
from datetime import date, datetime

import pandas as pd

import config
from utils import activity, documents, storage

SYSTEM_USER = {"user_id": "", "username": "system", "full_name": "Automatic messages", "role": "System"}
CHECK_EVERY_MINUTES = 30            # how often the app looks for reminders to send
SEND_HOURS = (8, 18)                # only text customers between 08:00 and 18:00
IN_BACKGROUND = True                # tests switch this off

STAGES = [                          # (stage, days before due); "third" is worked out per job
    ("third", None), ("2w", 14), ("1w", 7), ("1d", 1),
]

_lock = threading.Lock()
_last_check = {"at": None}


# ---------- small helpers ----------
def _company():
    import reminders
    return reminders.COMPANY_NAME, reminders.COMPANY_PHONE


def _phone(text) -> str:
    cleaned = re.sub(r"[\s\-()]", "", str(text or ""))
    m = re.search(r"(?:\+?233|0)(\d{9})", cleaned)
    return "0" + m.group(1) if m else ""


def _email(text) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", str(text or ""))
    return m.group(0) if m else ""


def _first_name(name: str) -> str:
    return (name or "Customer").strip() or "Customer"


def _to_date(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _run(fn, *args):
    if IN_BACKGROUND:
        threading.Thread(target=fn, args=args, daemon=True).start()
    else:
        fn(*args)


def _claim(kind: str, stage: str, job_id: str = "", card_id: str = "", **extra) -> dict | None:
    """Reserve a message slot. Returns the row, or None if it was already sent/reserved."""
    with _lock:
        log = storage.read_table("auto_messages")
        if not log.empty:
            same = log[(log["kind"] == kind) & (log["stage"] == stage)
                       & (log["job_id"] == job_id) & (log["card_id"] == card_id)]
            if not same.empty:
                return None
        try:
            return storage.append_row("auto_messages", {
                "kind": kind, "stage": stage, "job_id": job_id, "card_id": card_id,
                "status": "sending", **extra,
            })
        except storage.StorageError:
            return None        # Postgres unique index: someone else got there first


def _deliver(slot: dict, customer: dict, sms_text: str, subject: str, email_body: str,
             log_serial: str = "", log_item: str = "", sent_by: str = "") -> bool:
    """Send by SMS and email (whatever the customer has). Returns True if anything went."""
    import reminders
    from mailer import send_company_email

    phone, email = _phone(customer.get("phone")), _email(customer.get("email"))
    results, channels = [], []
    if phone:
        ok, msg = reminders.send_sms(phone, sms_text)
        results.append(("sms", ok, msg))
    if email:
        ok, msg = send_company_email(email, subject, email_body, sender_name="Customer Service",
                                     sender_role=_company()[0])
        results.append(("email", ok, msg))
    sent = any(ok for _, ok, _ in results)
    for ch, ok, msg in results:
        channels.append(f"{ch}:{'ok' if ok else 'failed'}")
        try:
            storage.append_reminder_log({
                "sent_at": storage.now_str(), "channel": f"{ch} (automatic)", "serial": log_serial,
                "customer": customer.get("name", ""), "company": customer.get("company", ""),
                "instrument": log_item, "recipient": phone if ch == "sms" else email,
                "message": sms_text if ch == "sms" else email_body,
                "sent_by": sent_by or SYSTEM_USER["full_name"], "status": "sent" if ok else "failed",
            }, reminders.LOG_COLUMNS)
        except storage.StorageError:
            pass
    if not results:
        status, detail = "no contact", "No mobile number or email on file."
    else:
        status = "sent" if sent else "failed"
        detail = " | ".join(f"{ch}: {msg}" for ch, _, msg in results)[:500]
    try:
        storage.update_row("auto_messages", slot["am_id"], {
            "status": status, "channels": ", ".join(channels), "detail": detail, "message": sms_text,
        })
    except storage.StorageError:
        pass
    return sent


def _customer(customer_id: str) -> dict:
    customers = storage.read_table("customers")
    row = customers[customers["customer_id"] == customer_id]
    return row.iloc[0].to_dict() if not row.empty else {}


def _instrument(instrument_id: str) -> dict:
    inst = storage.read_table("instruments")
    row = inst[inst["instrument_id"] == instrument_id]
    return row.iloc[0].to_dict() if not row.empty else {}


# ---------- 1. thank-you when instruments are received ----------
def thank_you_for_card(card_id: str) -> None:
    if config.AUTO_CUSTOMER_MESSAGES:
        _run(_thank_you, card_id)


def _thank_you(card_id: str) -> None:
    with activity.acting_as(SYSTEM_USER):
        cards = storage.read_table("job_cards")
        row = cards[cards["card_id"] == card_id]
        if row.empty:
            return
        card = row.iloc[0].to_dict()
        slot = _claim("received", "", card_id=card_id, customer_id=card["customer_id"])
        if not slot:
            return
        items = documents.card_jobs(card_id)
        company, tel = _company()
        cust = _customer(card["customer_id"]) or {"name": card["customer_name"], "phone": card["phone"]}
        if card.get("phone"):
            cust = {**cust, "phone": card["phone"]}
        first = items[0] if items else {}
        what = f"{documents.instrument_label(first)} (S/N {first.get('serial_number', '')})" if first else "instrument"
        if len(items) > 1:
            what += f" and {len(items) - 1} other instrument{'s' if len(items) > 2 else ''}"
        no = documents.card_number(card["card_no"])
        sms = (f"Dear {_first_name(cust.get('name'))}, thank you for bringing your {what} to {company} "
               f"(job card No. {no}). Our engineers will attend to it promptly and we will let you know "
               f"as soon as the work is done. Tel {tel}.")
        lines = "\n".join(f"  - {documents.instrument_label(j)}, S/N {j['serial_number']}: {j['reason_type']}"
                          for j in items)
        body = (f"Dear {_first_name(cust.get('name'))},\n\n"
                f"Thank you for choosing {company}. We have received the following on job card No. {no}:\n\n"
                f"{lines}\n\n"
                f"Our engineers will attend to your instrument(s) promptly, and we will let you know as soon "
                f"as the work is done.\n\nKind regards,\nCustomer Service\n{company}\nTel: {tel}\n")
        _deliver(slot, cust, sms, f"We have received your instrument(s) - job card No. {no}", body,
                 log_serial=first.get("serial_number", ""), log_item=documents.instrument_label(first))


# ---------- 2. work done ----------
def work_done(job_id: str) -> None:
    if config.AUTO_CUSTOMER_MESSAGES:
        _run(_work_done, job_id)


def _work_done(job_id: str) -> None:
    with activity.acting_as(SYSTEM_USER):
        jobs = storage.read_table("jobs")
        row = jobs[jobs["job_id"] == job_id]
        if row.empty:
            return
        job = row.iloc[0].to_dict()
        slot = _claim("work_done", "", job_id=job_id, customer_id=job["customer_id"],
                      serial_number=job["serial_number"])
        if not slot:
            return
        cust, inst = _customer(job["customer_id"]), _instrument(job["instrument_id"])
        company, tel = _company()
        item = documents.instrument_label(inst)
        due = _to_date(job.get("next_service_date"))
        due_txt = f" Its next service is due on {due:%d %b %Y}." if due else ""
        sms = (f"Dear {_first_name(cust.get('name'))}, the work on your {item} (S/N {job['serial_number']}) "
               f"is done and it is ready for collection at {company}.{due_txt} Tel {tel}.")
        body = (f"Dear {_first_name(cust.get('name'))},\n\n"
                f"We are pleased to let you know that the work on your {item} (Serial No. "
                f"{job['serial_number']}) is done. It is ready for collection at our office."
                f"{(chr(10) * 2 + 'Its next service is due on ' + due.strftime('%d %B %Y') + '. We will remind you before then.') if due else ''}"
                f"\n\nThank you for your business.\n\nKind regards,\nCustomer Service\n{company}\nTel: {tel}\n")
        if _deliver(slot, cust, sms, f"Your {item} is ready for collection", body,
                    log_serial=job["serial_number"], log_item=item):
            storage.update_row("jobs", job_id, {"email_sent_at": storage.now_str()})


# ---------- 3. service reminders ----------
def stage_thresholds(start: date, due: date) -> list:
    """[(stage, days_before_due), ...] that make sense for this service interval."""
    total = (due - start).days
    out, used = [], set()
    for stage, days in STAGES:
        if stage == "third":
            days = max(1, round(total / 3))
        if days >= total or days in used:   # e.g. a 10-day interval has no 2-week reminder
            continue
        used.add(days)
        out.append((stage, days))
    return sorted(out, key=lambda x: -x[1])


def _due_text(days_left: int, due: date) -> str:
    if days_left <= 0:
        return f"is due for servicing today, {due:%d %b %Y}"
    if days_left == 1:
        return f"is due for servicing tomorrow, {due:%d %b %Y}"
    if days_left % 7 == 0 and days_left <= 28:
        weeks = days_left // 7
        return f"is due for servicing in {weeks} week{'s' if weeks > 1 else ''}, on {due:%d %b %Y}"
    return f"is due for servicing on {due:%d %b %Y} (in {days_left} days)"


def reminders_to_send(today: date | None = None) -> list:
    """Work out which reminders are due now. Returns [(job, stage, skipped_stages, days_left)]."""
    today = today or storage.now().date()
    jobs = storage.read_table("jobs")
    if jobs.empty:
        return []
    log = storage.read_table("auto_messages")
    done = set() if log.empty else set(zip(log[log["kind"] == "service"]["job_id"],
                                            log[log["kind"] == "service"]["stage"]))
    finished = jobs[(jobs["status"] == config.STATUS_FINISHED) & (jobs["next_service_date"] != "")]
    out = []
    for job in finished.to_dict("records"):
        due = _to_date(job["next_service_date"])
        start = _to_date(job.get("finished_at")) or _to_date(job.get("logged_at"))
        if not due or not start or due <= start:
            continue
        days_left = (due - today).days
        if days_left < 0:
            continue
        # Brought in again since this service (any later job for the instrument)? Then stop.
        later = jobs[(jobs["instrument_id"] == job["instrument_id"]) & (jobs["job_id"] != job["job_id"])
                     & (jobs["logged_at"] >= (job.get("finished_at") or job["logged_at"]))]
        if not later.empty:
            continue
        due_now = [s for s, d in stage_thresholds(start, due)
                   if days_left <= d and (job["job_id"], s) not in done]
        if not due_now:
            continue
        # Several stages due at once (the app was not opened for a while): send the most urgent.
        out.append((job, due_now[-1], due_now[:-1], days_left))
    return out


def run_service_reminders(today: date | None = None, force_hours: bool = False) -> int:
    """Send the reminders that are due. Returns how many customers were contacted."""
    now = storage.now()
    if not force_hours and not (SEND_HOURS[0] <= now.hour < SEND_HOURS[1]):
        return 0
    sent = 0
    company, tel = _company()
    with activity.acting_as(SYSTEM_USER):
        for job, stage, skipped, days_left in reminders_to_send(today):
            for s in skipped:
                slot = _claim("service", s, job_id=job["job_id"], customer_id=job["customer_id"],
                              serial_number=job["serial_number"])
                if slot:
                    storage.update_row("auto_messages", slot["am_id"],
                                       {"status": "skipped", "detail": f"Replaced by the '{stage}' reminder."})
            slot = _claim("service", stage, job_id=job["job_id"], customer_id=job["customer_id"],
                          serial_number=job["serial_number"])
            if not slot:
                continue
            cust, inst = _customer(job["customer_id"]), _instrument(job["instrument_id"])
            item = documents.instrument_label(inst)
            due = _to_date(job["next_service_date"])
            sms = (f"Dear {_first_name(cust.get('name'))}, your {item} (S/N {job['serial_number']}) "
                   f"{_due_text(days_left, due)}. Please bring it to {company} for servicing. Tel {tel}.")
            body = (f"Dear {_first_name(cust.get('name'))},\n\n"
                    f"This is a friendly reminder that your {item} (Serial No. {job['serial_number']}) "
                    f"{_due_text(days_left, due)}.\n\nRegular servicing and calibration keep your instrument "
                    f"accurate and reliable. Please bring it to our workshop or call us to arrange a time.\n\n"
                    f"Kind regards,\nCustomer Service\n{company}\nTel: {tel}\n")
            if _deliver(slot, cust, sms, f"Service reminder: {item} (S/N {job['serial_number']})", body,
                        log_serial=job["serial_number"], log_item=item):
                sent += 1
    return sent


def maybe_run_in_background() -> None:
    """Called on every page run; checks for due reminders at most every 30 minutes."""
    if not config.AUTO_CUSTOMER_MESSAGES:
        return
    now = datetime.now()
    last = _last_check["at"]
    if last and (now - last).total_seconds() < CHECK_EVERY_MINUTES * 60:
        return
    _last_check["at"] = now

    def _go():
        try:
            run_service_reminders()
        except Exception:
            pass            # never break the app because of a reminder
    _run(_go)


# ---------- 4. collection follow-up (Reception) ----------
REMIND_AFTER_HOURS = 48         # wait this long after the last message before reminding again
MAX_COLLECTION_REMINDERS = 2    # after this, Reception should call the customer


def _ts(value):
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def collection_status(job: dict, log: pd.DataFrame | None = None, now: datetime | None = None) -> dict:
    """What has the customer been told about collecting this instrument, and what can Reception do."""
    now = now or storage.now().replace(tzinfo=None)
    log = storage.read_table("auto_messages") if log is None else log
    mine = log[log["job_id"] == job["job_id"]] if not log.empty else log
    events = []                                   # (when, label, ok)
    auto_failed = ""
    for r in mine.sort_values("created_at").to_dict("records") if not mine.empty else []:
        when = _ts(r["created_at"])
        if r["kind"] == "work_done":
            if r["status"] == "sent":
                who = "automatically" if not r["stage"] else "by Reception"
                events.append((when, f"Told {who} ({_channels(r)})", True))
            elif r["status"] in ("failed", "no contact"):
                auto_failed = r["detail"] or r["status"]
        elif r["kind"] == "collect_reminder" and r["status"] == "sent":
            events.append((when, f"Reminded ({_channels(r)})", True))
        elif r["kind"] == "collect_call":
            events.append((when, f"Called by {r['detail'] or 'Reception'}", True))
    if not events and job.get("email_sent_at"):        # told before automatic messages existed
        events.append((_ts(job["email_sent_at"]), "Told by Reception", True))
    contacts = [e for e in events if e[0]]
    last = max(contacts, key=lambda e: e[0]) if contacts else None
    reminders = int(((mine["kind"] == "collect_reminder") & (mine["status"] == "sent")).sum()) if not mine.empty else 0
    calls = int((mine["kind"] == "collect_call").sum()) if not mine.empty else 0
    told = bool(contacts)
    next_at = last[0] + pd.Timedelta(hours=REMIND_AFTER_HOURS) if last else None
    finished = _ts(job.get("finished_at"))
    return {
        "told": told,
        "last_at": last[0] if last else None,
        "last_label": last[1] if last else "",
        "messages": len([e for e in events if not e[1].startswith("Called")]),
        "reminders": reminders,
        "calls": calls,
        "auto_failed": auto_failed if not told else "",
        "next_reminder_at": next_at,
        "can_remind": told and reminders < MAX_COLLECTION_REMINDERS and next_at is not None and now >= next_at,
        "must_call": told and reminders >= MAX_COLLECTION_REMINDERS,
        "waiting_days": (now.date() - finished.date()).days if finished else None,
    }


def _channels(row) -> str:
    parts = [c.split(":")[0].replace("sms", "SMS").replace("email", "email")
             for c in str(row.get("channels", "")).split(", ") if c.endswith(":ok")]
    return " and ".join(parts) or "message"


def tell_ready(job_id: str, user: dict) -> tuple[bool, str]:
    """Reception sends the 'work done' message when the automatic one did not reach the customer."""
    log = storage.read_table("auto_messages")
    tries = 0 if log.empty else int(((log["kind"] == "work_done") & (log["job_id"] == job_id)).sum())
    return _collection_message(job_id, user, "work_done", f"manual{tries}")


def send_collection_reminder(job_id: str, user: dict) -> tuple[bool, str]:
    jobs = storage.read_table("jobs")
    row = jobs[jobs["job_id"] == job_id]
    if row.empty:
        return False, "Job not found."
    st_ = collection_status(row.iloc[0].to_dict())
    if not st_["can_remind"]:
        if st_["must_call"]:
            return False, "This customer has had the maximum reminders. Please call them."
        return False, "It is too soon to remind this customer again."
    return _collection_message(job_id, user, "collect_reminder", str(st_["reminders"] + 1))


def _collection_message(job_id: str, user: dict, kind: str, stage: str) -> tuple[bool, str]:
    jobs = storage.read_table("jobs")
    row = jobs[jobs["job_id"] == job_id]
    if row.empty:
        return False, "Job not found."
    job = row.iloc[0].to_dict()
    with activity.acting_as(user):
        slot = _claim(kind, stage, job_id=job_id, customer_id=job["customer_id"],
                      serial_number=job["serial_number"])
        if not slot:
            return False, "That message was already sent."
        cust, inst = _customer(job["customer_id"]), _instrument(job["instrument_id"])
        company, tel = _company()
        item = documents.instrument_label(inst)
        since = _ts(job.get("finished_at"))
        since_txt = f" since {since:%d %b}" if since else ""
        name = _first_name(cust.get("name"))
        if kind == "collect_reminder":
            core = (f"This is a reminder that your {item} (S/N {job['serial_number']}) has been ready "
                    f"for collection{since_txt} at {company}. We look forward to seeing you.")
            subject = f"Reminder: your {item} is ready for collection"
        else:
            core = (f"The work on your {item} (S/N {job['serial_number']}) is done and it is "
                    f"ready for collection at {company}.")
            subject = f"Your {item} is ready for collection"
        sms = f"Dear {name}, {core[0].lower() + core[1:]} Tel {tel}."
        body = (f"Dear {name},\n\n{core}\n\n"
                f"Kind regards,\n{user.get('full_name') or 'Reception'}\nReception\n{company}\nTel: {tel}\n")
        ok = _deliver(slot, cust, sms, subject, body, log_serial=job["serial_number"], log_item=item,
                      sent_by=user.get("full_name", ""))
        if ok:
            storage.update_row("jobs", job_id, {"email_sent_at": storage.now_str()})
            return True, "Customer reminded." if kind == "collect_reminder" else "Customer told."
        log = storage.read_table("auto_messages")
        detail = log[log["am_id"] == slot["am_id"]]["detail"]
        return False, (detail.iloc[0] if not detail.empty else "") or "The message could not be sent."


def mark_called(job_id: str, user: dict) -> None:
    jobs = storage.read_table("jobs")
    row = jobs[jobs["job_id"] == job_id]
    with activity.acting_as(user):
        storage.append_row("auto_messages", {
            "kind": "collect_call", "stage": storage.now_str(), "job_id": job_id,
            "customer_id": row.iloc[0]["customer_id"] if not row.empty else "",
            "serial_number": row.iloc[0]["serial_number"] if not row.empty else "",
            "status": "called", "detail": user.get("full_name") or user.get("username", ""),
        })
        if not row.empty and not row.iloc[0]["email_sent_at"]:
            storage.update_row("jobs", job_id, {"email_sent_at": storage.now_str()})


def history(customer_id: str = "", job_id: str = "") -> pd.DataFrame:
    log = storage.read_table("auto_messages")
    if customer_id:
        log = log[log["customer_id"] == customer_id]
    if job_id:
        log = log[log["job_id"] == job_id]
    return log.sort_values("created_at", ascending=False)

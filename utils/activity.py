"""Activity log: one line for everything anybody does in the app.

Every save that goes through utils/storage.py is recorded automatically (the
storage layer calls ``_on_write``). Things that are not saves, such as logging in,
printing a report or exporting data, are recorded with ``record()``.

The person shown in the log is, in order of preference:
  1. whoever is set with ``acting_as(user)`` (e.g. a worker signing attendance on
     the shared tablet without logging in, or the System for automatic sign-outs);
  2. the logged-in user of this browser session;
  3. "Unknown".
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager

import pandas as pd

from utils import storage

SYSTEM = {"user_id": "", "username": "system", "full_name": "System (automatic)", "role": "System"}

_actor = contextvars.ContextVar("activity_actor", default=None)
_TABLE = "activity_log"

# Category shown in the log and used for filtering.
CATEGORIES = {
    "users": "Staff accounts",
    "customers": "Customers",
    "instruments": "Instruments",
    "jobs": "Jobs",
    "status_log": "Jobs",
    "expected_visits": "Service follow-up",
    "attendance": "Attendance",
    "overtime": "Overtime",
    "overtime_staff": "Overtime",
    "attendance_corrections": "Corrections",
    "app_settings": "Settings",
    "estimates": "Estimates",
    "reminder_logs": "Customer messages",
    "messages": "Staff messages",
    "message_reads": "Staff messages",
}
ALL_CATEGORIES = sorted(set(CATEGORIES.values()) | {"Login", "Reports & exports"})

# Fields never written into the log (secrets) and friendly names for the rest.
_SECRET_FIELDS = {"pin"}
_FIELD_NAMES = {
    "full_name": "name", "username": "username", "role": "role", "department": "department",
    "phone": "phone", "active": "active status", "status": "status", "email": "email",
    "company": "company", "name": "name", "description": "description",
    "sign_in_time": "sign-in time", "sign_out_time": "sign-out time",
    "expected_date": "expected date", "email_sent_at": "customer email",
    "next_service_date": "next service date",
}


@contextmanager
def acting_as(user: dict | None):
    """Record everything inside this block as done by ``user``."""
    token = _actor.set(dict(user) if user else None)
    try:
        yield
    finally:
        _actor.reset(token)


def _current_actor() -> dict:
    actor = _actor.get()
    if actor:
        return actor
    try:
        import streamlit as st

        user = st.session_state.get("user")
        if user:
            return user
    except Exception:
        pass
    return {"user_id": "", "username": "", "full_name": "Unknown", "role": ""}


def record(category: str, action: str, details: str = "", *, table: str = "",
           record_id: str = "", actor: dict | None = None) -> None:
    """Write one activity line. Never raises: logging must not break the real action."""
    who = actor or _current_actor()
    try:
        storage.append_row(_TABLE, {
            "timestamp": storage.now_str(),
            "user_id": who.get("user_id", ""),
            "username": who.get("username", ""),
            "full_name": who.get("full_name", ""),
            "role": who.get("role", ""),
            "category": category,
            "action": action,
            "details": details,
            "record_table": table,
            "record_id": record_id,
        })
    except Exception:
        pass


# ---------- Turning storage writes into readable lines ----------
def _changed_fields(data: dict) -> str:
    names = []
    for key in data:
        if key.startswith("_"):
            continue
        if key in _SECRET_FIELDS:
            names.append("PIN")
        else:
            names.append(_FIELD_NAMES.get(key, key.replace("_", " ")))
    return ", ".join(dict.fromkeys(names)) or "details"


def _person(user_id: str) -> str:
    """'Full Name' for a user ID (falls back to the ID)."""
    if not user_id:
        return ""
    try:
        users = storage.read_table("users")
        match = users[users["user_id"] == user_id]
        if not match.empty:
            return str(match.iloc[0]["full_name"])
    except Exception:
        pass
    return user_id


def _attendance_owner(att_id: str) -> str:
    try:
        att = storage.read_table("attendance")
        match = att[att["att_id"] == att_id]
        if not match.empty:
            return _person(match.iloc[0]["user_id"])
    except Exception:
        pass
    return ""


def _assignment(assign_id: str) -> tuple[str, str]:
    try:
        staff = storage.read_table("overtime_staff")
        match = staff[staff["assign_id"] == assign_id]
        if not match.empty:
            return _person(match.iloc[0]["user_id"]), match.iloc[0]["ot_id"]
    except Exception:
        pass
    return assign_id, ""


def describe(operation: str, table: str, record_id: str, data: dict) -> tuple[str, str]:
    """Return (action, details) for a storage write."""
    g = lambda k: str(data.get(k, "") or "")
    if operation == "replace":
        return "Replaced table", f"Whole '{table}' table replaced ({g('rows')} rows)."
    if operation == "setting":
        return "Changed setting", f"Setting '{record_id}' was updated."

    if table == "users":
        if operation == "create":
            return "Created staff account", f"{g('full_name')} ({g('username')}) as {g('role')}."
        return "Updated staff account", (
            f"{_person(record_id)} ({record_id}): changed {_changed_fields(data)}."
        )
    if table == "customers":
        if operation == "create":
            return "Added customer", f"{g('name')} {('· ' + g('company')) if g('company') else ''}".strip()
        return "Updated customer", f"Customer {record_id}: changed {_changed_fields(data)}."
    if table == "instruments":
        if operation == "create":
            return "Registered instrument", (
                f"{g('instrument_type')} S/N {g('serial_number')} for customer {g('customer_id')}."
            )
        return "Updated instrument", f"Instrument {record_id}: changed {_changed_fields(data)}."
    if table == "jobs":
        if operation == "create":
            return "Logged job", f"Job {record_id}: S/N {g('serial_number')} · {g('reason_type')}."
        if "status" in data:
            old = g("_old_status")
            arrow = f"{old} → {g('status')}" if old else g("status")
            return "Changed job status", f"Job {record_id}: {arrow}."
        if "email_sent_at" in data:
            return "Notified customer", f"Job {record_id}: customer told it is ready for collection."
        return "Updated job", f"Job {record_id}: changed {_changed_fields(data)}."
    if table == "status_log":
        if operation == "create" and g("old_status"):
            return "Changed job status", (
                f"Job {g('job_id')} (S/N {g('serial_number')}): {g('old_status')} → {g('new_status')}."
            )
        return "", ""          # first status of a new job: already logged as "Logged job"
    if table == "expected_visits":
        if g("expected_date"):
            return "Set expected visit", f"S/N {record_id} expected on {g('expected_date')}."
        return "Cleared expected visit", f"S/N {record_id}."
    if table == "attendance":
        kind = "overtime" if g("session_type") == "Overtime" else "work"
        if operation == "create":
            if kind == "overtime":
                return "Signed in for overtime", (
                    f"{_person(g('user_id')) or g('username')} signed in at {g('sign_in_time')} for overtime "
                    f"{g('overtime_id')} (counted from {g('effective_start') or g('sign_in_time')})."
                )
            if g("sign_out_method") == "Corrected":
                return "Attendance record added", (
                    f"Record for {g('username')} on {g('date')} created by an approved correction."
                )
            return "Signed in", (
                f"{_person(g('user_id')) or g('username')} signed in at {g('sign_in_time')} ({g('device')})."
            )
        if "sign_out_time" in data:
            method = g("sign_out_method")
            who = _attendance_owner(record_id) or g("username") or "Staff member"
            if method == "Auto":
                why = f" {g('note')}" if g("note") else ""
                return "Automatic sign-out", f"{who} signed out at {g('sign_out_time')}.{why}"
            if method == "Corrected":
                return "Attendance corrected", (
                    f"{who}: now {g('sign_in_time')} to {g('sign_out_time') or '—'} "
                    f"(approved correction)."
                )
            return "Signed out", f"{who} signed out at {g('sign_out_time')}."
        return "Updated attendance", f"Record {record_id}: changed {_changed_fields(data)}."
    if table == "overtime":
        if operation == "create":
            return "Scheduled overtime", (
                f"{record_id} on {g('date')} {g('start_time')}–{g('end_time')}: {g('reason')}"
            )
        if g("status") == "Cancelled":
            return "Cancelled overtime", f"{record_id} was cancelled."
        return "Updated overtime", f"{record_id}: changed {_changed_fields(data)}."
    if table == "overtime_staff":
        if operation == "create":
            return "Added worker to overtime", f"{_person(g('user_id'))} added to {g('ot_id')}."
        who, ot_id = _assignment(record_id)
        if g("active") == "No":
            return "Removed worker from overtime", f"{who} removed from {ot_id}."
        if g("active") == "Yes":
            return "Added worker to overtime", f"{who} added back to {ot_id}."
        return "Updated overtime staff", f"Assignment {record_id}."
    if table == "attendance_corrections":
        if operation == "create":
            return "Requested correction", (
                f"{record_id} for {_person(g('user_id'))} on {g('date')}: "
                f"in {g('original_sign_in') or '—'} → {g('new_sign_in') or '—'}, "
                f"out {g('original_sign_out') or '—'} → {g('new_sign_out') or '—'}. Reason: {g('reason')}"
            )
        status = g("status")
        if status in {"Approved", "Rejected", "Cancelled"}:
            note = f" Note: {g('review_note')}" if g("review_note") else ""
            return f"Correction {status.lower()}", f"{record_id}.{note}"
        return "Updated correction", f"{record_id}."
    if table == "messages":
        to = "everyone" if g("recipient_id") == "ALL" else (g("recipient_name") or g("recipient_id"))
        return "Sent staff message", f"Message {record_id} to {to}."
    if table == "message_reads":
        return "", ""          # reading a message is not logged
    if table == "estimates":
        return "Saved estimate", f"Estimate {record_id or g('number')}."
    if table == "reminder_logs":
        channel = g("Channel") or g("channel") or "message"
        status = g("Status") or g("status")
        recipient = g("Recipient") or g("recipient")
        return "Sent customer message", f"{channel} to {recipient}: {status}".strip()
    return f"{operation.title()} {table}", f"Record {record_id}."


def _on_write(operation: str, table: str, record_id: str, data: dict) -> None:
    if table == _TABLE:
        return
    action, details = describe(operation, table, record_id, data)
    if not action:
        return
    actor = SYSTEM if data.get("sign_out_method") == "Auto" else None
    record(CATEGORIES.get(table, "Other"), action, details,
           table=table, record_id=record_id, actor=actor)


if not hasattr(storage, "register_write_hook"):
    # Streamlit reloaded this file but kept an older storage module in memory
    # (happens when files change while the app is running). Load the current one.
    import importlib

    storage = importlib.reload(storage)
storage.register_write_hook(_on_write)


# ---------- Reading ----------
def read_log(start: str, end: str, categories=None, user_ids=None) -> pd.DataFrame:
    """Lines with start <= timestamp <= end ('YYYY-MM-DD HH:MM:SS'), oldest first."""
    df = storage.read_table(_TABLE)
    if df.empty:
        return df
    df = df[(df["timestamp"] >= start) & (df["timestamp"] <= end)]
    if categories:
        df = df[df["category"].isin(categories)]
    if user_ids:
        df = df[df["user_id"].isin(user_ids)]
    return df.sort_values(["timestamp", "log_id"]).reset_index(drop=True)

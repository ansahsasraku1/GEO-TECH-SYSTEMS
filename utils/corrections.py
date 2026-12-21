"""Attendance corrections: an administrator proposes, a manager approves.

Nothing in the attendance table changes until a manager approves. The original
values stay on the correction record forever, so the history can always be audited.
The person who requested a correction can never approve it.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

import config
from utils import activity, attendance, storage, work_settings

PENDING, APPROVED, REJECTED, CANCELLED = "Pending", "Approved", "Rejected", "Cancelled"
APPROVER_ROLES = {config.ROLE_MANAGER, config.ROLE_SUPER_ADMIN}


def _clean_time(value) -> str:
    if value in (None, ""):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%H:%M:%S")
    return work_settings.parse_hhmm(str(value)).strftime("%H:%M:%S")


def regular_record(user_id: str, day: str):
    df = storage.read_table("attendance")
    rows = df[(df["user_id"] == user_id) & (df["date"] == day)]
    rows = rows[rows.apply(attendance.is_regular, axis=1)] if not rows.empty else rows
    return None if rows.empty else rows.iloc[0].to_dict()


def pending() -> pd.DataFrame:
    df = storage.read_table("attendance_corrections")
    return df[df["status"] == PENDING].sort_values("requested_at")


def request(user_id: str, day: date, new_in, new_out, reason: str, requester: dict) -> str:
    """Create a pending correction for the regular attendance of ``user_id`` on ``day``."""
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("Explain why the record needs to be corrected.")
    if day > storage.now().date():
        raise ValueError("You cannot correct a day that has not happened yet.")
    new_in, new_out = _clean_time(new_in), _clean_time(new_out)
    if not new_in:
        raise ValueError("A sign-in time is required.")
    if new_out and new_out <= new_in:
        raise ValueError("Sign-out must be later than sign-in.")
    key = day.isoformat()
    existing = storage.read_table("attendance_corrections")
    clash = existing[(existing["user_id"] == user_id) & (existing["date"] == key)
                     & (existing["status"] == PENDING)]
    if not clash.empty:
        raise ValueError(
            f"There is already a pending correction ({clash.iloc[0]['corr_id']}) for this day. "
            "Wait for the manager, or cancel it first."
        )
    rec = regular_record(user_id, key)
    original_in = rec["sign_in_time"] if rec else ""
    original_out = rec["sign_out_time"] if rec else ""
    if rec and _clean_time(original_in) == new_in and _clean_time(original_out or "") == new_out:
        raise ValueError("The new times are the same as the current record.")
    with activity.acting_as(requester):
        saved = storage.append_row("attendance_corrections", {
            "att_id": rec["att_id"] if rec else "",
            "user_id": user_id,
            "date": key,
            "original_sign_in": original_in,
            "original_sign_out": original_out,
            "new_sign_in": new_in,
            "new_sign_out": new_out,
            "reason": reason,
            "status": PENDING,
            "requested_by": requester.get("full_name", ""),
            "requested_by_id": requester.get("user_id", ""),
            "requested_at": storage.now_str(),
        })
    return saved["corr_id"]


def _get(corr_id: str) -> dict:
    df = storage.read_table("attendance_corrections")
    rows = df[df["corr_id"] == corr_id]
    if rows.empty:
        raise ValueError("Correction not found.")
    row = rows.iloc[0].to_dict()
    if row["status"] != PENDING:
        raise ValueError(f"This correction was already {row['status'].lower()}.")
    return row


def can_review(corr: dict, reviewer: dict) -> tuple[bool, str]:
    if reviewer.get("role") not in APPROVER_ROLES:
        return False, "Only a manager can approve corrections."
    if reviewer.get("user_id") == corr.get("requested_by_id"):
        return False, "You requested this correction, so someone else must approve it."
    return True, ""


def approve(corr_id: str, reviewer: dict, note: str = "") -> None:
    corr = _get(corr_id)
    ok, why = can_review(corr, reviewer)
    if not ok:
        raise ValueError(why)
    users = storage.read_table("users").set_index("user_id")
    username = users["username"].get(corr["user_id"], "")
    note_text = f"Corrected by {corr_id} (approved by {reviewer.get('full_name', '')})."
    with activity.acting_as(reviewer):
        rec = regular_record(corr["user_id"], corr["date"])
        if rec:
            storage.update_row("attendance", rec["att_id"], {
                "sign_in_time": corr["new_sign_in"],
                "sign_out_time": corr["new_sign_out"],
                "sign_out_method": attendance.METHOD_CORRECTED,
                "note": note_text,
            })
            att_id = rec["att_id"]
        else:
            saved = storage.append_row("attendance", {
                "user_id": corr["user_id"],
                "username": username,
                "date": corr["date"],
                "sign_in_time": corr["new_sign_in"],
                "sign_out_time": corr["new_sign_out"],
                "device": "Correction",
                "session_type": attendance.REGULAR,
                "sign_out_method": attendance.METHOD_CORRECTED,
                "note": note_text,
            })
            att_id = saved["att_id"]
        storage.update_row("attendance_corrections", corr_id, {
            "status": APPROVED, "att_id": att_id,
            "reviewed_by": reviewer.get("full_name", ""),
            "reviewed_by_id": reviewer.get("user_id", ""),
            "reviewed_at": storage.now_str(),
            "review_note": (note or "").strip(),
        })


def reject(corr_id: str, reviewer: dict, note: str = "") -> None:
    corr = _get(corr_id)
    ok, why = can_review(corr, reviewer)
    if not ok:
        raise ValueError(why)
    if not (note or "").strip():
        raise ValueError("Give a short reason for rejecting.")
    with activity.acting_as(reviewer):
        storage.update_row("attendance_corrections", corr_id, {
            "status": REJECTED,
            "reviewed_by": reviewer.get("full_name", ""),
            "reviewed_by_id": reviewer.get("user_id", ""),
            "reviewed_at": storage.now_str(),
            "review_note": note.strip(),
        })


def cancel(corr_id: str, by: dict) -> None:
    corr = _get(corr_id)
    if by.get("user_id") != corr.get("requested_by_id") and by.get("role") not in (config.ROLE_ADMIN, config.ROLE_SUPER_ADMIN):
        raise ValueError("Only the requester or an administrator can cancel this correction.")
    with activity.acting_as(by):
        storage.update_row("attendance_corrections", corr_id, {
            "status": CANCELLED,
            "reviewed_by": by.get("full_name", ""),
            "reviewed_by_id": by.get("user_id", ""),
            "reviewed_at": storage.now_str(),
            "review_note": "Cancelled by requester.",
        })

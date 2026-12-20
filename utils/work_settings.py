"""Working hours and report branding, editable by an administrator in the app.

Stored with storage.write_app_setting, so they work with CSV and PostgreSQL alike.
The defaults below apply until an administrator saves new values.
"""
from __future__ import annotations

from datetime import time

from utils import storage

WORK_HOURS_KEY = "work_hours"
BRANDING_KEY = "report_branding"

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

DEFAULT_WORK_HOURS = {
    "work_days": [0, 1, 2, 3, 4],       # Monday to Friday
    "start_time": "08:00",
    "end_time": "17:00",              # everyone still signed in is signed out at this time
    "late_grace_minutes": 10,         # sign-ins after start + grace are marked late
    "overtime_early_minutes": 15,     # overtime sign-in opens this many minutes early
}

DEFAULT_BRANDING = {
    "watermark_opacity": 0.08,        # 0 = invisible, 1 = solid
}


def parse_hhmm(value: str) -> time:
    text = str(value or "").strip()
    parts = text.split(":")
    if len(parts) < 2:
        raise ValueError(f"'{text}' is not a valid time (use HH:MM).")
    return time(int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0)


def validate_work_hours(data: dict) -> dict:
    """Return a cleaned copy, or raise ValueError with a friendly message."""
    days = sorted({int(d) for d in data.get("work_days", [])})
    if not days or any(d < 0 or d > 6 for d in days):
        raise ValueError("Choose at least one working day.")
    start = parse_hhmm(data.get("start_time"))
    end = parse_hhmm(data.get("end_time"))
    if end <= start:
        raise ValueError("Closing time must be later than the start time.")
    grace = int(data.get("late_grace_minutes", 0))
    early = int(data.get("overtime_early_minutes", 0))
    if not 0 <= grace <= 120:
        raise ValueError("Late grace period must be between 0 and 120 minutes.")
    if not 0 <= early <= 120:
        raise ValueError("Overtime early sign-in must be between 0 and 120 minutes.")
    return {
        "work_days": days,
        "start_time": start.strftime("%H:%M"),
        "end_time": end.strftime("%H:%M"),
        "late_grace_minutes": grace,
        "overtime_early_minutes": early,
    }


def work_hours() -> dict:
    saved = {}
    try:
        saved = storage.read_app_setting(WORK_HOURS_KEY, {}) or {}
    except storage.StorageError:
        saved = {}
    merged = {**DEFAULT_WORK_HOURS, **saved}
    try:
        return validate_work_hours(merged)
    except (ValueError, TypeError):
        return dict(DEFAULT_WORK_HOURS)


def save_work_hours(data: dict) -> dict:
    clean = validate_work_hours(data)
    storage.write_app_setting(WORK_HOURS_KEY, clean)
    return clean


def start_time() -> time:
    return parse_hhmm(work_hours()["start_time"])


def end_time() -> time:
    return parse_hhmm(work_hours()["end_time"])


def is_work_day(d) -> bool:
    return d.weekday() in work_hours()["work_days"]


def describe_hours(settings: dict | None = None) -> str:
    s = settings or work_hours()
    days = s["work_days"]
    if days == list(range(days[0], days[-1] + 1)) and len(days) > 1:
        day_text = f"{DAY_NAMES[days[0]]} to {DAY_NAMES[days[-1]]}"
    else:
        day_text = ", ".join(DAY_NAMES[d] for d in days)
    return f"{day_text}, {s['start_time']} to {s['end_time']}"


def branding() -> dict:
    try:
        saved = storage.read_app_setting(BRANDING_KEY, {}) or {}
    except storage.StorageError:
        saved = {}
    merged = {**DEFAULT_BRANDING, **saved}
    try:
        merged["watermark_opacity"] = min(max(float(merged["watermark_opacity"]), 0.0), 1.0)
    except (TypeError, ValueError):
        merged["watermark_opacity"] = DEFAULT_BRANDING["watermark_opacity"]
    return merged


def save_branding(opacity: float) -> None:
    storage.write_app_setting(BRANDING_KEY, {"watermark_opacity": round(min(max(float(opacity), 0.0), 1.0), 2)})

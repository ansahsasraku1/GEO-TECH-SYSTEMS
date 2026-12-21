"""Attendance logic. All data access goes through utils/storage.py.

Rules (working hours are set by an administrator, see utils/work_settings.py):
  * One regular session per person per working day. Staff may sign out early.
    Anyone still signed in at closing time is signed out automatically AT closing time.
  * Overtime must be scheduled by an administrator, for chosen workers. It can be
    created ahead of time or on the day, even while the window is already running.
    Workers sign in for it; nobody signs out of overtime: it ends automatically at
    the scheduled end time.
  * Overtime is counted from the latest of: the scheduled start, the moment the
    administrator created it, and the worker's own sign-in.

Streamlit has no background timer, so automatic sign-outs are applied the next time
anybody uses the app (``close_expired_sessions``). The recorded sign-out time is the
closing time itself, so hours are correct no matter when that happens.
"""
import calendar
import math
import time as _time
from datetime import date, datetime, timedelta

import pandas as pd

import config
from utils import activity, storage, work_settings

REGULAR = "Regular"
OVERTIME = "Overtime"
METHOD_MANUAL = "Manual"
METHOD_AUTO = "Auto"
METHOD_CORRECTED = "Corrected"

HISTORY_COLUMNS = [
    "Date", "Day", "Status", "Sign in", "Sign out", "Signed out by",
    "Late (min)", "Hours", "Overtime (h)", "Note",
]

_FMT = "%H:%M:%S"
_CLOSE_INTERVAL_SECONDS = 60          # automatic sign-outs are checked at most once a minute
_last_close = 0.0


# ---------- small helpers ----------
def _work_days() -> list:
    return work_settings.work_hours()["work_days"]


def _t(value) -> str:
    """Normalise a time to HH:MM:SS ("" stays "")."""
    text = str(value or "").strip()
    if not text:
        return ""
    return work_settings.parse_hhmm(text).strftime(_FMT)


def _dt(day: str, t: str) -> datetime:
    return datetime.strptime(f"{day} {_t(t)}", f"%Y-%m-%d {_FMT}")


def _hours_between(day: str, t_in: str, t_out: str):
    try:
        a, b = _dt(day, t_in), _dt(day, t_out)
    except ValueError:
        return None
    return max((b - a).total_seconds(), 0) / 3600


def _fmt_hm(hours: float) -> str:
    minutes = int(round(hours * 60))
    return f"{minutes // 60}h {minutes % 60:02d}m"


def _now_naive() -> datetime:
    return storage.now().replace(tzinfo=None, microsecond=0)


def is_regular(row) -> bool:
    return str(row.get("session_type", "") or "") in ("", REGULAR)


def _finite_number(value, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


# ---------- geofence ----------
def distance_between_m(latitude, longitude, office_latitude, office_longitude) -> float:
    """Return great-circle distance between two WGS84 coordinates in metres."""
    latitude = _finite_number(latitude, "Latitude")
    longitude = _finite_number(longitude, "Longitude")
    office_latitude = _finite_number(office_latitude, "Office latitude")
    office_longitude = _finite_number(office_longitude, "Office longitude")
    if not -90 <= latitude <= 90 or not -90 <= office_latitude <= 90:
        raise ValueError("Latitude must be between -90 and 90 degrees.")
    if not -180 <= longitude <= 180 or not -180 <= office_longitude <= 180:
        raise ValueError("Longitude must be between -180 and 180 degrees.")

    lat1, lat2 = math.radians(latitude), math.radians(office_latitude)
    delta_lat = lat2 - lat1
    delta_lon = math.radians(office_longitude - longitude)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 6_371_008.8 * 2 * math.asin(math.sqrt(min(1.0, haversine)))


def check_geofence(latitude, longitude, accuracy_m, office_latitude, office_longitude, radius_m=100):
    """Require the reported position and its accuracy radius to fit inside the fence."""
    accuracy_m = _finite_number(accuracy_m, "Location accuracy")
    radius_m = _finite_number(radius_m, "Geofence radius")
    if accuracy_m < 0:
        raise ValueError("Location accuracy cannot be negative.")
    if radius_m <= 0:
        raise ValueError("Geofence radius must be greater than zero.")

    distance = distance_between_m(latitude, longitude, office_latitude, office_longitude)
    if distance + accuracy_m > radius_m:
        if distance > radius_m:
            return False, distance, (
                f"You are about {distance:,.0f} m from the office. Attendance can only be "
                f"signed within {radius_m:,.0f} m."
            )
        # Inside the area, but the device cannot say precisely enough where it is.
        return False, distance, (
            f"Your location is not precise enough (accurate to ±{accuracy_m:,.0f} m; it must be "
            f"within {radius_m:,.0f} m of the office). Sign in on your phone with location turned "
            "on, or step near a window and try again."
        )
    return True, distance, "Your location is within the attendance area."


# ---------- overtime lookups ----------
def _overtime_tables():
    ot = storage.read_table("overtime")
    staff = storage.read_table("overtime_staff")
    return ot, staff


def overtime_window(ot_row) -> tuple[datetime, datetime]:
    return _dt(ot_row["date"], ot_row["start_time"]), _dt(ot_row["date"], ot_row["end_time"])


def overtime_counts_from(ot_row) -> datetime:
    """Overtime cannot be counted from before the administrator created it."""
    start, _ = overtime_window(ot_row)
    try:
        created = datetime.strptime(str(ot_row.get("created_at", ""))[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        created = start
    return max(start, created)


def assigned_user_ids(ot_id: str, staff: pd.DataFrame | None = None) -> list:
    staff = storage.read_table("overtime_staff") if staff is None else staff
    rows = staff[(staff["ot_id"] == ot_id) & (staff["active"] == "Yes")]
    return rows["user_id"].tolist()


def overtime_for_user(user_id: str, *, from_date: str | None = None) -> list:
    """Scheduled overtime windows this person is approved for, from a date onwards."""
    ot, staff = _overtime_tables()
    if ot.empty:
        return []
    mine = staff[(staff["user_id"] == user_id) & (staff["active"] == "Yes")]["ot_id"]
    rows = ot[ot["ot_id"].isin(mine) & (ot["status"] == "Scheduled")]
    if from_date:
        rows = rows[rows["date"] >= from_date]
    rows = rows.sort_values(["date", "start_time"])
    return rows.to_dict("records")


def open_overtime_now(user_id: str, now: datetime | None = None) -> dict | None:
    """The overtime window this person may sign in to right now, if any."""
    now = now or _now_naive()
    early = timedelta(minutes=work_settings.work_hours()["overtime_early_minutes"])
    for ot in overtime_for_user(user_id, from_date=now.date().isoformat()):
        start, end = overtime_window(ot)
        if start - early <= now < end:
            return ot
    return None


def overtime_record(user_id: str, ot_id: str):
    df = storage.read_table("attendance")
    rows = df[(df["user_id"] == user_id) & (df["overtime_id"] == ot_id)]
    return None if rows.empty else rows.iloc[0].to_dict()


# ---------- automatic sign-out ----------
def close_expired_sessions(force: bool = False, now: datetime | None = None) -> int:
    """Sign out every session whose closing time has passed. Returns how many were closed."""
    global _last_close
    if not force and now is None and _time.time() - _last_close < _CLOSE_INTERVAL_SECONDS:
        return 0
    _last_close = _time.time()
    now = now or _now_naive()

    att = storage.read_table("attendance")
    open_rows = att[att["sign_out_time"].astype(str).str.strip() == ""]
    if open_rows.empty:
        return 0

    closing = work_settings.end_time().strftime(_FMT)
    ot, staff = _overtime_tables()
    ot_map = ot.set_index("ot_id").to_dict("index") if not ot.empty else {}
    closed = 0
    with activity.acting_as(activity.SYSTEM):
        for row in open_rows.to_dict("records"):
            day = row["date"]
            sign_in = _t(row["sign_in_time"]) or closing
            note = ""
            if is_regular(row):
                close_at = _dt(day, closing)
                if _dt(day, sign_in) > close_at:      # signed in after closing (old data)
                    close_at = _dt(day, sign_in)
                if now < close_at:
                    continue
                out_time = close_at.strftime(_FMT)
                note = f"Signed out automatically at closing time ({closing[:5]})."
            else:
                ot_row = ot_map.get(row["overtime_id"])
                if ot_row is None:
                    out_time, note = sign_in, "Overtime record no longer exists."
                else:
                    ot_row = {**ot_row, "ot_id": row["overtime_id"]}
                    _, end = overtime_window(ot_row)
                    cancelled = ot_row["status"] != "Scheduled"
                    removed = row["user_id"] not in assigned_user_ids(row["overtime_id"], staff)
                    if cancelled or removed:
                        stop = min(now, end)
                        out_time = max(stop, _dt(day, sign_in)).strftime(_FMT)
                        note = ("Overtime cancelled by administrator." if cancelled
                                else "Removed from overtime by administrator.")
                    elif now >= end:
                        out_time = end.strftime(_FMT)
                        note = f"Overtime ended at {out_time[:5]}."
                    else:
                        continue
            storage.update_row("attendance", row["att_id"], {
                "sign_out_time": out_time,
                "sign_out_method": METHOD_AUTO,
                "note": note,
                "username": row.get("username", ""),
            })
            closed += 1
    return closed


# ---------- records ----------
def today_record(user_id: str):
    """Today's regular attendance row for this user, or None."""
    close_expired_sessions()
    df = storage.read_table("attendance")
    rows = df[(df["user_id"] == user_id) & (df["date"] == storage.today_str())]
    rows = rows[rows.apply(is_regular, axis=1)] if not rows.empty else rows
    return None if rows.empty else rows.iloc[0].to_dict()


def _location_fields(prefix: str, distance_m, accuracy_m) -> dict:
    return {
        f"{prefix}_distance_m": round(float(distance_m), 1),
        f"{prefix}_accuracy_m": round(float(accuracy_m), 1),
    }


def sign_in(user: dict, distance_m: float, accuracy_m: float, device: str):
    """Sign in for overtime if an approved window is open now, otherwise for the workday.

    Returns (ok, message).
    """
    close_expired_sessions(force=True)
    now = _now_naive()
    ot = open_overtime_now(user["user_id"], now)
    if ot and overtime_record(user["user_id"], ot["ot_id"]) is None:
        return sign_in_overtime(user, ot, distance_m, accuracy_m, device, now=now)
    return _sign_in_regular(user, distance_m, accuracy_m, device, now, pending_ot=ot)


def _sign_in_regular(user, distance_m, accuracy_m, device, now, pending_ot=None):
    hours = work_settings.work_hours()
    rec = today_record(user["user_id"])
    if rec:
        if rec["sign_out_time"]:
            extra = ""
            if pending_ot:
                extra = " Your overtime sign-in is already recorded."
            return False, (f"You already signed in and out today "
                           f"({rec['sign_in_time']} to {rec['sign_out_time']}).{extra}")
        return False, f"You already signed in today at {rec['sign_in_time']}."
    if pending_ot:
        return False, "You are already signed in for today's overtime."
    if now.weekday() not in hours["work_days"]:
        return False, ("Today is not a working day. If you are working overtime, "
                       "ask an administrator to schedule it for you.")
    closing = work_settings.end_time()
    if now.time() >= closing:
        return False, (f"Work hours ended at {closing:%H:%M}. If you are working overtime, "
                       "ask an administrator to schedule it for you.")
    t = now.strftime(_FMT)
    with activity.acting_as(user):
        storage.append_row("attendance", {
            "user_id": user["user_id"],
            "username": user["username"],
            "date": now.date().isoformat(),
            "sign_in_time": t,
            "device": device,
            "session_type": REGULAR,
            **_location_fields("sign_in", distance_m, accuracy_m),
        })
    late = late_minutes(t)
    late_text = f" You are {late} minutes late." if late else ""
    return True, f"Signed in at {t}.{late_text} Have a good day!"


def sign_in_overtime(user, ot, distance_m, accuracy_m, device, now=None):
    now = now or _now_naive()
    start, end = overtime_window(ot)
    early = timedelta(minutes=work_settings.work_hours()["overtime_early_minutes"])
    if user["user_id"] not in assigned_user_ids(ot["ot_id"]):
        return False, "You are not on the approved list for this overtime."
    if ot["status"] != "Scheduled":
        return False, "This overtime was cancelled."
    if not (start - early <= now < end):
        return False, f"Overtime sign-in is open from {(start - early):%H:%M} to {end:%H:%M}."
    if overtime_record(user["user_id"], ot["ot_id"]) is not None:
        return False, "You already signed in for this overtime."
    counts_from = max(overtime_counts_from(ot), now)
    t = now.strftime(_FMT)
    with activity.acting_as(user):
        storage.append_row("attendance", {
            "user_id": user["user_id"],
            "username": user["username"],
            "date": ot["date"],
            "sign_in_time": t,
            "device": device,
            "session_type": OVERTIME,
            "overtime_id": ot["ot_id"],
            "effective_start": counts_from.strftime(_FMT),
            **_location_fields("sign_in", distance_m, accuracy_m),
        })
    return True, (f"Signed in for overtime at {t}. Overtime counts from "
                  f"{counts_from:%H:%M} and ends automatically at {end:%H:%M}. "
                  "You do not need to sign out.")


def sign_out(user: dict, distance_m: float, accuracy_m: float, device: str):
    """Manual sign-out of the regular workday (early leave is allowed). Returns (ok, message)."""
    close_expired_sessions(force=True)
    rec = today_record(user["user_id"])
    if rec is None:
        ot = open_overtime_now(user["user_id"])
        if ot and overtime_record(user["user_id"], ot["ot_id"]):
            _, end = overtime_window(ot)
            return False, f"Overtime does not need a sign-out. It ends automatically at {end:%H:%M}."
        return False, "You have not signed in today."
    if rec["sign_out_time"]:
        how = " (automatically at closing time)" if rec.get("sign_out_method") == METHOD_AUTO else ""
        return False, f"You already signed out today at {rec['sign_out_time']}{how}."
    now = _now_naive()
    t = now.strftime(_FMT)
    closing = work_settings.end_time()
    early = now.time() < closing
    with activity.acting_as(user):
        storage.update_row("attendance", rec["att_id"], {
            "sign_out_time": t,
            "sign_out_method": METHOD_MANUAL,
            "note": "Left early." if early else "",
            "username": rec.get("username", ""),
            **_location_fields("sign_out", distance_m, accuracy_m),
        })
    hours = _hours_between(rec["date"], rec["sign_in_time"], t)
    worked = f" Time worked today: {_fmt_hm(hours)}." if hours is not None else ""
    return True, f"Signed out at {t}.{worked} See you next time!"


def late_minutes(sign_in_time: str) -> int:
    """Minutes after the official start, or 0 if within the grace period."""
    if not sign_in_time:
        return 0
    hours = work_settings.work_hours()
    start = datetime.combine(date.today(), work_settings.parse_hhmm(hours["start_time"]))
    actual = datetime.combine(date.today(), work_settings.parse_hhmm(sign_in_time))
    minutes = int((actual - start).total_seconds() // 60)
    return minutes if minutes > hours["late_grace_minutes"] else 0


def overtime_hours(row) -> float:
    if not row.get("sign_out_time"):
        return 0.0
    start = row.get("effective_start") or row.get("sign_in_time")
    return _hours_between(row["date"], start, row["sign_out_time"]) or 0.0


# ---------- scheduling overtime (administrator) ----------
def _check_overtime_inputs(day: date, start, end, user_ids, exclude_ot: str = ""):
    if end <= start:
        raise ValueError("Overtime must end after it starts.")
    now = _now_naive()
    end_dt = datetime.combine(day, end)
    if end_dt <= now:
        raise ValueError("This overtime would already be over. Choose a later end time or date.")
    if not user_ids:
        raise ValueError("Select at least one worker for the overtime.")
    hours = work_settings.work_hours()
    if day.weekday() in hours["work_days"]:
        w_start, w_end = work_settings.start_time(), work_settings.end_time()
        if start < w_end and end > w_start:
            raise ValueError(
                f"{day:%A} is a working day ({hours['start_time']}–{hours['end_time']}). "
                "Overtime must be outside normal working hours."
            )
    # A worker cannot be booked on two overtime windows at the same time.
    ot, staff = _overtime_tables()
    same_day = ot[(ot["date"] == day.isoformat()) & (ot["status"] == "Scheduled")
                  & (ot["ot_id"] != exclude_ot)]
    users = storage.read_table("users").set_index("user_id")["full_name"].to_dict()
    for other in same_day.to_dict("records"):
        o_start = work_settings.parse_hhmm(other["start_time"])
        o_end = work_settings.parse_hhmm(other["end_time"])
        if start < o_end and end > o_start:
            clash = set(assigned_user_ids(other["ot_id"], staff)) & set(user_ids)
            if clash:
                names = ", ".join(sorted(users.get(u, u) for u in clash))
                raise ValueError(
                    f"{names} already {'has' if len(clash) == 1 else 'have'} overtime "
                    f"{other['ot_id']} ({o_start:%H:%M}–{o_end:%H:%M}) at that time."
                )


def create_overtime(day: date, start, end, reason: str, user_ids: list, creator: dict) -> str:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("Give a reason for the overtime.")
    _check_overtime_inputs(day, start, end, user_ids)
    now = storage.now_str()
    with activity.acting_as(creator):
        saved = storage.append_row("overtime", {
            "date": day.isoformat(),
            "start_time": start.strftime(_FMT),
            "end_time": end.strftime(_FMT),
            "reason": reason,
            "status": "Scheduled",
            "created_by": creator.get("full_name", ""),
            "created_at": now,
        })
        for uid in dict.fromkeys(user_ids):
            storage.append_row("overtime_staff", {
                "ot_id": saved["ot_id"], "user_id": uid, "active": "Yes",
                "added_by": creator.get("full_name", ""), "added_at": now,
            })
    return saved["ot_id"]


def update_overtime_staff(ot_id: str, user_ids: list, by: dict) -> tuple[int, int]:
    """Make the approved list exactly ``user_ids``. Returns (added, removed)."""
    ot = storage.read_table("overtime")
    row = ot[ot["ot_id"] == ot_id]
    if row.empty:
        raise ValueError("Overtime not found.")
    row = row.iloc[0].to_dict()
    if row["status"] != "Scheduled":
        raise ValueError("This overtime was cancelled.")
    _, end = overtime_window(row)
    if _now_naive() >= end:
        raise ValueError("This overtime has already ended.")
    start_t = work_settings.parse_hhmm(row["start_time"])
    end_t = work_settings.parse_hhmm(row["end_time"])
    _check_overtime_inputs(date.fromisoformat(row["date"]), start_t, end_t, user_ids, exclude_ot=ot_id)

    staff = storage.read_table("overtime_staff")
    mine = staff[staff["ot_id"] == ot_id]
    wanted = set(user_ids)
    now = storage.now_str()
    added = removed = 0
    with activity.acting_as(by):
        for rec in mine.to_dict("records"):
            if rec["user_id"] in wanted and rec["active"] != "Yes":
                storage.update_row("overtime_staff", rec["assign_id"], {
                    "active": "Yes", "added_by": by.get("full_name", ""), "added_at": now,
                    "removed_by": "", "removed_at": "",
                })
                added += 1
            elif rec["user_id"] not in wanted and rec["active"] == "Yes":
                storage.update_row("overtime_staff", rec["assign_id"], {
                    "active": "No", "removed_by": by.get("full_name", ""), "removed_at": now,
                })
                removed += 1
        existing = set(mine["user_id"])
        for uid in wanted - existing:
            storage.append_row("overtime_staff", {
                "ot_id": ot_id, "user_id": uid, "active": "Yes",
                "added_by": by.get("full_name", ""), "added_at": now,
            })
            added += 1
    close_expired_sessions(force=True)
    return added, removed


def cancel_overtime(ot_id: str, by: dict) -> None:
    with activity.acting_as(by):
        if not storage.update_row("overtime", ot_id, {
            "status": "Cancelled", "cancelled_by": by.get("full_name", ""),
            "cancelled_at": storage.now_str(),
        }):
            raise ValueError("Overtime not found.")
    close_expired_sessions(force=True)


# ---------- history & reports ----------
def month_ranges(n: int = 6) -> list:
    """Last n months as (label, first_day, last_day), newest first."""
    today = storage.now().date()
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        first = date(y, m, 1)
        last = date(y, m, calendar.monthrange(y, m)[1])
        out.append((first.strftime("%B %Y"), first, last))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return out


def _created_date(urow, fallback: date) -> date:
    try:
        return date.fromisoformat(str(urow.get("created_at", ""))[:10])
    except ValueError:
        return fallback


def _day_rows(user_row: dict, att: pd.DataFrame, start: date, end: date,
              work_days: list, closing: str) -> list:
    """One dict per day for one person (never future days)."""
    today = storage.now().date()
    mine = att[att["user_id"] == user_row["user_id"]]
    regular = {r["date"]: r for r in mine.to_dict("records") if is_regular(r)}
    overtime = {}
    for r in mine.to_dict("records"):
        if not is_regular(r):
            overtime.setdefault(r["date"], []).append(r)

    rows = []
    d = max(start, _created_date(user_row, start))
    last = min(end, today)
    while d <= last:
        key = d.isoformat()
        rec = regular.get(key)
        workday = d.weekday() in work_days
        t_in = t_out = by = note = ""
        hours = None
        late = 0
        flags = []
        if rec:
            t_in, t_out = rec["sign_in_time"], rec["sign_out_time"]
            late = late_minutes(t_in)
            method = rec.get("sign_out_method", "")
            by = {"Auto": "System (closing time)", "Corrected": "Correction",
                  "Manual": "Self"}.get(method, "Self" if t_out else "")
            note = rec.get("note", "")
            if t_out:
                h = _hours_between(key, t_in, t_out)
                hours = round(h, 2) if h is not None else None
                if late:
                    flags.append("Late")
                if method == METHOD_MANUAL and _t(t_out) < closing:
                    flags.append("Early leave")
                status = " · ".join(flags) or "Present"
            elif d == today:
                status = "Signed in" + (" · Late" if late else "")
            else:
                status = "No sign-out"
        elif d == today:
            status = "Not in yet" if workday else "Day off"
        elif workday:
            status = "Absent"
        else:
            status = "Day off"
        ot_hours = sum(overtime_hours(r) for r in overtime.get(key, []))
        if ot_hours and status in ("Absent", "Day off"):
            status = "Overtime only"
        if overtime.get(key) and any(not r["sign_out_time"] for r in overtime[key]):
            note = (note + " " if note else "") + "On overtime now."
        rows.append({
            "Date": key, "Day": d.strftime("%A"), "Status": status,
            "Sign in": t_in, "Sign out": t_out, "Signed out by": by,
            "Late (min)": late or None, "Hours": hours,
            "Overtime (h)": round(ot_hours, 2) if ot_hours else None, "Note": note,
        })
        d += timedelta(days=1)
    return rows


def history(user_id: str, start: date, end: date) -> pd.DataFrame:
    """One row per day from start to end, newest first."""
    close_expired_sessions()
    users = storage.read_table("users")
    urow = users[users["user_id"] == user_id]
    user_row = urow.iloc[0].to_dict() if not urow.empty else {"user_id": user_id}
    att = storage.read_table("attendance")
    hours = work_settings.work_hours()
    rows = _day_rows(user_row, att, start, end, hours["work_days"],
                     work_settings.end_time().strftime(_FMT))
    if not rows:
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    df = pd.DataFrame(rows[::-1], columns=HISTORY_COLUMNS)
    for col in ("Hours", "Overtime (h)", "Late (min)"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def summarize(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"present": 0, "absent": 0, "late": 0, "early": 0, "auto": 0,
                "hours": 0.0, "overtime": 0.0}
    status = df["Status"].fillna("")
    present = status.str.contains("Present|Late|Early leave|Signed in|No sign-out", regex=True)
    return {
        "present": int(present.sum()),
        "absent": int((status == "Absent").sum()),
        "late": int(status.str.contains("Late").sum()),
        "early": int(status.str.contains("Early leave").sum()),
        "auto": int(df["Signed out by"].fillna("").str.startswith("System").sum()),
        "hours": float(df["Hours"].fillna(0).sum()),
        "overtime": float(df["Overtime (h)"].fillna(0).sum()),
    }


def team_report(start: date, end: date, departments=None, include_admin: bool = False):
    """(summary_df, detail_df) for all active staff between two dates."""
    close_expired_sessions()
    users = storage.read_table("users")
    users = users[users["active"].str.lower() == "yes"]
    if not include_admin:
        users = users[~users["role"].isin([config.ROLE_ADMIN, config.ROLE_SUPER_ADMIN])]
    if departments:
        users = users[users["department"].replace("", config.DEPARTMENT_UNASSIGNED).isin(departments)]
    att = storage.read_table("attendance")
    hours = work_settings.work_hours()
    closing = work_settings.end_time().strftime(_FMT)
    summary, detail = [], []
    for u in users.sort_values("full_name").to_dict("records"):
        rows = _day_rows(u, att, start, end, hours["work_days"], closing)
        df = pd.DataFrame(rows, columns=HISTORY_COLUMNS)
        for col in ("Hours", "Overtime (h)", "Late (min)"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        s = summarize(df)
        summary.append({
            "Name": u["full_name"],
            "Department": u["department"] or config.DEPARTMENT_UNASSIGNED,
            "Role": u["role"],
            "Present": s["present"], "Absent": s["absent"], "Late": s["late"],
            "Early leave": s["early"], "Auto sign-out": s["auto"],
            "Hours": round(s["hours"], 2), "Overtime (h)": round(s["overtime"], 2),
        })
        for r in rows:
            detail.append({"Name": u["full_name"], **r})
    summary_cols = ["Name", "Department", "Role", "Present", "Absent", "Late",
                    "Early leave", "Auto sign-out", "Hours", "Overtime (h)"]
    return (pd.DataFrame(summary, columns=summary_cols),
            pd.DataFrame(detail, columns=["Name", *HISTORY_COLUMNS]))


def for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Copy for on-screen tables: empty numbers show as blank instead of 'None'."""
    out = df.copy()
    for col in ("Late (min)", "Hours", "Overtime (h)"):
        if col in out.columns:
            out[col] = out[col].map(
                lambda v: "" if pd.isna(v) else (f"{int(v)}" if col == "Late (min)" else f"{v:.2f}")
            )
    return out.fillna("")

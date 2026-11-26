"""Attendance logic. All data access goes through utils/storage.py."""
import calendar
from datetime import date, datetime
import math

import pandas as pd

import config
from utils import storage

HISTORY_COLUMNS = ["Date", "Day", "Status", "Sign in", "Sign out", "Hours"]


def _work_days() -> list:
    """Working days of the week, Monday=0 ... Sunday=6. Change with WORK_DAYS in config.py."""
    return getattr(config, "WORK_DAYS", [0, 1, 2, 3, 4])


def _hours_between(day: str, t_in: str, t_out: str):
    try:
        a = datetime.strptime(f"{day} {t_in}", "%Y-%m-%d %H:%M:%S")
        b = datetime.strptime(f"{day} {t_out}", "%Y-%m-%d %H:%M:%S")
        return max((b - a).total_seconds(), 0) / 3600
    except ValueError:
        return None


def _finite_number(value, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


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


def check_geofence(
    latitude,
    longitude,
    accuracy_m,
    office_latitude,
    office_longitude,
    radius_m=100,
):
    """Require the reported position and its accuracy radius to fit inside the fence."""
    accuracy_m = _finite_number(accuracy_m, "Location accuracy")
    radius_m = _finite_number(radius_m, "Geofence radius")
    if accuracy_m < 0:
        raise ValueError("Location accuracy cannot be negative.")
    if radius_m <= 0:
        raise ValueError("Geofence radius must be greater than zero.")

    distance = distance_between_m(latitude, longitude, office_latitude, office_longitude)
    if distance + accuracy_m > radius_m:
        return False, distance, "Your location is outside the confirmed attendance area."
    return True, distance, "Your location is within the attendance area."


def today_record(user_id: str):
    """Today's attendance row for this user, or None."""
    df = storage.read_table("attendance")
    rows = df[(df["user_id"] == user_id) & (df["date"] == storage.today_str())]
    return None if rows.empty else rows.iloc[0].to_dict()


def sign_in(user: dict, distance_m: float, accuracy_m: float, device: str):
    """Returns (ok, message)."""
    rec = today_record(user["user_id"])
    if rec:
        if rec["sign_out_time"]:
            return False, (f"You already signed in and out today "
                           f"({rec['sign_in_time']} to {rec['sign_out_time']}).")
        return False, f"You already signed in today at {rec['sign_in_time']}."
    t = storage.now().strftime("%H:%M:%S")
    storage.append_row("attendance", {
        "user_id": user["user_id"],
        "username": user["username"],
        "date": storage.today_str(),
        "sign_in_time": t,
        "sign_in_ip": "",
        "device": device,
        "sign_in_distance_m": round(distance_m, 1),
        "sign_in_accuracy_m": round(accuracy_m, 1),
    })
    return True, f"Signed in at {t}. Have a good day!"


def sign_out(user: dict, distance_m: float, accuracy_m: float, device: str):
    """Returns (ok, message)."""
    rec = today_record(user["user_id"])
    if rec is None:
        return False, "You have not signed in today."
    if rec["sign_out_time"]:
        return False, f"You already signed out today at {rec['sign_out_time']}."
    t = storage.now().strftime("%H:%M:%S")
    storage.update_row("attendance", rec["att_id"], {
        "sign_out_time": t,
        "sign_out_ip": "",
        "sign_out_distance_m": round(distance_m, 1),
        "sign_out_accuracy_m": round(accuracy_m, 1),
    })
    hours = _hours_between(rec["date"], rec["sign_in_time"], t)
    worked = ""
    if hours is not None:
        worked = f" Time worked today: {int(hours)}h {int((hours % 1) * 60)}m."
    return True, f"Signed out at {t}.{worked} See you next time!"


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


def history(user_id: str, start: date, end: date) -> pd.DataFrame:
    """One row per day from start to end (never future days): came, did not come, day off."""
    today = storage.now().date()
    users = storage.read_table("users")
    urow = users[users["user_id"] == user_id]
    created = start
    if not urow.empty:
        try:
            created = date.fromisoformat(str(urow.iloc[0]["created_at"])[:10])
        except ValueError:
            pass

    att = storage.read_table("attendance")
    att = att[att["user_id"] == user_id]
    by_date = {r["date"]: r for r in att.to_dict("records")}

    rows = []
    d = max(start, created)
    last = min(end, today)
    while d <= last:
        key = d.isoformat()
        rec = by_date.get(key)
        workday = d.weekday() in _work_days()
        t_in = t_out = hours = ""
        if rec:
            t_in, t_out = rec["sign_in_time"], rec["sign_out_time"]
            if t_out:
                status = "Present"
                h = _hours_between(key, t_in, t_out)
                hours = round(h, 2) if h is not None else ""
            elif d == today:
                status = "Signed in"
            else:
                status = "No sign-out"
        elif d == today:
            status = "Not in yet" if workday else "Day off"
        elif workday:
            status = "Absent"
        else:
            status = "Day off"
        rows.append({
            "Date": key, "Day": d.strftime("%A"), "Status": status,
            "Sign in": t_in, "Sign out": t_out, "Hours": hours,
        })
        d = date.fromordinal(d.toordinal() + 1)

    if not rows:
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    history_df = pd.DataFrame(rows[::-1], columns=HISTORY_COLUMNS)
    history_df["Hours"] = pd.to_numeric(history_df["Hours"], errors="coerce")
    return history_df
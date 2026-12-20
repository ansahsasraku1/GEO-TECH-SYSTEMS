import streamlit as st

import config
from utils import attendance, attendance_qr, auth, geolocation, storage, work_settings

st.title("Sign Attendance")
st.caption(
    "Allow location access, then sign in or out. Attendance is accepted only within "
    f"{config.ATTENDANCE_RADIUS_METERS:g} m of the configured office coordinates."
)
_hours = work_settings.work_hours()
st.info(
    f"**Working hours:** {work_settings.describe_hours(_hours)}. You may sign out early; "
    f"anyone still signed in at {_hours['end_time']} is signed out automatically. "
    "**Overtime:** if an administrator approved you for overtime, press **Sign In** during "
    "the overtime window. Overtime ends automatically, so there is no sign-out.",
    icon=":material/schedule:",
)

with st.expander("Attendance QR code", expanded=False):
    attendance_qr.render_attendance_qr()

if config.OFFICE_LATITUDE is None or config.OFFICE_LONGITUDE is None:
    st.error(
        "Attendance location has not been configured. "
        "Set OFFICE_LATITUDE and OFFICE_LONGITUDE in config.py."
    )
    st.stop()

try:
    attendance.check_geofence(
        config.OFFICE_LATITUDE,
        config.OFFICE_LONGITUDE,
        0,
        config.OFFICE_LATITUDE,
        config.OFFICE_LONGITUDE,
        config.ATTENDANCE_RADIUS_METERS,
    )
except ValueError as exc:
    st.error(f"Invalid attendance geofence configuration: {exc}")
    st.stop()

st.subheader("Verify your location")
location_result = geolocation.capture_location(key="attendance_location_capture")
location = getattr(location_result, "location", None)
location_error = getattr(location_result, "error", "")

if location_error:
    st.error(location_error)

reading, location_message = geolocation.attendance_reading(
    location,
    config.OFFICE_LATITUDE,
    config.OFFICE_LONGITUDE,
    config.ATTENDANCE_RADIUS_METERS,
)
if reading:
    st.success(location_message)
else:
    st.info(location_message)

current = auth.current_user()
with st.form("attendance_form", clear_on_submit=False):
    username = st.text_input("Username", value=current["username"] if current else "")
    pin = st.text_input("PIN", type="password", max_chars=config.PIN_MAX_LENGTH)
    c1, c2 = st.columns(2)
    do_in = c1.form_submit_button("Sign In", type="primary", disabled=reading is None,
                                  icon=":material/login:", width="stretch")
    do_out = c2.form_submit_button("Sign Out", disabled=reading is None,
                                   icon=":material/logout:", width="stretch")

if current:
    upcoming = attendance.overtime_for_user(current["user_id"], from_date=storage.today_str())
    for ot in upcoming[:3]:
        st.success(
            f"Overtime approved for you: **{ot['date']} {ot['start_time'][:5]}–{ot['end_time'][:5]}**"
            f" · {ot['reason']}",
            icon=":material/more_time:",
        )

if do_in or do_out:
    try:
        worker = auth.authenticate(username, pin)
        if worker is None:
            st.error("Wrong username or PIN, or the account is inactive.")
        else:
            distance_m, accuracy_m = reading
            device = geolocation.device_type()
            if do_in:
                ok, message = attendance.sign_in(worker, distance_m, accuracy_m, device)
            else:
                ok, message = attendance.sign_out(worker, distance_m, accuracy_m, device)
            if ok:
                st.success(f"{worker['full_name']}: {message}")
            else:
                st.warning(f"{worker['full_name']}: {message}")
    except storage.StorageError as exc:
        st.error(str(exc))

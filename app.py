import streamlit as st

import config
from reminders import render_global_reminder_status
from styles import apply_theme
from utils import attendance, attendance_qr, auth, geolocation, storage, ui
from ui_components import render_company_footer, render_hero_banner, render_tile_grid

st.set_page_config(
    page_title=config.COMPANY_NAME,
    page_icon=config.PAGE_ICON,
    layout="wide",
    initial_sidebar_state="collapsed",
)
apply_theme()


@st.cache_resource
def _init_storage():
    storage.init_storage()
    return True


@st.dialog("Staff Login")
def _show_login_dialog():
    location = None
    location_error = ""
    if config.OFFICE_LATITUDE is not None and config.OFFICE_LONGITUDE is not None:
        location_result = geolocation.capture_location(key="login_attendance_location")
        location = getattr(location_result, "location", None)
        location_error = getattr(location_result, "error", "")
        reading, location_message = geolocation.attendance_reading(
            location,
            config.OFFICE_LATITUDE,
            config.OFFICE_LONGITUDE,
            config.ATTENDANCE_RADIUS_METERS,
        )
        if reading:
            st.success(f"{location_message} Signing in after successful login.")
        elif location_error:
            st.warning(f"Attendance will be skipped: {location_error}")
        else:
            st.info(f"Attendance will be checked automatically: {location_message}")
    else:
        reading = None
        location_message = "Office coordinates are not configured."
        st.warning("App login will work, but automatic attendance is unavailable until office coordinates are set.")

    with st.form("login_form"):
        username = st.text_input("Username")
        pin = st.text_input("PIN", type="password", max_chars=config.PIN_MAX_LENGTH)
        login_col, cancel_col = st.columns(2)
        submitted = login_col.form_submit_button("Log in", type="primary")
        cancel = cancel_col.form_submit_button("Cancel")
    if cancel:
        st.session_state["open_login_dialog"] = False
        st.rerun(scope="app")
    if submitted:
        try:
            user = auth.login(username, pin)
        except storage.StorageError as e:
            st.error(str(e))
        else:
            if user:
                st.session_state["open_login_dialog"] = False
                if reading:
                    distance_m, accuracy_m = reading
                    try:
                        ok, message = attendance.sign_in(
                            user,
                            distance_m,
                            accuracy_m,
                            geolocation.device_type(),
                        )
                        st.session_state["login_attendance_flash"] = (
                            "success" if ok else "warning",
                            f"{message} {location_message}",
                        )
                    except storage.StorageError as e:
                        st.session_state["login_attendance_flash"] = (
                            "warning",
                            f"Login succeeded, but attendance could not be saved: {e}",
                        )
                else:
                    reason = location_error or location_message
                    st.session_state["login_attendance_flash"] = (
                        "warning",
                        f"Login succeeded; attendance was not recorded. {reason}",
                    )
                st.rerun(scope="app")
            else:
                st.error("Wrong username or PIN, or the account is inactive.")


def _request_login_dialog():
    st.session_state["open_login_dialog"] = True
    st.rerun(scope="app")


# ---------- Pages defined in this file ----------
def login_page():
    st.caption("Staff can sign in using the button on the banner.")
    with st.expander("Staff Attendance QR code", expanded=False):
        attendance_qr.render_attendance_qr()
    render_company_footer(config.COMPANY_NAME)


def _navigation_items(current, pages):
    if current is None:
        specs = [{
            "key": "login",
            "label": "Staff Login",
            "on_click": _request_login_dialog,
        }]
        keys = config.PUBLIC_PAGES
    else:
        specs = []
        keys = config.ROLE_PAGES.get(current["role"], [])

    for key in keys:
        info = config.PAGE_REGISTRY[key]
        path = config.BASE_DIR / info["file"]
        if not path.exists() or path.stat().st_size < 20:
            continue
        descriptions = {
            "reception": "Customer and instrument intake.",
            "workshop": "Job queue, repair estimates, and due services.",
            "manager": "Operations, attendance, and service follow-up.",
            "admin": "Staff accounts and data management.",
            "send_email": "Compose, preview, and send an email using company Gmail.",
            "my_attendance": "Review your attendance record.",
            "my_account": "Change your PIN and verified phone number.",
            "sign_attendance": "Record staff attendance.",
            "forgot_pin": "Recover your PIN using a code sent to your registered phone.",
            "track": "Customer-facing instrument status.",
        }
        specs.append({
            "key": key,
            "label": info["title"],
            "description": descriptions.get(key, "Open this section."),
            "navigation_path": info["file"],
        })

    if not specs:
        specs = [{
            "key": "welcome",
            "label": "Welcome",
            "description": "View account access information.",
        }]

    return [
        {**spec, "page": page}
        for spec, page in zip(specs, pages)
    ]


def no_pages_page():
    """Shown when no page can be displayed. Explains exactly why."""
    user = auth.current_user()
    st.warning("No pages are available for this account yet.")
    if not user:
        return
    role = user["role"]
    st.write(f"Account **{user['username']}** has the role: `{role}`")
    if role not in config.ROLES:
        st.error(
            "This role is not recognised. It must be exactly one of: "
            + ", ".join(config.ROLES)
            + ". Ask an administrator to correct this user's role in the Admin page, then log in again."
        )
        return
    st.write("Pages expected for this role:")
    for key in config.ROLE_PAGES.get(role, []):
        info = config.PAGE_REGISTRY[key]
        path = config.BASE_DIR / info["file"]
        if not path.exists():
            status = "file not found"
        else:
            size = path.stat().st_size
            status = f"{size} bytes"
            if size < 20:
                status += " (empty: paste the code into it and save the file)"
        st.write(f"- {info['file']}: {status}")


# ---------- Navigation ----------
def _file_page(key: str):
    info = config.PAGE_REGISTRY[key]
    path = config.BASE_DIR / info["file"]
    if not path.exists() or path.stat().st_size < 20:     # empty placeholder files are skipped
        return None
    return st.Page(info["file"], title=info["title"], icon=info["icon"])


def build_pages(user):
    if user is None:
        pages = [st.Page(login_page, title="Login")]
        keys = config.PUBLIC_PAGES
    else:
        pages = []
        keys = config.ROLE_PAGES.get(user["role"], [])
    for key in keys:
        page = _file_page(key)
        if page is not None:
            pages.append(page)
    if not pages:
        pages = [st.Page(no_pages_page, title="Welcome")]
    return pages


# ---------- Header shown on every page ----------
def render_header(current, pages):
    if current:
        subtitle = f"Welcome, {current['full_name']} · {current['role']}"
    else:
        subtitle = "Welcome. Please log in."

    with st.container(key="topbar"):          # this container floats at the top while scrolling
        ui.top_bar(config.COMPANY_NAME, subtitle)

    items = _navigation_items(current, pages)
    if current is None:
        action_items = [
            {**item, "description": ""}
            for item in items
            if item["key"] in {"login", "sign_attendance"}
        ]
        items = [item for item in items if item["key"] not in {"login", "sign_attendance"}]
        render_hero_banner(
            config.BASE_DIR / "assets" / "carousel",
            title="Surveying equipment service and support",
            action_items=action_items,
        )
    else:
        render_hero_banner(
            config.BASE_DIR / "assets" / "carousel",
            title="Surveying equipment service and support",
        )

    if items:
        render_tile_grid(items, state_key="active_page", columns=4)
    if current and st.button("Log out", key="header_log_out"):
        auth.logout()
        st.rerun()
    st.divider()
    if current:
        attendance_flash = st.session_state.pop("login_attendance_flash", None)
        if attendance_flash:
            getattr(st, attendance_flash[0])(attendance_flash[1])
        render_global_reminder_status(current)
        st.divider()


# ---------- Run ----------
try:
    _init_storage()
except storage.StorageError as e:
    st.error(str(e))
    st.stop()

current = auth.current_user()
pages = build_pages(current)
try:
    navigation = st.navigation(pages, position="hidden")      # no sidebar menu
except TypeError:                                             # older Streamlit versions
    navigation = st.navigation(pages)
requested_page_path = st.session_state.pop("requested_page_path", None)
if requested_page_path:
    target = next(
        (
            item for item in _navigation_items(current, pages)
            if item.get("navigation_path") == requested_page_path
        ),
        None,
    )
    if target is None or target.get("page") is None:
        st.error("That page is not available for this account.")
    else:
        st.switch_page(target["page"])
if st.session_state.get("open_login_dialog", False):
    _show_login_dialog()
#hbfkfirjkjnfjkfdjkf
render_header(current, pages)
navigation.run()
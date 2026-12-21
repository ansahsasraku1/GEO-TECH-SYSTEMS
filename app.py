import html

import streamlit as st

import brand_art
import config
from reminders import render_global_reminder_status
from styles import apply_theme
from utils import activity, attendance, attendance_qr, auth, geolocation, messages, storage, ui
from ui_components import open_item, render_company_footer, render_nav_bar

st.set_page_config(
    page_title=config.COMPANY_NAME,
    page_icon=config.PAGE_ICON,
    layout="wide",
    initial_sidebar_state="collapsed",
)
apply_theme()
import importlib  # noqa: E402

import styles_brand  # noqa: E402
import styles_type  # noqa: E402

# Reloaded on every run so a long-running app never shows a stale design.
# Typography comes last so it has the final word on fonts.
st.markdown(
    f"<style>{importlib.reload(styles_brand).brand_css()}"
    f"{importlib.reload(styles_type).type_css()}</style>",
    unsafe_allow_html=True,
)


@st.cache_resource
def _init_storage():
    storage.init_storage()
    return True


@st.dialog("Staff Login")
def _show_login_dialog():
    _login_form("dialog", show_cancel=True)


def _super_admin_quiz(where: str) -> None:
    """Private questions that open the owner's super admin account."""
    from utils import super_admin
    until = super_admin.locked_until()
    st.markdown("**Super admin check**")
    if until:
        st.error(f"Too many wrong attempts. Try again after {until:%I:%M %p}.")
        if st.button("Back", key=f"sa_back_{where}", width="stretch"):
            st.session_state.pop("sa_quiz", None)
            st.rerun(scope="app")
        return
    qs = super_admin.questions()
    st.caption(f"Answer the questions below. {super_admin.PASS_MARK} correct answers out of {len(qs)} "
               "open the account. Capital letters and punctuation do not matter.")
    with st.form(f"sa_quiz_{where}", border=False, clear_on_submit=True):
        answers = [st.text_input(q["question"], type="password", key=f"sa_a{i}_{where}")
                   for i, q in enumerate(qs)]
        c1, c2 = st.columns(2)
        go = c1.form_submit_button("Enter", type="primary", width="stretch", icon=":material/shield_person:")
        back = c2.form_submit_button("Cancel", width="stretch")
    if back:
        st.session_state.pop("sa_quiz", None)
        st.rerun(scope="app")
    if go:
        name = st.session_state.get("sa_quiz", "")
        passed, _ = super_admin.check_quiz(answers)
        visitor = {"user_id": "", "username": name[:40], "full_name": "Super admin check", "role": ""}
        if not passed:
            activity.record("Login", "Failed super admin check",
                            f"Wrong answers for '{name[:40]}'.", actor=visitor)
            st.error("Those answers are not right.")
            return
        try:
            user = super_admin.ensure_account()
        except storage.StorageError as e:
            st.error(str(e))
            return
        st.session_state[auth.SESSION_KEY] = user
        st.session_state.pop("sa_quiz", None)
        st.session_state["open_login_dialog"] = False
        activity.record("Login", "Logged in", f"{user['username']} entered super admin mode "
                        f"({geolocation.device_type()}).", actor=user)
        st.rerun(scope="app")


def _choose_own_pin(user: dict) -> None:
    """Shown after logging in with the starting PIN (new account or reset by an Administrator)."""
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid, st.container(border=True):
        st.subheader("Choose your own PIN")
        st.write(f"Welcome, {user['full_name']}. You logged in with the starting PIN "
                 f"{config.DEFAULT_PIN}. Choose a PIN only you know before you continue.")
        with st.form("choose_pin", border=False):
            p1 = st.text_input(f"New PIN ({config.PIN_MIN_LENGTH} to {config.PIN_MAX_LENGTH} digits)",
                               type="password", max_chars=config.PIN_MAX_LENGTH)
            p2 = st.text_input("Type it again", type="password", max_chars=config.PIN_MAX_LENGTH)
            ok = st.form_submit_button("Save my PIN", type="primary", width="stretch",
                                       icon=":material/lock:")
        if st.button("Log out", width="stretch"):
            auth.logout()
            st.rerun()
        if ok:
            p1, p2 = p1.strip(), p2.strip()
            if p1 != p2:
                st.error("The two PINs do not match.")
            elif len(set(p1)) == 1 and len(p1) > 0:
                st.error("Do not use the same digit repeated (like 1111). Choose a harder PIN.")
            else:
                try:
                    auth.set_pin(user["user_id"], user["username"], p1)
                except (ValueError, storage.StorageError) as e:
                    st.error(str(e))
                else:
                    activity.record("Account", "Chose own PIN", f"{user['username']} set their own PIN.",
                                    actor=user)
                    st.toast("Your PIN is saved. Use it from now on.", icon="✅")
                    st.rerun()


def _login_form(where: str, show_cancel: bool = False):
    """Username + PIN form with the automatic attendance check (used on the landing
    page and in the Staff Login dialog)."""
    if st.session_state.get("sa_quiz"):
        _super_admin_quiz(where)
        return
    location = None
    location_error = ""
    if config.OFFICE_LATITUDE is not None and config.OFFICE_LONGITUDE is not None:
        location_result = geolocation.capture_location(key=f"login_attendance_location_{where}")
        location = getattr(location_result, "location", None)
        location_error = getattr(location_result, "error", "")
        reading, location_message = geolocation.attendance_reading(
            location,
            config.OFFICE_LATITUDE,
            config.OFFICE_LONGITUDE,
            config.ATTENDANCE_RADIUS_METERS,
        )
        if reading:
            st.markdown(f"<div class='gt-loc ok'>{html.escape(location_message)} "
                        "Your attendance is signed when you log in.</div>", unsafe_allow_html=True)
        elif not location_error and where == "dialog":
            st.markdown(f"<div class='gt-loc'>{html.escape(location_message)}</div>",
                        unsafe_allow_html=True)
    else:
        reading = None
        location_message = "Office coordinates are not configured."
        st.warning("App login will work, but automatic attendance is unavailable until office coordinates are set.")

    with st.form(f"login_form_{where}", border=False):
        username = st.text_input("Username", placeholder="e.g. kmensah")
        pin = st.text_input("PIN", type="password", max_chars=config.PIN_MAX_LENGTH,
                            placeholder="4 to 8 digits")
        if show_cancel:
            login_col, cancel_col = st.columns(2)
            submitted = login_col.form_submit_button("Log in", type="primary", width="stretch")
            cancel = cancel_col.form_submit_button("Cancel", width="stretch")
        else:
            submitted = st.form_submit_button("Log in", type="primary", icon=":material/login:",
                                              width="stretch")
            cancel = False
    if cancel:
        st.session_state["open_login_dialog"] = False
        st.rerun(scope="app")
    if submitted and not (pin or "").strip():
        from utils import super_admin
        if super_admin.is_super_username(username):
            st.session_state["sa_quiz"] = (username or "").strip().lower()
            st.rerun(scope="app")
        st.error("Enter your PIN.")
        return
    if submitted:
        try:
            user = auth.login(username, pin)
        except storage.StorageError as e:
            st.error(str(e))
        else:
            if user:
                st.session_state["open_login_dialog"] = False
                activity.record("Login", "Logged in", f"{user['username']} logged in "
                                f"({geolocation.device_type()}).", actor=user)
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
                activity.record(
                    "Login", "Failed login",
                    f"Wrong username or PIN entered for '{(username or '').strip()[:40]}'.",
                    actor={"user_id": "", "username": (username or "").strip()[:40],
                           "full_name": "Unknown visitor", "role": ""},
                )
                st.error("Wrong username or PIN, or the account is inactive.")


def _request_login_dialog():
    st.session_state["open_login_dialog"] = True
    st.rerun(scope="app")


# ---------- Pages defined in this file ----------
def login_page():
    """Landing page: one card that fits a laptop screen. Brand panel on the left,
    sign-in form on the right."""
    items = {item["key"]: item for item in _navigation_items(None, pages)}
    with st.container(key="landing2"):
        brand_col, form_col = st.columns([1.35, 1], gap="small")
        with brand_col:
            with st.container(key="brandpanel"):
                logo = ui.logo_uri()
                logo_img = f'<img src="{logo}" alt="">' if logo else ""
                st.markdown(
                    f"<div class='gt-flyer-brand'>{logo_img}<span>{html.escape(config.COMPANY_NAME)}</span></div>"
                    "<div class='gt-bp-title'>Survey equipment, serviced and <span class='gt-nowrap'>field-ready.</span>"
                    "<span class='rule'></span></div>"
                    "<div class='gt-bp-text'>Reception, workshop jobs, attendance and customer "
                    "follow-up in one place.</div>",
                    unsafe_allow_html=True,
                )
                brand_art.render_flyer_art(config.BASE_DIR / "assets" / "carousel", compact=True)
        with form_col:
            with st.container(key="signin"):
                st.markdown(
                    "<div class='gt-si-title'>Staff sign in</div>"
                    "<div class='gt-si-text'>Use your username and PIN.</div>",
                    unsafe_allow_html=True,
                )
                _login_form("landing")
                with st.container(horizontal=True, gap="small", key="signin_links"):
                    if "sign_attendance" in items and st.button(
                        "Sign attendance only", key="landing_sign_attendance", type="secondary",
                        icon=NAV_ICONS["sign_attendance"],
                    ):
                        open_item(items["sign_attendance"])
                    with st.popover("QR code", icon=":material/qr_code_2:"):
                        attendance_qr.render_attendance_qr()
                    if "forgot_pin" in items and st.button(
                        "Forgot PIN?", key="landing_forgot_pin", type="tertiary",
                    ):
                        open_item(items["forgot_pin"])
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
        label = info["title"]
        if key == "messages" and current is not None:
            count = messages.unread_count(current["user_id"])
            if count:
                label = f"{label} ({count})"
        specs.append({
            "key": key,
            "label": label,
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
NAV_ICONS = {
    "login": ":material/login:",
    "home": ":material/home:",
    "reception": ":material/support_agent:",
    "workshop": ":material/build:",
    "manager": ":material/insights:",
    "admin": ":material/admin_panel_settings:",
    "send_email": ":material/mail:",
    "my_attendance": ":material/event_available:",
    "sign_attendance": ":material/how_to_reg:",
    "home": ":material/home:",
    "messages": ":material/forum:",
    "my_account": ":material/account_circle:",
    "forgot_pin": ":material/lock_reset:",
    "track": ":material/local_shipping:",
    "welcome": ":material/waving_hand:",
}


def _log_out_button(key: str = "header_log_out", width: str = "content"):
    if st.button("Log out", key=key, type="secondary", icon=":material/logout:", width=width):
        activity.record("Login", "Logged out", "Ended the session.")
        auth.logout()
        st.rerun()


def _staff_login_button(key: str, login_item, width: str = "content"):
    if st.button("Staff Login", key=key, type="primary", icon=NAV_ICONS["login"], width=width):
        open_item(login_item)


POPUP_SECONDS = 8


@st.fragment(run_every=POPUP_SECONDS)
def _message_popups(user) -> None:
    """Pop up new messages on screen while the person is using the app."""
    try:
        new = messages.unread(user["user_id"])
    except storage.StorageError:
        return
    shown = st.session_state.setdefault("_msg_popped", set())
    fresh = new[~new["msg_id"].isin(shown)]
    if fresh.empty:
        return
    for m in fresh.tail(3).to_dict("records"):
        to_all = " to everyone" if m["recipient_id"] == messages.EVERYONE else ""
        preview = m["body"] if len(m["body"]) <= 140 else m["body"][:137] + "..."
        text = f"**{m['sender_name']}**{to_all}: {preview}"
        try:
            st.toast(text, icon=":material/forum:", duration="long")
        except TypeError:                       # older Streamlit without duration
            st.toast(text, icon=":material/forum:")
    if len(fresh) > 3:
        st.toast(f"You have {len(fresh) - 3} more new messages. Open Messages to read them.",
                 icon=":material/mark_chat_unread:")
    shown.update(fresh["msg_id"])


def render_header(current, pages, active_title=None):
    if current:
        subtitle = f"Welcome, {current['full_name']} · {current['role']}"
    else:
        subtitle = "Staff portal · Please log in"

    items = [
        {**item, "icon": NAV_ICONS.get(item["key"])}
        for item in _navigation_items(current, pages)
    ]

    if current is None:
        # Public pages: "Home" returns to the landing page; Staff Login still opens the dialog.
        login_item = next((i for i in items if i["key"] == "login"), None)
        nav_items = [
            {**i, "key": "home", "label": "Home", "icon": NAV_ICONS["home"], "on_click": None}
            if i["key"] == "login" else i
            for i in items
        ]
        active_label = "Home" if active_title == "Login" else active_title
        show_nav = active_title != "Login"           # the landing page has its own sign-in card
        if login_item:
            trailing = lambda: _staff_login_button("main_nav_staff_login", login_item)
            mobile_trailing = lambda: _staff_login_button("mobile_nav_staff_login", login_item, "stretch")
        else:
            trailing = mobile_trailing = None
    else:
        nav_items = items
        # Labels can carry a count, e.g. "Messages (3)": match on the page title.
        active_label = next(
            (i["label"] for i in items
             if i["label"] == active_title or i["label"].startswith(f"{active_title} (")),
            active_title,
        )
        show_nav = True
        trailing = _log_out_button
        mobile_trailing = lambda: _log_out_button("header_log_out_mobile", "stretch")

    with st.container(key="topbar"):          # sticky header (see styles.py)
        with st.container(key="topbar_row", horizontal=True, vertical_alignment="center", gap="small"):
            ui.top_bar(config.COMPANY_NAME, subtitle)
            if show_nav:
                with st.container(key="mobile_nav"):          # phones only
                    # Keyed by the current page so the menu closes after navigating.
                    with st.popover("Menu", icon=":material/menu:", key=f"mobile_menu_{active_label}"):
                        render_nav_bar(
                            nav_items,
                            key="mobile_nav_list",
                            active_label=active_label,
                            trailing=mobile_trailing,
                            horizontal=False,
                            show_help=False,
                        )
        if show_nav:                                         # tablets and desktops
            render_nav_bar(
                nav_items,
                key="main_nav",
                active_label=active_label,
                trailing=trailing,
            )

    if current:
        attendance_flash = st.session_state.pop("login_attendance_flash", None)
        if attendance_flash:
            getattr(st, attendance_flash[0])(attendance_flash[1])
        if active_title != "Messages":
            _message_popups(current)
        render_global_reminder_status(current)
        st.divider()


# ---------- Run ----------
try:
    _init_storage()
except storage.StorageError as e:
    st.error(str(e))
    st.stop()

# Apply automatic sign-outs (closing time and overtime end) whenever anyone uses the app.
try:
    attendance.close_expired_sessions()
except storage.StorageError:
    pass

# Automatic service reminders to customers (checked at most every 30 minutes, in the background).
try:
    from utils import notify
    notify.maybe_run_in_background()
except Exception:
    pass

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
render_header(current, pages, getattr(navigation, "title", None))
if current and current.get("must_change_pin"):
    _choose_own_pin(current)          # first login: nothing else opens until a new PIN is set
    st.stop()
navigation.run()
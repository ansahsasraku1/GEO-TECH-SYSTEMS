"""Home: a branded welcome band and one big button per section the person can open."""
import html

import streamlit as st

import brand_art
import config
from ui_components import open_item
from utils import attendance, auth, corrections, messages, storage, ui

user = auth.require_role()

ICONS = {
    "reception": "storefront", "workshop": "build", "manager": "monitoring",
    "admin": "admin_panel_settings", "send_email": "mail", "my_attendance": "event_available",
    "sign_attendance": "how_to_reg", "my_account": "account_circle", "messages": "forum", "documents": "folder_open",
}
TEXT = {
    "reception": "Register customers and instruments, and log visits.",
    "workshop": "Collect jobs, update repair status and write estimates.",
    "manager": "Today's attendance, the workshop, approvals and follow-up.",
    "admin": "Staff accounts, working hours, overtime, reports and the activity log.",
    "send_email": "Write a custom email from the company account.",
    "my_attendance": "Your sign-ins, hours and approved overtime.",
    "sign_attendance": "Sign in or out at the office.",
    "my_account": "Change your PIN and phone number.",
    "messages": "Chat with one colleague or send a note to everyone.",
    "documents": "Find and reprint job cards, waybills and repair estimates.",
}

now = storage.now()
greeting = "Good morning" if now.hour < 12 else ("Good afternoon" if now.hour < 17 else "Good evening")
first_name = (user.get("full_name") or user["username"]).split()[0]

# ---------- status chips ----------
chips = []
try:
    rec = attendance.today_record(user["user_id"])
    if rec is None:
        chips.append("<span class='gt-chip'>Not signed in today</span>")
    elif rec["sign_out_time"]:
        chips.append(f"<span class='gt-chip'>Signed out <b>{rec['sign_out_time'][:5]}</b></span>")
    else:
        chips.append(f"<span class='gt-chip'>Signed in <b>{rec['sign_in_time'][:5]}</b></span>")
    for ot in attendance.overtime_for_user(user["user_id"], from_date=storage.today_str())[:1]:
        chips.append(f"<span class='gt-chip'>Overtime <b>{ot['start_time'][:5]}–{ot['end_time'][:5]}</b>"
                     f"{'' if ot['date'] == storage.today_str() else ' on ' + ot['date']}</span>")
except storage.StorageError:
    pass
unread = messages.unread_count(user["user_id"])
if unread:
    chips.append(f"<span class='gt-chip alert'><b>{unread}</b> new message{'s' if unread != 1 else ''}</span>")
pending = 0
if user["role"] in (config.ROLE_MANAGER, config.ROLE_ADMIN, config.ROLE_SUPER_ADMIN):
    try:
        pending = len(corrections.pending())
    except storage.StorageError:
        pending = 0
    if pending:
        chips.append(f"<span class='gt-chip alert'><b>{pending}</b> correction{'s' if pending != 1 else ''} to approve</span>")

# ---------- welcome band ----------
with st.container(key="flyer"):
    left, right = st.columns([1.25, 1], gap="large", vertical_alignment="center")
    with left:
        logo = ui.logo_uri()
        logo_img = f'<img src="{logo}" alt="">' if logo else ""
        st.markdown(
            f"<div class='gt-flyer-brand'>{logo_img}"
            f"<span>{html.escape(config.COMPANY_NAME)}</span></div>"
            f"<div class='gt-flyer-title'>{greeting}, {html.escape(first_name)}.<span class='rule'></span></div>"
            f"<div class='gt-flyer-text'>{now:%A %d %B %Y}. Choose what you want to work on.</div>"
            f"<div class='gt-chips'>{''.join(chips)}</div>",
            unsafe_allow_html=True,
        )
    with right:
        brand_art.render_flyer_art(config.BASE_DIR / "assets" / "carousel", compact=True)

ui.show_flash()
st.write("")

# ---------- one big button per section ----------
keys = [k for k in config.ROLE_PAGES.get(user["role"], []) if k != "home"]
cols_per_row = 3
for start in range(0, len(keys), cols_per_row):
    row = keys[start:start + cols_per_row]
    cols = st.columns(cols_per_row, gap="medium")
    for key, col in zip(row, cols):
        info = config.PAGE_REGISTRY[key]
        badge = ""
        if key == "messages" and unread:
            badge = f"<span class='gt-tile-badge'>{unread}</span>"
        if key == "manager" and pending:
            badge = f"<span class='gt-tile-badge'>{pending}</span>"
        with col:
            with st.container(key=f"tile_{key}"):
                st.markdown(
                    f"<div class='gt-tile-icon'><span>{ICONS.get(key, 'arrow_forward')}</span></div>"
                    f"<div class='gt-tile-title'>{html.escape(info['title'])}{badge}</div>"
                    f"<div class='gt-tile-text'>{html.escape(TEXT.get(key, 'Open this section.'))}</div>",
                    unsafe_allow_html=True,
                )
                if st.button(f"Open {info['title']}", key=f"open_{key}", width="stretch"):
                    open_item({"navigation_path": info["file"]})

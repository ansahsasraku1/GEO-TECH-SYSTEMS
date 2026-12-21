# Company branding, office coordinates, and application settings
"""Central settings for the company app. Edit the values here, nowhere else."""
import os
from pathlib import Path

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent


def get_secret(name: str, default: str = "") -> str:
    """Read a setting from the environment or Streamlit secrets."""
    value = os.getenv(name)
    if value is not None:
        return value
    try:
        return str(st.secrets.get(name, default))
    except (FileNotFoundError, RuntimeError):
        return default


# ---------- Company branding ----------
COMPANY_NAME = "GEO-TECH SYSTEMS LTD."          # <-- change me
PAGE_ICON = str(BASE_DIR / "assets" / "logo.jpg")
# Replace assets/logo.jpg with your logo, then update this path if the filename changes.
LOGO_PATH = str(BASE_DIR / "assets" / "logo.jpg")
PRIMARY_COLOR = "#0B3C8C"                   # blue
ACCENT_COLOR = "#D32F2F"                    # red
SECONDARY_COLOR = "#FFFFFF"                 # white

# ---------- Time ----------
TIMEZONE = "Africa/Accra"

# ---------- Attendance geofence ----------
# Decimal-degree coordinates (e.g. 5.6037, -0.1870). Attendance stays disabled until set.
OFFICE_LATITUDE = 5.567989
OFFICE_LONGITUDE = -0.206333
ATTENDANCE_RADIUS_METERS = 150          # metres around the office; sign-ins need distance + GPS accuracy inside this
# Optional absolute attendance-page URL for the QR code. Blank uses the current page URL.
ATTENDANCE_APP_URL = "https://geotechsystems.streamlit.app/Sign_Attendance"
# Link texted to new staff with their username and first PIN.
APP_URL = "https://geotechsystems.streamlit.app"
# Every new account (and every PIN reset by an Administrator) starts with this PIN.
# The person must choose their own PIN the first time they log in.
DEFAULT_PIN = "0000"

# ---------- Data ----------
DATA_DIR = str(BASE_DIR / "data")

# ---------- Login ----------
PIN_MIN_LENGTH = 4
PIN_MAX_LENGTH = 8
DEFAULT_ADMIN = {
    "username": "admin",
    "full_name": "System Administrator",
}

# ---------- Roles ----------
ROLE_RECEPTIONIST = "Receptionist"
ROLE_WORKSHOP = "Workshop"
ROLE_MANAGER = "Manager"
ROLE_ADMIN = "Administrator"
ROLE_NATIONAL_SERVICE = "National Service / Intern"
# The owner's account (see utils/super_admin.py). Not in ROLES, so nobody can be given it.
ROLE_SUPER_ADMIN = "Super Admin"
ROLES = [
    ROLE_RECEPTIONIST,
    ROLE_WORKSHOP,
    ROLE_MANAGER,
    ROLE_ADMIN,
    ROLE_NATIONAL_SERVICE,
]

DEPARTMENT_UNASSIGNED = "Unassigned"
DEPARTMENTS = [
    "Administration",
    "Reception",
    "Workshop",
    "Management",
    "Accounting",
    "Sales",
    "National Service / Interns",
]

# ---------- Jobs ----------
# Work requested on a job card (several can be ticked per instrument).
REASON_TYPES = ["Diagnosis", "Calibration", "Servicing", "Repairs", "Part replacement",
                "Complete assessment"]

# Job card (Repairs Service Form) checklists, as on the printed form.
ACCESSORIES = ["Plumb bob", "Sunshade", "Rain cover", "Carry case", "Charger", "Compass",
               "Target", "Mount", "Cable", "Battery adaptor"]
FAULTS = ["Instrument has suffered physical damage", "Instrument has suffered water intrusion",
          "Normal wear and tear", "Clean, check and adjust", "Warranty / customer complaint"]
INSTRUMENT_TYPES = ["Total Station", "Auto Level", "Digital Level", "GNSS Receiver",
                    "Theodolite", "Laser Level", "Controller / Data Collector", "Other"]

# Document numbers continue from the paper books (first number used by the app).
JOB_CARD_FIRST_NUMBER = 4124
WAYBILL_FIRST_NUMBER = 15852

# Company details printed on job cards and waybills.
COMPANY_ADDRESS = "27 Samora Machel Rd. Asylum Down, P. O. Box GP 14727, Accra-Ghana"
COMPANY_TELS = "Tel: 233-0302-245945, 226049 / 245747 / 233717   Fax: 233-0302-236475 / 233707"
COMPANY_EMAILS = "E-mail: stephen@geotechsys.com / geotech@geotechsys.com   www.geotechsys.com"

STATUS_AWAITING = "Awaiting Collection"     # logged at reception, workshop must collect
STATUS_QUEUE = "Waiting / In Queue"
STATUS_STARTED = "Work Started"
STATUS_FINISHED = "Finished"                # locked, returned to reception
JOB_STATUSES = [STATUS_AWAITING, STATUS_QUEUE, STATUS_STARTED, STATUS_FINISHED]

# ---------- Pages ----------
# key -> file (relative to app.py), page title, optional icon
PAGE_REGISTRY = {
    "home":            {"file": "pages/0_Home.py",             "title": "Home",             "icon": None},
    "reception":       {"file": "pages/1_Reception.py",        "title": "Reception",        "icon": None},
    "workshop":        {"file": "pages/2_Workshop.py",         "title": "Workshop",         "icon": None},
    "manager":         {"file": "pages/3_Manager.py",          "title": "Manager",          "icon": None},
    "admin":           {"file": "pages/4_Admin.py",            "title": "Admin",            "icon": None},
    "send_email":      {"file": "pages/10_Send_Email.py",      "title": "Send Email",       "icon": None},
    "my_attendance":   {"file": "pages/5_My_Attendance.py",    "title": "My Attendance",    "icon": None},
    "sign_attendance": {"file": "pages/6_Sign_Attendance.py",  "title": "Sign Attendance",  "icon": None},
    "my_account":      {"file": "pages/8_My_Account.py",       "title": "My Account",       "icon": None},
    "forgot_pin":      {"file": "pages/9_Forgot_PIN.py",       "title": "Forgot PIN",       "icon": None},
    "messages":        {"file": "pages/11_Messages.py",        "title": "Messages",         "icon": None},
    "documents":       {"file": "pages/12_Documents.py",       "title": "Archive", "icon": None},
    # "track":         {"file": "pages/7_Track_Instrument.py", "title": "Track Instrument", "icon": None},
}

# Which pages each role sees after login (order = sidebar order)
# Text every in-app staff message to the recipients' registered phones (Messages page).
STAFF_MESSAGE_SMS_ALERTS = True

# Automatic customer messages (SMS + email when on file), sent in the company's name:
# thank-you when instruments are received, "work done" when the Workshop finishes, and
# service reminders (a third of the time left, 2 weeks, 1 week and 1 day before).
AUTO_CUSTOMER_MESSAGES = True

# ---------- Who may contact customers in the company's name ----------
# Service reminders, SMS and "ready for collection" notices: Reception only.
CUSTOMER_MESSAGE_ROLES = {ROLE_RECEPTIONIST}
# Custom emails from the company Gmail account (Send Email page).
CUSTOM_EMAIL_ROLES = {ROLE_RECEPTIONIST, ROLE_MANAGER, ROLE_WORKSHOP}


def can_message_customers(role: str) -> bool:
    return role in CUSTOMER_MESSAGE_ROLES or role == ROLE_SUPER_ADMIN


def can_send_custom_email(role: str) -> bool:
    return role in CUSTOM_EMAIL_ROLES or role == ROLE_SUPER_ADMIN


ROLE_PAGES = {
    ROLE_RECEPTIONIST: ["home", "reception", "messages", "send_email", "my_attendance",
                        "sign_attendance", "my_account"],
    ROLE_WORKSHOP:     ["home", "workshop", "documents", "messages", "send_email", "my_attendance",
                        "sign_attendance", "my_account"],
    ROLE_MANAGER:      ["home", "manager", "documents", "messages", "send_email", "my_attendance",
                        "sign_attendance", "my_account"],
    ROLE_ADMIN:        ["home", "admin", "manager", "documents", "messages", "my_attendance",
                        "sign_attendance", "my_account"],
    ROLE_NATIONAL_SERVICE: [
        "home", "reception", "workshop", "manager", "documents", "messages",
        "my_attendance", "sign_attendance", "my_account",
    ],
    # Every dashboard, to step in when something goes wrong.
    ROLE_SUPER_ADMIN: ["home", "admin", "manager", "reception", "workshop", "documents",
                       "messages", "send_email"],
}

# Pages anyone can open without logging in
PUBLIC_PAGES = [
    "sign_attendance",
    "forgot_pin",
    # "track",  # Temporarily hidden.
]


# ---------- Welcome page carousel ----------
CAROUSEL_DIR = str(BASE_DIR / "assets" / "carousel")
CAROUSEL_OPACITY = 0.2            # 0.35 = 35%
CAROUSEL_SECONDS_PER_IMAGE = 6
CAROUSEL_HEIGHT_PX = 360

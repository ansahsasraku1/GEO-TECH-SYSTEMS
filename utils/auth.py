"""
Username and PIN authentication. PINs are stored as salted PBKDF2 hashes.
"""
import re

import streamlit as st

import config
from utils import pin_security, storage

SESSION_KEY = "user"


# ---------- PIN handling ----------
def validate_pin_format(pin: str) -> bool:
    pin = (pin or "").strip()
    return pin.isdigit() and config.PIN_MIN_LENGTH <= len(pin) <= config.PIN_MAX_LENGTH


def verify_pin(entered: str, stored: str) -> bool:
    return pin_security.verify_pin(entered, stored)


def find_active_account(username: str):
    """Return only the fields needed for account recovery, never a stored PIN hash."""
    normalized = (username or "").strip().lower()
    if not normalized:
        return None
    users = storage.read_table("users")
    match = users[
        users["username"].str.strip().str.lower().eq(normalized)
        & users["active"].str.strip().str.lower().eq("yes")
    ]
    if match.empty:
        return None
    row = match.iloc[0]
    return {
        "user_id": row["user_id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "phone": row["phone"],
    }


def account_details(user_id: str, username: str):
    """Return an active user's profile fields without exposing the PIN hash."""
    users = storage.read_table("users")
    match = users[
        users["user_id"].eq(str(user_id))
        & users["username"].eq(str(username))
        & users["active"].str.strip().str.lower().eq("yes")
    ]
    if match.empty:
        return None
    row = match.iloc[0]
    return {
        "user_id": row["user_id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "department": row["department"],
        "phone": row["phone"],
    }


def set_pin(user_id: str, username: str, pin: str) -> None:
    pin = (pin or "").strip()
    if not validate_pin_format(pin):
        raise ValueError(
            f"PIN must be {config.PIN_MIN_LENGTH} to {config.PIN_MAX_LENGTH} digits."
        )
    if pin == config.DEFAULT_PIN:
        raise ValueError(f"{config.DEFAULT_PIN} is the starting PIN everyone gets. Choose your own PIN.")
    saved = storage.update_user_account(
        user_id, username, {"pin": storage.pin_for_storage(pin), "pin_must_change": ""}
    )
    if not saved:
        raise storage.StorageError("The account was not found or its PIN could not be saved.")
    user = st.session_state.get(SESSION_KEY)
    if user and user.get("user_id") == user_id:
        user["must_change_pin"] = False


def set_phone(user_id: str, username: str, phone: str) -> None:
    phone = (phone or "").strip()
    if not re.fullmatch(r"0\d{9}", phone):
        raise ValueError("Enter a valid Ghanaian phone number.")
    saved = storage.update_user_account(user_id, username, {"phone": phone})
    if not saved:
        raise storage.StorageError("The account was not found or its phone number could not be saved.")


# ---------- Checking credentials (does NOT log anyone in) ----------
def authenticate(username: str, pin: str):
    """Return the user's details if username + PIN are right and the account is active, else None.
    The shared attendance tablet can use this too."""
    username = (username or "").strip().lower()
    pin = (pin or "").strip()
    if not username or not pin:
        return None
    users = storage.read_table("users")
    match = users[users["username"].str.strip().str.lower() == username]
    if match.empty:
        return None
    row = match.iloc[0]
    if row["active"].strip().lower() != "yes":
        return None
    if row["role"] == config.ROLE_SUPER_ADMIN:      # only the quiz opens this account
        return None
    if not verify_pin(pin, row["pin"]):
        return None
    if not pin_security.is_hashed(row["pin"]):
        if not storage.update_user_account(
            row["user_id"], row["username"],
            {"pin": storage.pin_for_storage(pin)},
        ):
            raise storage.StorageError("The PIN was verified but could not be securely updated.")
    return {
        "user_id": row["user_id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "must_change_pin": str(row.get("pin_must_change", "")).strip().lower() == "yes",
    }


# ---------- New accounts and PIN resets ----------
def account_sms(full_name: str, username: str, reset: bool = False) -> str:
    first = (full_name or "").split()[0] if (full_name or "").split() else "there"
    company = config.COMPANY_NAME.rstrip(".")
    if reset:
        intro = f"Hello {first}, your {company} staff PIN has been reset."
    else:
        intro = f"Hello {first}, your {company} staff account is ready."
    return (f"{intro} Open {config.APP_URL} and log in with username: {username} and PIN: "
            f"{config.DEFAULT_PIN}. You will then choose your own PIN.")


def send_account_sms(phone: str, full_name: str, username: str, reset: bool = False) -> tuple[bool, str]:
    """Text the person their username and starting PIN. Returns (ok, message)."""
    from reminders import normalize_gh_phone, send_sms
    local = normalize_gh_phone(phone)
    if not local:
        return False, "No valid phone number on the account."
    return send_sms(local, account_sms(full_name, username, reset))


# ---------- Session ----------
def login(username: str, pin: str):
    user = authenticate(username, pin)
    if user:
        st.session_state[SESSION_KEY] = user
    return user


def logout() -> None:
    st.session_state.pop(SESSION_KEY, None)


def current_user():
    return st.session_state.get(SESSION_KEY)


def is_logged_in() -> bool:
    return current_user() is not None


# ---------- Page guards: put one at the top of every protected page ----------
def require_role(*roles):
    """Stops the page unless the user is logged in and has one of the given roles."""
    user = current_user()
    if user is None:
        st.warning("Please log in first.")
        st.stop()
    if roles and user["role"] not in roles and user["role"] != config.ROLE_SUPER_ADMIN:
        st.error("You do not have access to this page.")
        st.stop()
    return user
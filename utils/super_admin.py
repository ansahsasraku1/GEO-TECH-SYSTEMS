"""The owner's super admin account.

Log in with the super admin username and an EMPTY PIN: a quiz of six private questions
appears, and four correct answers open the account. The questions and the salted
hashes of the answers live only in .streamlit/secrets.toml (never on GitHub), written
by ``python setup_super_admin.py`` on the owner's computer.

The account can open every dashboard. Administrators can see it in the user list but
cannot change it, and it can never sign in with a PIN.
"""
from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime, timedelta

import config
from utils import pin_security, storage

PASS_MARK = 4                 # out of the questions asked (6)
MAX_FAILED = 3                # failed quizzes before a lock
LOCK_MINUTES = 30
_STATE_KEY = "super_admin_lock"


def _settings() -> dict:
    try:
        import streamlit as st
        cfg = st.secrets.get("super_admin")
        return dict(cfg) if cfg else {}
    except Exception:
        return {}


def username() -> str:
    return str(_settings().get("username", "")).strip().lower()


def full_name() -> str:
    return str(_settings().get("full_name", "") or "Super Admin").strip()


def questions() -> list:
    items = _settings().get("questions") or []
    out = []
    for q in items:
        q = dict(q)
        if q.get("question") and pin_security.is_hashed(q.get("answer_hash", "")):
            out.append({"question": str(q["question"]), "answer_hash": str(q["answer_hash"])})
    return out


def is_configured() -> bool:
    return bool(username()) and len(questions()) >= PASS_MARK


def is_super_username(name: str) -> bool:
    return is_configured() and (name or "").strip().lower() == username()


def normalize_answer(text: str) -> str:
    """Case, accents, punctuation and extra spaces do not matter."""
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    return " ".join(text.split())


def hash_answer(text: str) -> str:
    return pin_security.hash_pin(normalize_answer(text))


# ---------- lock after repeated failures ----------
def _lock_state() -> dict:
    try:
        state = storage.read_app_setting(_STATE_KEY, {}) or {}
        return state if isinstance(state, dict) else {}
    except storage.StorageError:
        return {}


def locked_until() -> datetime | None:
    until = _lock_state().get("locked_until")
    try:
        until = datetime.strptime(until, "%Y-%m-%d %H:%M:%S") if until else None
    except ValueError:
        return None
    now = storage.now().replace(tzinfo=None)
    return until if until and until > now else None


def _record_attempt(ok: bool) -> None:
    state = _lock_state()
    now = storage.now().replace(tzinfo=None)
    if ok:
        state = {}
    else:
        failed = int(state.get("failed", 0)) + 1
        state = {"failed": failed}
        if failed >= MAX_FAILED:
            state = {"failed": 0, "locked_until": (now + timedelta(minutes=LOCK_MINUTES))
                     .strftime("%Y-%m-%d %H:%M:%S")}
    try:
        storage.write_app_setting(_STATE_KEY, state)
    except storage.StorageError:
        pass


# ---------- the quiz ----------
def check_quiz(answers: list) -> tuple[bool, int]:
    """answers: one text per question, in order. Returns (passed, how many correct)."""
    if not is_configured() or locked_until():
        return False, 0
    qs = questions()
    correct = sum(
        1 for q, a in zip(qs, answers)
        if normalize_answer(a) and pin_security.verify_pin(normalize_answer(a), q["answer_hash"])
    )
    passed = correct >= PASS_MARK
    _record_attempt(passed)
    return passed, correct


def ensure_account() -> dict:
    """Create or repair the super admin's user row. Returns the session user."""
    users = storage.read_table("users")
    name = username()
    match = users[users["username"].str.strip().str.lower() == name]
    unusable_pin = storage.pin_for_storage(secrets.token_hex(32))   # PIN login can never work
    if match.empty:
        row = storage.append_row("users", {
            "username": name, "full_name": full_name(), "role": config.ROLE_SUPER_ADMIN,
            "pin": unusable_pin, "active": "Yes", "department": "",
        })
    else:
        row = match.iloc[0].to_dict()
        if row["role"] != config.ROLE_SUPER_ADMIN:
            raise storage.StorageError(
                f"The username '{name}' already belongs to a normal staff account. "
                "Choose another super admin username in setup_super_admin.py.")
        if row["active"].strip().lower() != "yes":
            storage.update_user_account(row["user_id"], row["username"], {"active": "Yes"})
    return {"user_id": row["user_id"], "username": row["username"],
            "full_name": row["full_name"] or full_name(), "role": config.ROLE_SUPER_ADMIN}


def is_protected(row: dict) -> bool:
    """Accounts that nobody but the owner may change."""
    return str(row.get("role", "")) == config.ROLE_SUPER_ADMIN

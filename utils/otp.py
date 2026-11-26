"""Short-lived, single-use SMS verification codes stored through app settings."""
import hashlib
import re
import secrets
import time

from utils import pin_security, storage

OTP_LENGTH = 6
OTP_LIFETIME_SECONDS = 300
RESEND_COOLDOWN_SECONDS = 60
MAX_ATTEMPTS = 5


class OTPError(Exception):
    """Raised when an SMS verification request or check cannot be completed."""


def _setting_key(subject: str, purpose: str) -> str:
    normalized = (subject or "").strip().lower()
    if not normalized or not purpose:
        raise OTPError("Could not identify the account for verification.")
    digest = hashlib.sha256(f"{purpose}:{normalized}".encode("utf-8")).hexdigest()
    return f"otp_{digest}"


def _read_challenge(subject: str, purpose: str):
    challenge = storage.read_app_setting(_setting_key(subject, purpose))
    if challenge is not None and not isinstance(challenge, dict):
        raise OTPError("Verification state is invalid. Request a new code.")
    return challenge


def request_code(
    subject: str,
    purpose: str,
    phone: str,
    sender,
    context: dict | None = None,
    now: float | None = None,
) -> None:
    """Send an OTP and persist only its salted PIN hash and verification metadata."""
    current_time = time.time() if now is None else now
    if not re.fullmatch(r"0\d{9}", phone or ""):
        raise OTPError("The registered phone number is invalid. Contact an administrator.")

    previous = _read_challenge(subject, purpose)
    if previous:
        try:
            sent_at = float(previous.get("sent_at", 0))
        except (TypeError, ValueError) as exc:
            raise OTPError("Verification state is invalid. Contact an administrator.") from exc
        if current_time - sent_at < RESEND_COOLDOWN_SECONDS:
            raise OTPError("Please wait one minute before requesting another code.")

    code = f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"
    challenge = {
        "code_hash": pin_security.hash_pin(code),
        "sent_at": current_time,
        "expires_at": current_time + OTP_LIFETIME_SECONDS,
        "attempts": 0,
        "consumed": False,
        "context": context or {},
    }
    key = _setting_key(subject, purpose)
    storage.write_app_setting(key, challenge)

    ok, _ = sender(
        phone,
        f"GEO-TECH verification code: {code}. It expires in 5 minutes. Do not share it.",
    )
    if not ok:
        challenge["code_hash"] = ""
        storage.write_app_setting(key, challenge)
        raise OTPError("SMS could not be sent. Check the SMS settings or contact an administrator.")


def verify_code(
    subject: str,
    purpose: str,
    code: str,
    now: float | None = None,
    consume: bool = True,
) -> dict:
    """Verify a code, allowing callers to defer consumption until their update saves."""
    current_time = time.time() if now is None else now
    key = _setting_key(subject, purpose)
    challenge = _read_challenge(subject, purpose)
    if not challenge or challenge.get("consumed"):
        raise OTPError("Request a new verification code.")
    try:
        expires_at = float(challenge.get("expires_at", 0))
        attempts = int(challenge.get("attempts", 0))
    except (TypeError, ValueError) as exc:
        raise OTPError("Verification state is invalid. Request a new code.") from exc
    if current_time >= expires_at:
        challenge["code_hash"] = ""
        challenge["consumed"] = True
        storage.write_app_setting(key, challenge)
        raise OTPError("The verification code expired. Request a new one.")
    if attempts >= MAX_ATTEMPTS:
        raise OTPError("Too many incorrect attempts. Request a new code after the cooldown.")

    valid_format = bool(re.fullmatch(r"\d{6}", (code or "").strip()))
    if not valid_format or not pin_security.verify_pin(
        (code or "").strip(), challenge.get("code_hash", "")
    ):
        challenge["attempts"] = attempts + 1
        storage.write_app_setting(key, challenge)
        raise OTPError("The verification code is incorrect.")
    if consume:
        challenge["consumed"] = True
        challenge["code_hash"] = ""
        storage.write_app_setting(key, challenge)
    context = challenge.get("context", {})
    return context if isinstance(context, dict) else {}


def consume_code(
    subject: str,
    purpose: str,
    code: str,
    now: float | None = None,
) -> None:
    """Mark a code used after a protected update has been saved."""
    verify_code(subject, purpose, code, now=now, consume=True)

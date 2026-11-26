import hashlib
import hmac
import secrets


_HASH_PREFIX = "pbkdf2_sha256"
_ITERATIONS = 310_000
_MAX_ITERATIONS = 2_000_000
_SALT_BYTES = 16


def is_hashed(value: str) -> bool:
    return str(value).startswith(f"{_HASH_PREFIX}$")


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", str(pin).encode("utf-8"), salt, _ITERATIONS
    )
    return f"{_HASH_PREFIX}${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_pin(entered: str, stored: str) -> bool:
    stored = str(stored)
    if not is_hashed(stored):
        return hmac.compare_digest(str(entered).strip(), stored.strip())

    try:
        prefix, iterations, salt_hex, digest_hex = stored.split("$", 3)
        if prefix != _HASH_PREFIX:
            return False
        iterations = int(iterations)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (TypeError, ValueError):
        return False

    if not _ITERATIONS <= iterations <= _MAX_ITERATIONS:
        return False
    if len(salt) != _SALT_BYTES or len(expected) != 32:
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256", str(entered).strip().encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(actual, expected)

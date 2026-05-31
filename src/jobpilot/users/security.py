"""Password hashing and token helpers (Requirement 9.2).

Uses only the standard library: PBKDF2-HMAC-SHA256 for password hashing and
``secrets`` for salts and session tokens. No third-party crypto needed.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

_ITERATIONS = 120_000
_ALGO = "sha256"


def hash_password(password: str, *, salt: str | None = None) -> str:
    """Return a self-describing hash string: ``pbkdf2$iters$salt$hexdigest``."""
    if not password:
        raise ValueError("password must not be empty")
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        _ALGO, password.encode("utf-8"), salt.encode("utf-8"), _ITERATIONS
    )
    return f"pbkdf2${_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification of ``password`` against a stored hash."""
    try:
        scheme, iters, salt, hexdigest = stored.split("$")
    except ValueError:
        return False
    if scheme != "pbkdf2":
        return False
    candidate = hashlib.pbkdf2_hmac(
        _ALGO, password.encode("utf-8"), salt.encode("utf-8"), int(iters)
    )
    return hmac.compare_digest(candidate.hex(), hexdigest)


def new_token(nbytes: int = 32) -> str:
    """Generate a URL-safe random token (session ids, etc.)."""
    return secrets.token_urlsafe(nbytes)

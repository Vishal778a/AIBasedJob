"""Signed, short-lived autofill payloads for the browser extension (Req 6.2).

The Tier-2 assisted flow hands the browser extension a payload describing the
field values to fill on an external form. To prevent tampering and limit
lifetime, the payload is HMAC-signed and carries an expiry. The extension (or
server) verifies the signature and freshness before use. Pure stdlib (hmac).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def sign_payload(payload: dict, secret: str, ttl_seconds: int = 600) -> str:
    """Return ``<body>.<signature>`` where body embeds an expiry timestamp."""
    body = dict(payload)
    body["exp"] = int(time.time()) + ttl_seconds
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = _b64encode(raw)
    signature = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256)
    return f"{encoded}.{_b64encode(signature.digest())}"


def verify_payload(token: str, secret: str, *, now: float | None = None) -> dict | None:
    """Return the payload if the signature is valid and unexpired, else None."""
    try:
        encoded, sig = token.split(".", 1)
    except ValueError:
        return None
    expected = hmac.new(
        secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(_b64decode(sig), expected):
        return None
    try:
        body = json.loads(_b64decode(encoded))
    except (ValueError, json.JSONDecodeError):
        return None
    now = now if now is not None else time.time()
    if body.get("exp", 0) < now:
        return None
    return body

from __future__ import annotations

import base64
import hashlib
import hmac
import time


def _urlsafe_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _urlsafe_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def sign_token(scope: str, resource_id: str, secret: str, ttl_seconds: int) -> str:
    expires = int(time.time()) + ttl_seconds
    payload = f"{scope}:{resource_id}:{expires}".encode("utf-8")
    signature = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
    return f"{expires}.{_urlsafe_encode(signature)}"


def verify_token(
    scope: str,
    resource_id: str,
    token: str,
    secret: str,
) -> bool:
    try:
        expires_raw, signature_raw = token.split(".", 1)
        expires = int(expires_raw)
    except (ValueError, TypeError):
        return False
    if expires < int(time.time()):
        return False
    payload = f"{scope}:{resource_id}:{expires}".encode("utf-8")
    expected = hmac.new(
        secret.encode("utf-8"), payload, hashlib.sha256
    ).digest()
    try:
        supplied = _urlsafe_decode(signature_raw)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(expected, supplied)


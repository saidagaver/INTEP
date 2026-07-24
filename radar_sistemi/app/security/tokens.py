"""
app/security/tokens.py — v5 (Phase 2 §5): Session/Token/Refresh Token.

TWO DIFFERENT TOKEN TYPES (standard practice):
  - **Access token**: short-lived (`SESSION_TTL_MINUTES`), SELF-VERIFYING
    — via an HMAC-SHA256 signature, can be verified WITHOUT querying the
    database on EVERY request (`verify_access_token()`).
  - **Refresh token**: long-lived (`REFRESH_TOKEN_TTL_DAYS`), COMPLETELY
    random (NOT self-verifying) — ONLY its SHA256 HASH is stored in
    `Session.refresh_token_hash`; it is checked against the DB on every
    use so it is known whether it has been REVOKED (`revoked`) at the
    time of the call. This satisfies the requirement "even if the access
    token is stolen, it can be revoked".

Access token FORMAT: `base64url(payload_json).hex(hmac_signature)` — a
simplified, stdlib-only analog of JWT (no extra package REQUIRED).
"""
import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Optional

from ..config import get_settings
from ..exceptions import InvalidSessionException
from ..utils.datetime_utils import now_azt
from ..utils.id_utils import new_opaque_token


@dataclass(frozen=True)
class AccessTokenPayload:
    session_id: str
    username: str
    expires_at: str


def _sign(payload_b64: str) -> str:
    key = get_settings().token_signing_key.encode("utf-8")
    return hmac.new(key, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()


def create_access_token(session_id: str, username: str, ttl_minutes: Optional[int] = None) -> str:
    ttl = ttl_minutes if ttl_minutes is not None else get_settings().session_ttl_minutes
    from datetime import timedelta
    expires_at = (now_azt() + timedelta(minutes=ttl)).isoformat()
    payload = {"session_id": session_id, "username": username, "expires_at": expires_at}
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    signature = _sign(payload_b64)
    return f"{payload_b64}.{signature}"


def verify_access_token(token: str) -> AccessTokenPayload:
    try:
        payload_b64, signature = token.rsplit(".", 1)
    except ValueError as exc:
        raise InvalidSessionException("token formatı yanlışdır") from exc

    expected_signature = _sign(payload_b64)
    if not hmac.compare_digest(signature, expected_signature):
        raise InvalidSessionException("token imzası etibarsızdır")

    try:
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")))
    except Exception as exc:
        raise InvalidSessionException("token payload-u oxuna bilmədi") from exc

    if payload["expires_at"] < now_azt().isoformat():
        raise InvalidSessionException("token vaxtı bitib")

    return AccessTokenPayload(**payload)


def create_refresh_token() -> str:
    """A raw refresh token — returned to the caller ONLY ONCE, at the
    moment it is created. Server-side, ONLY the `hash_token()` result is
    stored."""
    return new_opaque_token(48)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

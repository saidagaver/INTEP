"""
app/security/mfa.py — MFA (Google Authenticator / TOTP).

This is a full, stdlib-only (without any `pyotp` or similar package)
implementation of the RFC 6238 (TOTP) algorithm — directly compatible
with Google Authenticator, Authy, and similar TOTP apps (30-second
window, 6 digits, SHA1 — standard default parameters).

SMS/Email OTP (the other two methods mentioned in §5), unlike TOTP,
require an EXTERNAL delivery channel (sending SMS/email) — these can be
sent via `services/notification_service.py` using the same
`generate_numeric_otp()` function (see NotificationService.send_otp).
"""
import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote
import time
from typing import Optional

_DEFAULT_DIGITS = 6
_DEFAULT_PERIOD_SECONDS = 30
_DEFAULT_WINDOW = 1  # ±1 period (tolerance for clock synchronization drift)


def generate_totp_secret() -> str:
    """A Base32-encoded, 160-bit (20-byte) random secret — can be shown
    to Google Authenticator/Authy as a QR code (see
    `get_provisioning_uri()`)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def get_provisioning_uri(secret: str, account_name: str, issuer: str = "Intelligent National Traffic Enforcement Platform") -> str:
    """An `otpauth://` URI — converting this into a QR code (e.g. with the
    `qrcode` package) is the job of the application (frontend) layer,
    this backend ONLY provides the URI. `issuer`/`account_name` are
    percent-encoded per the otpauth URI convention (they may otherwise
    contain spaces or other characters that are not valid unescaped in a
    URI)."""
    issuer_q = quote(issuer, safe="")
    account_q = quote(account_name, safe="")
    return f"otpauth://totp/{issuer_q}:{account_q}?secret={secret}&issuer={issuer_q}&digits={_DEFAULT_DIGITS}"


def _hotp(secret_bytes: bytes, counter: int, digits: int) -> str:
    counter_bytes = struct.pack(">Q", counter)
    digest = hmac.new(secret_bytes, counter_bytes, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    truncated = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(truncated % (10 ** digits)).zfill(digits)


def generate_totp(secret: str, *, at_time: Optional[float] = None,
                   period: int = _DEFAULT_PERIOD_SECONDS, digits: int = _DEFAULT_DIGITS) -> str:
    secret_bytes = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))
    counter = int((at_time if at_time is not None else time.time()) // period)
    return _hotp(secret_bytes, counter, digits)


def verify_totp(secret: str, code: str, *, period: int = _DEFAULT_PERIOD_SECONDS,
                 digits: int = _DEFAULT_DIGITS, window: int = _DEFAULT_WINDOW) -> bool:
    """Compares `code` against the current window AND the ±`window`
    neighboring windows (tolerance for clock drift/network latency)."""
    now = time.time()
    for offset in range(-window, window + 1):
        candidate = generate_totp(secret, at_time=now + offset * period, period=period, digits=digits)
        if hmac.compare_digest(candidate, code):
            return True
    return False


def generate_numeric_otp(digits: int = 6) -> str:
    """A simple random numeric code for SMS/Email OTP (unlike TOTP, it is
    one-time and must be stored separately server-side and compared —
    this function ONLY generates the code)."""
    return str(secrets.randbelow(10 ** digits)).zfill(digits)

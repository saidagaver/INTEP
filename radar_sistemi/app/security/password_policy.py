"""
app/security/password_policy.py — Password Policy.

`validate_password_strength()` does NOT simply return TRUE/FALSE — it
raises `PasswordPolicyException` (the reason is visible in a clear
message, so the caller can show the user EXACTLY what is missing).

History checking ("last N passwords") is NOT done HERE — this needs
`PasswordHistoryRepository` data, so it is implemented in
`AuthenticationService.change_password()` (see
services/authentication_service.py); this module ONLY answers the
question "is the new password strong enough on its own".
"""
import re
from typing import Optional

from ..config import get_settings
from ..exceptions import PasswordPolicyException

_UPPER_RE = re.compile(r"[A-ZƏÖÜŞÇĞIİ]")
_LOWER_RE = re.compile(r"[a-zəöüşçğıi]")
_DIGIT_RE = re.compile(r"\d")
_SPECIAL_RE = re.compile(r"[^\w\s]")


def validate_password_strength(password: str, username: Optional[str] = None) -> None:
    """Raises `PasswordPolicyException` if it does not comply. If
    `username` is given, it is also checked that the password is NOT THE
    SAME as the username (case-insensitively)."""
    settings = get_settings()
    problems = []

    if len(password) < settings.password_min_length:
        problems.append(f"must be at least {settings.password_min_length} characters")
    if not _UPPER_RE.search(password):
        problems.append("must contain at least one UPPERCASE letter")
    if not _LOWER_RE.search(password):
        problems.append("must contain at least one lowercase letter")
    if not _DIGIT_RE.search(password):
        problems.append("must contain at least one digit")
    if not _SPECIAL_RE.search(password):
        problems.append("must contain at least one special character (e.g. ! @ # $ %)")
    if username and password.strip().lower() == username.strip().lower():
        problems.append("must not be the same as the username")

    if problems:
        raise PasswordPolicyException("Password does not meet policy requirements: " + "; ".join(problems))

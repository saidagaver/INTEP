"""
app/security/hashing.py — password hashing: PBKDF2-HMAC-SHA256, a separate
random salt for each account.

Phase 2F (Password Hash Upgrade Strategy — Phase 1 audit §4/§17 P1-3):
previously the iteration count was FIXED at 100,000 — this is below the
current OWASP recommendation (≥600,000 for PBKDF2-HMAC-SHA256). Now:

- `DEFAULT_ITERATIONS` = the CURRENT constant used for NEW hashes.
- `LEGACY_ITERATIONS` = the constant used WHEN old accounts' hashes were
  CREATED (used only as the DEFAULT value of the `Admin.hash_iterations`/
  `PasswordHistory.hash_iterations` columns, in migration 0005).
- `hash_password`/`verify_password` now ACCEPT an `iterations` parameter
  — the caller (AuthenticationService) must pass EACH account's OWN
  `hash_iterations` value stored in the DB, and must NOT ASSUME a fixed
  value. This prevents old hashes from being INCORRECTLY verified against
  the NEW constant (and therefore all existing users being unable to log
  in).
"""
import hashlib
import hmac
import os

DEFAULT_ITERATIONS = 600_000  # OWASP 2023+ recommendation (PBKDF2-HMAC-SHA256)
LEGACY_ITERATIONS = 100_000   # the ORIGINAL constant for accounts inherited from v4/v5


def hash_password(password: str, salt: bytes, iterations: int = DEFAULT_ITERATIONS) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def new_salt() -> bytes:
    return os.urandom(16)


def verify_password(password: str, salt_hex: str, expected_hash_hex: str,
                     iterations: int = DEFAULT_ITERATIONS) -> bool:
    """`iterations` MUST be the VALUE used WHEN this HASH was created
    (the caller must pass the DB's `hash_iterations` column) — if the
    wrong value is given, even the CORRECT password will be rejected as
    INCORRECT."""
    salt = bytes.fromhex(salt_hex)
    candidate = hash_password(password, salt, iterations).hex()
    return hmac.compare_digest(candidate, expected_hash_hex)

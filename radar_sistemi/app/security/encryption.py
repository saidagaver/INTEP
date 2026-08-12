"""
app/security/encryption.py — encryption of sensitive fields (email,
phone, national ID code, and in the future API keys/certificates).

WHY `cryptography` (Fernet)?
  The Python stdlib has NO authenticated symmetric encryption (AES-GCM/
  CBC) — only `hashlib`/`hmac` (one-way, CANNOT BE REVERSED) are
  available. Where encryption (that can be DECRYPTED) is required,
  "patching" this together (e.g. an XOR stream) is a SERIOUS security
  risk. Fernet (AES-128-CBC + HMAC-SHA256, the PyCA `cryptography`
  library) is an industry-standard, audited choice.

KEY MANAGEMENT: `Settings.encryption_key` (env: `RADAR_ENCRYPTION_KEY`)
— see `config/settings.py`. If the key CHANGES, previously encrypted
data CANNOT BE DECRYPTED — in production the key must not be lost, and a
rotation process must exist (out of scope for this prototype, see
docs/security.md).

USAGE: `encrypt_field()`/`decrypt_field()` — a `None` input returns
`None` (a convenience for optional fields).
"""
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..exceptions import AppException


class DecryptionError(AppException):
    default_error_code = "DECRYPTION_FAILED"
    default_http_status = 500


def _fernet() -> Fernet:
    return Fernet(get_settings().encryption_key.encode("ascii"))


def encrypt_field(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None:
        return None
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_field(ciphertext: Optional[str]) -> Optional[str]:
    if ciphertext is None:
        return None
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise DecryptionError("Decryption failed — the key may have changed or the data may be corrupted") from exc

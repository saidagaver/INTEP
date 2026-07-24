"""
app/security/kms_adapter.py — see
`docs/evidence-integrity-roadmap.md` §4: `EvidenceService.sign()`/
`verify_signature()` PREVIOUSLY created a "signature" using HMAC-SHA256
(a shared secret). EXACTLY what HMAC does NOT PROVIDE (non-repudiation,
independent third-party verification) is explained in detail in the
roadmap document.

This module implements §4 of that document (the CONCRETE integration
point): `SigningAdapter` is a VENDOR-NEUTRAL interface (the SAME Adapter
Pattern AS `integrations/device_adapter.py` AND `core/object_storage.py`),
and `RSASigningAdapter` is a REAL RSA-PSS+SHA256 implementation of it,
built on the `cryptography` library (already an existing dependency) —
a REAL asymmetric key pair, a REAL signature, REAL verification (possible
ONLY with the PUBLIC key).

**What this PROVIDES**: a third party (a court/external auditor) can
obtain `public_key_pem()` and VERIFY the signature ONLY with this key —
they CANNOT CREATE the signature (unlike HMAC, verification is NOT the
same capability as forgery here).

**What this does NOT PROVIDE (yet)**: REAL HSM/KMS custody. This
adapter's `RSASigningAdapter` implementation keeps the PRIVATE KEY IN THE
MEMORY OF THE APPLICATION PROCESS (loaded from
`RADAR_EVIDENCE_SIGNING_KEY_PEM`, or — ONLY in development/testing —
generated ephemerally) — this is still NOT an HSM (a key should never
"leave" the application's memory). For production integration with a
REAL HSM/KMS (AWS KMS/CloudHSM, Azure Key Vault Managed HSM, Google Cloud
KMS/HSM), a NEW class implementing the SAME `SigningAdapter` interface is
written (e.g. `AWSKMSSigningAdapter`, based on `boto3`) —
`EvidenceService` ITSELF does not change (see the §4 table in
`docs/evidence-integrity-roadmap.md`, the "KMS/HSM adapter" row — this IS
the IMPLEMENTATION of that row).

**Key rotation (see
`docs/evidence-integrity-roadmap.md` §4 "Key rotation (real)") is
IMPLEMENTED** — `RotatingSigningKeyRegistry` holds several keys (indexed
by `key_id`), signs ONLY with the CURRENT key, BUT can VERIFY with ANY
registered key. The signature string itself carries the key's id
(`"{key_id}:{hex_signature}"`) — there is NO NEED to add a NEW column to
`EvidenceChain`, `EvidenceService` ITSELF does not change (`sign()`/
`verify()` STILL return/accept a plain string). A certificate chain (PKI)
is STILL out of scope for this file.
"""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


class SigningAdapter(ABC):
    """`EvidenceService` depends ONLY on this interface, NOT on a specific
    backend (local RSA key/AWS KMS/Azure Key Vault) — see the
    module-level comment."""

    @abstractmethod
    def sign(self, content_hash: str) -> str:
        """Creates a signature over `content_hash`, returns a hex-encoded string."""

    @abstractmethod
    def verify(self, content_hash: str, signature: str) -> bool:
        """Verifies using only the PUBLIC key — this method CANNOT CREATE a signature."""

    @abstractmethod
    def public_key_pem(self) -> str:
        """The PUBLIC key (in PEM format) for independent third-party verification."""


class RSASigningAdapter(SigningAdapter):
    """RSA-2048 + PSS padding + SHA256 — a real asymmetric signature (see
    the module comment, sections "What this PROVIDES/does NOT PROVIDE")."""

    _PADDING = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH)

    def __init__(self, private_key_pem: Optional[bytes] = None):
        if private_key_pem:
            loaded_key = serialization.load_pem_private_key(private_key_pem, password=None)
            # Type-safety hardening pass: `load_pem_private_key()` is typed
            # to return a broad union covering every key algorithm the
            # `cryptography` library supports (EC/Ed25519/DSA/post-quantum/
            # ...) — this class's name/contract ("RSASigningAdapter")
            # promises RSA-PSS+SHA256 specifically (see module docstring).
            # `config/settings.py` already fail-fast validates this for the
            # configured evidence-signing key at process startup, but this
            # constructor is also reachable directly (tests, key rotation) —
            # narrowing HERE (not just at the settings boundary) is what
            # actually lets `sign()`/`verify()` below call RSA-only methods
            # without mypy having to take an unverified `Any`-typed key on
            # faith. Never silently narrows: an unsupported key type raises
            # immediately, with the SAME rejection outcome (just clearer and
            # earlier) that calling `.sign()` with RSA-only PSS padding on a
            # non-RSA key would already have produced.
            if not isinstance(loaded_key, rsa.RSAPrivateKey):
                raise ValueError(
                    "RSASigningAdapter yalnız RSA private key qəbul edir "
                    f"(RSA-PSS+SHA256) — alınan açar növü: {type(loaded_key).__name__}"
                )
            self._private_key: rsa.RSAPrivateKey = loaded_key
        else:
            # ONLY development/testing: an ephemeral key, LOST when the
            # process RESTARTS (previous signatures can no longer be
            # verified) — `config/settings.py` MAKES this MANDATORY in
            # production (see the `RADAR_EVIDENCE_SIGNING_KEY_PEM` CHECK,
            # `_build_settings()`).
            self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._public_key: rsa.RSAPublicKey = self._private_key.public_key()

    def sign(self, content_hash: str) -> str:
        signature = self._private_key.sign(content_hash.encode("utf-8"), self._PADDING, hashes.SHA256())
        return signature.hex()

    def verify(self, content_hash: str, signature: str) -> bool:
        try:
            sig_bytes = bytes.fromhex(signature)
        except ValueError:
            return False
        try:
            self._public_key.verify(sig_bytes, content_hash.encode("utf-8"), self._PADDING, hashes.SHA256())
            return True
        except InvalidSignature:
            return False

    def public_key_pem(self) -> str:
        return self._public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")

    def fingerprint(self) -> str:
        """SHA256 fingerprint — for a human-readable reference in the
        key-rotation audit ("which key was rotated to which key") (see
        `services/data_governance_service.py: record_key_rotation`)."""
        return hashlib.sha256(self.public_key_pem().encode("ascii")).hexdigest()[:16]


class RotatingSigningKeyRegistry(SigningAdapter):
    """A registry holding several `RSASigningAdapter`s (indexed by
    `key_id`) — signs ONLY with the CURRENT key, BUT can verify with ANY
    registered key (so that old evidence created BEFORE a key rotation
    can STILL be validated). See the module-level comment, "Key
    rotation"."""

    def __init__(self, initial_private_key_pem: Optional[bytes] = None,
                 initial_key_id: str = "key-1"):
        self._keys: Dict[str, RSASigningAdapter] = {
            initial_key_id: RSASigningAdapter(initial_private_key_pem)
        }
        self._current_key_id = initial_key_id

    @property
    def current_key_id(self) -> str:
        return self._current_key_id

    def sign(self, content_hash: str) -> str:
        raw_signature = self._keys[self._current_key_id].sign(content_hash)
        return f"{self._current_key_id}:{raw_signature}"

    def verify(self, content_hash: str, signature: str) -> bool:
        if ":" not in signature:
            return False
        key_id, raw_signature = signature.split(":", 1)
        adapter = self._keys.get(key_id)
        if adapter is None:
            return False  # unknown/no-longer-existing key id
        return adapter.verify(content_hash, raw_signature)

    def public_key_pem(self, key_id: Optional[str] = None) -> str:
        return self._keys[key_id or self._current_key_id].public_key_pem()

    def fingerprint(self, key_id: Optional[str] = None) -> str:
        return self._keys[key_id or self._current_key_id].fingerprint()

    def list_key_ids(self) -> List[str]:
        return list(self._keys.keys())

    def rotate(self, new_private_key_pem: Optional[bytes] = None) -> str:
        """Adds a NEW key, makes it the CURRENT (signing) key; the
        PREVIOUS key(s) are NOT DELETED — evidence PREVIOUSLY signed with
        them can STILL be validated via `verify()`. Returns: the new
        key's id."""
        new_index = len(self._keys) + 1
        new_key_id = f"key-{new_index}"
        while new_key_id in self._keys:  # theoretical repeat-rotation guard
            new_index += 1
            new_key_id = f"key-{new_index}"
        self._keys[new_key_id] = RSASigningAdapter(new_private_key_pem)
        self._current_key_id = new_key_id
        return new_key_id

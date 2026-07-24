"""tests/security/test_kms_adapter.py — Phase 1 audit tapıntısı (bax
docs/evidence-integrity-roadmap.md §4): `EvidenceService.sign()` ƏVVƏLLƏR
HMAC-SHA256 (paylaşılan sirr) idi — yoxlamaq üçün lazım olan AÇAR eyni
zamanda SAXTA imza yaratmaq üçün DƏ kifayət edirdi (real qeyri-inkarolunma
YOX). Bu testlər `RSASigningAdapter`-in HƏQİQİ asimmetrik xüsusiyyətini
sübut edir: YALNIZ public key ilə (private key olmadan) yoxlama mümkündür,
AMMA imza YARATMAQ mümkün DEYİL."""
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding

from radar_sistemi.app.security.kms_adapter import RSASigningAdapter


def test_sign_then_verify_roundtrips():
    adapter = RSASigningAdapter()
    sig = adapter.sign("abc123")
    assert adapter.verify("abc123", sig) is True


def test_tampered_content_fails_verification():
    adapter = RSASigningAdapter()
    sig = adapter.sign("abc123")
    assert adapter.verify("tampered-content", sig) is False


def test_tampered_signature_fails_verification():
    adapter = RSASigningAdapter()
    sig = adapter.sign("abc123")
    tampered = ("0" if sig[0] != "0" else "1") + sig[1:]
    assert adapter.verify("abc123", tampered) is False


def test_garbage_signature_string_does_not_raise():
    adapter = RSASigningAdapter()
    assert adapter.verify("abc123", "not-valid-hex-!!!") is False


def test_public_key_alone_can_verify_but_cannot_forge_a_new_signature():
    """Bu, HMAC-a qarşı ƏSAS fərqdir: xarici tərəf (məhkəmə/auditor) YALNIZ
    public key ilə mövcud bir imzanı yoxlaya bilər, AMMA yeni, etibarlı bir
    imza YARADA BİLMƏZ (private key olmadan) — HMAC-da isə yoxlama açarı
    elə imza açarının ÖZÜ idi."""
    adapter = RSASigningAdapter()
    content_hash = "abc123"
    signature = adapter.sign(content_hash)

    public_key = serialization.load_pem_public_key(adapter.public_key_pem().encode("ascii"))

    # Public key HƏQİQƏTƏN mövcud imzanı yoxlaya bilir (istisna atmır).
    public_key.verify(
        bytes.fromhex(signature), content_hash.encode("utf-8"),
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
        hashes.SHA256(),
    )

    # Public key obyektinin `sign()` metodu YOXDUR — SAXTA imza yaratmaq
    # STRUKTURCA mümkün deyil (HMAC-dan fərqli olaraq).
    assert not hasattr(public_key, "sign")


def test_two_adapters_have_independent_keys_and_cannot_cross_verify():
    a = RSASigningAdapter()
    b = RSASigningAdapter()
    sig_from_a = a.sign("shared-content")
    assert b.verify("shared-content", sig_from_a) is False


def test_adapter_loads_a_persisted_private_key_pem():
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    adapter1 = RSASigningAdapter(private_key_pem=pem)
    adapter2 = RSASigningAdapter(private_key_pem=pem)  # "proses restart" simulyasiyası

    sig = adapter1.sign("persisted")
    assert adapter2.verify("persisted", sig) is True  # EYNİ açar -> köhnə imza HƏLƏ etibarlıdır


def test_constructor_rejects_a_non_rsa_private_key_pem():
    """Type-safety hardening pass: `RSASigningAdapter.__init__` now
    isinstance-narrows the loaded key to `rsa.RSAPrivateKey` itself
    (previously this check only existed one layer up, in `config/
    settings.py`'s startup validation of `RADAR_EVIDENCE_SIGNING_KEY_PEM`)
    — constructing the adapter directly with a non-RSA (here: EC) key must
    fail immediately and clearly, not with a cryptic error from inside
    `sign()`."""
    ec_key = ec.generate_private_key(ec.SECP256R1())
    pem = ec_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    with pytest.raises(ValueError, match="RSA"):
        RSASigningAdapter(private_key_pem=pem)


# --- RotatingSigningKeyRegistry (production-hardening pass, Phase 8) ---

class TestRotatingSigningKeyRegistry:
    def test_signs_with_key_id_prefix(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        sig = registry.sign("abc")
        assert sig.startswith("key-1:")

    def test_rotation_produces_a_new_key_id_and_changes_signatures(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        assert registry.current_key_id == "key-1"
        new_id = registry.rotate()
        assert new_id == "key-2"
        assert registry.current_key_id == "key-2"
        assert registry.sign("abc").startswith("key-2:")

    def test_old_evidence_remains_verifiable_after_rotation(self):
        """Bu, `docs/evidence-integrity-roadmap.md` §4-ün DƏQİQ tələbidir:
        açar-fırlanmasından SONRA köhnə sübut HƏLƏ DƏ doğrulana bilməlidir."""
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        old_signature = registry.sign("evidence-content")
        registry.rotate()
        registry.rotate()  # bir neçə dəfə fırlanma da problem yaratmamalıdır

        assert registry.verify("evidence-content", old_signature) is True

    def test_new_signature_after_rotation_is_not_verifiable_with_stale_key_reference(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        registry.rotate()
        new_signature = registry.sign("content")
        tampered = "key-1:" + new_signature.split(":", 1)[1]  # başqa açarın id-si ilə "saxta" iddia
        assert registry.verify("content", tampered) is False

    def test_unknown_key_id_in_signature_fails_closed(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        assert registry.verify("content", "key-999:deadbeef") is False

    def test_malformed_signature_without_key_id_fails_closed(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        assert registry.verify("content", "not-a-valid-signature-format") is False

    def test_public_key_pem_available_for_any_registered_key(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        registry.rotate()
        assert "BEGIN PUBLIC KEY" in registry.public_key_pem("key-1")
        assert "BEGIN PUBLIC KEY" in registry.public_key_pem("key-2")
        assert registry.public_key_pem("key-1") != registry.public_key_pem("key-2")

    def test_fingerprint_changes_after_rotation(self):
        from radar_sistemi.app.security.kms_adapter import RotatingSigningKeyRegistry

        registry = RotatingSigningKeyRegistry()
        before = registry.fingerprint()
        registry.rotate()
        after = registry.fingerprint()
        assert before != after

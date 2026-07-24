"""tests/unit/test_settings.py — RADAR_ENV fail-fast regression guard.

Phase 1 audit tapıntısı: `_build_settings()` naməlum/səhv yazılmış
`RADAR_ENV` dəyərini (məs. bir yazı səhvi) ƏVVƏLLƏR SÜKUTLA
`Environment.DEVELOPMENT`-ə salırdı — bu, canlı mühitdə operator
`RADAR_ENV=production` yazmaq NİYYƏTİNDƏ olsa BELƏ, yazı səhvi zamanı
sistemin sükutla efemer/təhlükəsiz-olmayan development konfiqurasiyasında
işə düşməsinə səbəb ola bilərdi — heç bir xəbərdarlıq/uğursuzluq olmadan.
"""
import os

import pytest


def _build_settings_with_env(**env_overrides):
    from radar_sistemi.app.config.settings import _build_settings

    old = {k: os.environ.get(k) for k in env_overrides}
    os.environ.update(env_overrides)
    try:
        return _build_settings()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_unrecognized_radar_env_raises_instead_of_silently_defaulting():
    with pytest.raises(RuntimeError, match="Unknown RADAR_ENV"):
        _build_settings_with_env(RADAR_ENV="prodution")  # typo, deliberately unrecognized


def test_unset_radar_env_still_defaults_to_development():
    old = os.environ.pop("RADAR_ENV", None)
    try:
        from radar_sistemi.app.config.settings import Environment, _build_settings
        settings = _build_settings()
        assert settings.environment is Environment.DEVELOPMENT
    finally:
        if old is not None:
            os.environ["RADAR_ENV"] = old


def test_valid_radar_env_values_still_work():
    from radar_sistemi.app.config.settings import Environment

    for value, expected in [("development", Environment.DEVELOPMENT),
                             ("testing", Environment.TESTING)]:
        settings = _build_settings_with_env(RADAR_ENV=value)
        assert settings.environment is expected


# --- db_backend ---

def test_default_db_backend_is_sqlite():
    settings = _build_settings_with_env()
    assert settings.db_backend == "sqlite"


def test_unrecognized_db_backend_raises():
    with pytest.raises(RuntimeError, match="Unknown RADAR_DB_BACKEND"):
        _build_settings_with_env(RADAR_DB_BACKEND="mysql")


def test_postgres_backend_without_dsn_raises():
    old = os.environ.pop("RADAR_POSTGRES_DSN", None)
    try:
        with pytest.raises(RuntimeError, match="RADAR_POSTGRES_DSN"):
            _build_settings_with_env(RADAR_DB_BACKEND="postgres")
    finally:
        if old is not None:
            os.environ["RADAR_POSTGRES_DSN"] = old


def test_postgres_backend_with_dsn_is_accepted():
    settings = _build_settings_with_env(
        RADAR_DB_BACKEND="postgres", RADAR_POSTGRES_DSN="postgresql://u:p@localhost/radar"
    )
    assert settings.db_backend == "postgres"
    assert settings.postgres_dsn == "postgresql://u:p@localhost/radar"


# --- RADAR_ENV=staging (configuration-parity regression pass) ---
#
# Staging is a real, network-reachable deployment target (see
# docs/STAGING_DEPLOYMENT_RUNBOOK.md) and must share production's
# secret-handling strictness: no automatic/ephemeral fallback for
# RADAR_TOKEN_SIGNING_KEY / RADAR_ENCRYPTION_KEY /
# RADAR_EVIDENCE_SIGNING_KEY_PEM. development/testing keep the existing
# ephemeral fallback behavior unchanged.


def _build_settings_without(remove, **env_overrides):
    """Like `_build_settings_with_env`, but also removes `remove` keys
    from the environment for the duration of the call (restored after)."""
    from radar_sistemi.app.config.settings import _build_settings

    old_removed = {k: os.environ.pop(k, None) for k in remove}
    old_overrides = {k: os.environ.get(k) for k in env_overrides}
    os.environ.update(env_overrides)
    try:
        return _build_settings()
    finally:
        for k, v in old_overrides.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for k, v in old_removed.items():
            if v is not None:
                os.environ[k] = v


def test_staging_env_value_is_recognized():
    from radar_sistemi.app.config.settings import Environment

    settings = _build_settings_with_env(
        RADAR_ENV="staging",
        RADAR_TOKEN_SIGNING_KEY="staging-signing-key",
        RADAR_ENCRYPTION_KEY="staging-encryption-key",
        RADAR_EVIDENCE_SIGNING_KEY_PEM=_generate_rsa_private_key_pem(),
    )
    assert settings.environment is Environment.STAGING
    assert settings.is_staging is True
    assert settings.is_production is False
    assert settings.is_development is False
    assert settings.is_testing is False


def test_staging_requires_persistent_token_signing_key():
    with pytest.raises(RuntimeError, match="RADAR_TOKEN_SIGNING_KEY"):
        _build_settings_without(
            ["RADAR_TOKEN_SIGNING_KEY"],
            RADAR_ENV="staging",
        )


def test_staging_requires_persistent_encryption_key():
    with pytest.raises(RuntimeError, match="RADAR_ENCRYPTION_KEY"):
        _build_settings_without(
            ["RADAR_ENCRYPTION_KEY"],
            RADAR_ENV="staging",
            RADAR_TOKEN_SIGNING_KEY="staging-signing-key",
        )


def test_staging_requires_persistent_evidence_signing_key():
    with pytest.raises(RuntimeError, match="RADAR_EVIDENCE_SIGNING_KEY_PEM"):
        _build_settings_without(
            ["RADAR_EVIDENCE_SIGNING_KEY_PEM"],
            RADAR_ENV="staging",
            RADAR_TOKEN_SIGNING_KEY="staging-signing-key",
            RADAR_ENCRYPTION_KEY="staging-encryption-key",
        )


def test_staging_postgres_backend_without_dsn_raises():
    with pytest.raises(RuntimeError, match="RADAR_POSTGRES_DSN"):
        _build_settings_without(
            ["RADAR_POSTGRES_DSN"],
            RADAR_ENV="staging",
            RADAR_DB_BACKEND="postgres",
        )


def test_staging_postgres_backend_with_dsn_is_accepted():
    settings = _build_settings_with_env(
        RADAR_ENV="staging",
        RADAR_DB_BACKEND="postgres",
        RADAR_POSTGRES_DSN="postgresql://u:p@localhost/radar_staging",
        RADAR_TOKEN_SIGNING_KEY="staging-signing-key",
        RADAR_ENCRYPTION_KEY="staging-encryption-key",
        RADAR_EVIDENCE_SIGNING_KEY_PEM=_generate_rsa_private_key_pem(),
    )
    assert settings.db_backend == "postgres"
    assert settings.postgres_dsn == "postgresql://u:p@localhost/radar_staging"


# --- Production parity: same secret strictness must still hold ---


def test_production_requires_persistent_token_signing_key():
    with pytest.raises(RuntimeError, match="RADAR_TOKEN_SIGNING_KEY"):
        _build_settings_without(
            ["RADAR_TOKEN_SIGNING_KEY"],
            RADAR_ENV="production",
        )


def test_production_requires_persistent_encryption_key():
    with pytest.raises(RuntimeError, match="RADAR_ENCRYPTION_KEY"):
        _build_settings_without(
            ["RADAR_ENCRYPTION_KEY"],
            RADAR_ENV="production",
            RADAR_TOKEN_SIGNING_KEY="prod-signing-key",
        )


def test_production_requires_persistent_evidence_signing_key():
    with pytest.raises(RuntimeError, match="RADAR_EVIDENCE_SIGNING_KEY_PEM"):
        _build_settings_without(
            ["RADAR_EVIDENCE_SIGNING_KEY_PEM"],
            RADAR_ENV="production",
            RADAR_TOKEN_SIGNING_KEY="prod-signing-key",
            RADAR_ENCRYPTION_KEY="prod-encryption-key",
        )


# --- development/testing: ephemeral secret fallback stays unchanged ---


def test_development_still_allows_ephemeral_secrets():
    settings = _build_settings_without(
        ["RADAR_TOKEN_SIGNING_KEY", "RADAR_ENCRYPTION_KEY", "RADAR_EVIDENCE_SIGNING_KEY_PEM"],
        RADAR_ENV="development",
    )
    assert settings.token_signing_key
    assert settings.encryption_key
    assert settings.evidence_signing_private_key_pem is None


def test_testing_still_allows_ephemeral_secrets():
    settings = _build_settings_without(
        ["RADAR_TOKEN_SIGNING_KEY", "RADAR_ENCRYPTION_KEY", "RADAR_EVIDENCE_SIGNING_KEY_PEM"],
        RADAR_ENV="testing",
    )
    assert settings.token_signing_key
    assert settings.encryption_key
    assert settings.evidence_signing_private_key_pem is None


# --- Evidence signing key must be RSA (RSASigningAdapter is RSA-only,
# see security/kms_adapter.py) — applies regardless of environment, since
# an accepted EC/Ed25519 key would only fail later, at the first sign()
# call, instead of at startup. ---


def _generate_rsa_private_key_pem() -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


def _generate_ec_private_key_pem() -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


def test_evidence_signing_key_rejects_ec_key():
    with pytest.raises(RuntimeError, match="must be an RSA private key"):
        _build_settings_with_env(
            RADAR_EVIDENCE_SIGNING_KEY_PEM=_generate_ec_private_key_pem()
        )


def test_evidence_signing_key_accepts_rsa_key():
    pem = _generate_rsa_private_key_pem()
    settings = _build_settings_with_env(RADAR_EVIDENCE_SIGNING_KEY_PEM=pem)
    assert settings.evidence_signing_private_key_pem == pem


def test_evidence_signing_key_rejects_malformed_pem():
    with pytest.raises(RuntimeError, match="not a valid"):
        _build_settings_with_env(
            RADAR_EVIDENCE_SIGNING_KEY_PEM="not-a-real-pem-at-all"
        )

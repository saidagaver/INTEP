"""
app/config/settings.py — v6: Production-Grade Configuration System.

Configuration is loaded from environment variables so the same
application artifact can be deployed across development, testing,
staging, and production environments without source-code changes.

Country and timezone are deployment-level configuration:

    RADAR_COUNTRY_CODE=AZ
    RADAR_TIMEZONE=Asia/Baku

Examples:

    RADAR_COUNTRY_CODE=AZ
    RADAR_TIMEZONE=Asia/Baku

    RADAR_COUNTRY_CODE=TR
    RADAR_TIMEZONE=Europe/Istanbul

The application core must not hardcode country-specific deployment
settings. Country-specific behavior is resolved through country
profiles and configuration.

Secrets are loaded exclusively from environment variables in
production environments.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Optional


class Environment(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


# Environments that require production-grade secret validation (the
# REQUIRED RADAR_TOKEN_SIGNING_KEY/RADAR_ENCRYPTION_KEY/
# RADAR_EVIDENCE_SIGNING_KEY_PEM — automatic/ephemeral fallback is
# FORBIDDEN). `staging` shares the SAME secret strictness as
# `production` (it is a real, network-exposed environment) — ONLY
# `development`/`testing` are allowed an ephemeral fallback (see
# `_build_settings()` below).
_ENVIRONMENTS_REQUIRING_PERSISTENT_SECRETS = frozenset(
    {
        Environment.STAGING,
        Environment.PRODUCTION,
    }
)


def _env_str(
    key: str,
    default: str,
) -> str:
    """
    Read a string environment variable.

    Empty values are treated as the provided default.
    """
    value = os.environ.get(key)

    if value is None:
        return default

    value = value.strip()

    return value if value else default


def _env_int(
    key: str,
    default: int,
) -> int:
    """
    Read an integer environment variable.

    Invalid values safely fall back to the default.
    """
    try:
        return int(
            os.environ.get(
                key,
                default,
            )
        )

    except (
        TypeError,
        ValueError,
    ):
        return default


def _env_float(
    key: str,
    default: float,
) -> float:
    """
    Read a floating-point environment variable.

    Invalid values safely fall back to the default.
    """
    try:
        return float(
            os.environ.get(
                key,
                default,
            )
        )

    except (
        TypeError,
        ValueError,
    ):
        return default


def _env_bool(
    key: str,
    default: bool,
) -> bool:
    """
    Read a boolean environment variable.
    """
    value = os.environ.get(key)

    if value is None:
        return default

    return value.strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


@dataclass(frozen=True)
class Settings:
    """
    Immutable application configuration.

    The configuration is intentionally environment-driven so that
    the same codebase can be deployed in different countries and
    environments without source-code modifications.
    """

    # ------------------------------------------------------------------
    # Deployment / localization
    # ------------------------------------------------------------------

    environment: Environment

    country_code: str

    timezone: str

    # ------------------------------------------------------------------
    # Database
    # ------------------------------------------------------------------

    db_path: str

    db_pool_size: int

    # Final closure pass: bounds how many SQLite WRITE transactions
    # (BEGIN IMMEDIATE .. COMMIT/ROLLBACK) may be in flight at once —
    # see `core/database.py: Database._writer_gate` for the root-cause
    # analysis this setting exists to address (a real, reproduced
    # concurrency defect under sustained high write concurrency).
    # Deliberately SEPARATE from `db_pool_size` (which bounds total
    # pooled connections, used for both reads and writes) — a busy
    # multi-reader/few-writer workload wants a LARGE pool but a SMALL
    # writer gate. Not used by the PostgreSQL backend (real MVCC has no
    # single-writer limitation).
    db_max_concurrent_writers: int

    db_busy_timeout_ms: int

    db_retry_attempts: int

    db_retry_backoff_seconds: float

    # Production-hardening pass: `db_backend` can be "sqlite" (default,
    # fully tested) or "postgres" (see `core/database_postgres.py`,
    # `docs/postgres-migration.md` — the code has been written, but no
    # real Postgres server exists in this sandbox, so INTEGRATION
    # TESTING HAS NOT BEEN PERFORMED).
    db_backend: str

    postgres_dsn: Optional[str]

    postgres_statement_timeout_ms: int

    # ------------------------------------------------------------------
    # Data retention
    # ------------------------------------------------------------------

    record_retention_days: int

    audit_log_retention_days: int

    login_history_retention_days: int

    radar_health_retention_days: int

    stale_cache_minutes: int

    # ------------------------------------------------------------------
    # Authentication / password policy
    # ------------------------------------------------------------------

    max_login_attempt: int

    lockout_minutes: int

    password_expiry_days: int

    password_history_size: int

    password_min_length: int

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    session_ttl_minutes: int

    refresh_token_ttl_days: int

    session_idle_timeout_minutes: int

    max_concurrent_sessions: int

    # ------------------------------------------------------------------
    # Rate limiting / abuse prevention
    # ------------------------------------------------------------------

    login_rate_limit_per_ip: int

    login_rate_limit_window_minutes: int

    captcha_after_attempts: int

    # Phase 1 audit: GENERAL (non-login) per-IP sliding-window limit for
    # the HTTP API layer (see `api/rate_limit.py`).
    api_rate_limit_per_ip: int

    api_rate_limit_window_seconds: int

    # ------------------------------------------------------------------
    # OTP
    # ------------------------------------------------------------------

    otp_length: int

    otp_ttl_minutes: int

    # ------------------------------------------------------------------
    # AI / OCR
    # ------------------------------------------------------------------

    ocr_confidence_threshold: float

    # ------------------------------------------------------------------
    # Object storage (evidence/photo archival — see `core/object_storage.py`)
    # ------------------------------------------------------------------

    archive_storage_dir: str

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    log_dir: str

    log_level: str

    log_max_bytes: int

    log_backup_count: int

    # ------------------------------------------------------------------
    # Secrets
    # ------------------------------------------------------------------

    token_signing_key: str = field(
        repr=False
    )

    encryption_key: str = field(
        repr=False,
        default="",
    )

    # Phase 1 audit finding (see docs/evidence-integrity-roadmap.md §4):
    # the REAL asymmetric (RSA) signing key for `EvidenceService`. If
    # `None`, `RSASigningAdapter` generates an EPHEMERAL key pair for
    # development/testing (THIS IS FORBIDDEN in production, see
    # `_build_settings()`).
    evidence_signing_private_key_pem: Optional[str] = field(
        repr=False,
        default=None,
    )

    # ------------------------------------------------------------------
    # Convenience properties
    # ------------------------------------------------------------------

    @property
    def is_production(self) -> bool:
        """
        Return True when running in production.
        """
        return (
            self.environment
            is Environment.PRODUCTION
        )

    @property
    def is_staging(self) -> bool:
        """
        Return True when running in staging.
        """
        return (
            self.environment
            is Environment.STAGING
        )

    @property
    def is_testing(self) -> bool:
        """
        Return True when running in testing.
        """
        return (
            self.environment
            is Environment.TESTING
        )

    @property
    def is_development(self) -> bool:
        """
        Return True when running in development.
        """
        return (
            self.environment
            is Environment.DEVELOPMENT
        )


def _build_settings() -> Settings:
    """
    Build immutable application settings from environment variables.
    """

    # --------------------------------------------------------------
    # Environment
    # --------------------------------------------------------------

    env_name = _env_str(
        "RADAR_ENV",
        "development",
    ).lower()

    try:
        environment = Environment(env_name)

    except ValueError as exc:
        # Phase 1 audit finding: PREVIOUSLY this branch would SILENTLY
        # fall back to `Environment.DEVELOPMENT` — if an operator made a
        # typo when setting `RADAR_ENV=production` (e.g. "prodution";
        # whitespace and case mistakes are already handled by `.lower()`,
        # but not a genuinely WRONG word), the system would SILENTLY drop
        # into development mode (ephemeral, process-local
        # `RADAR_TOKEN_SIGNING_KEY`/`RADAR_ENCRYPTION_KEY`, WITHOUT the
        # mandatory secret validation) — this could create a
        # configuration weakness that would NEVER be detected in a live
        # environment. Now an UNRECOGNIZED (non-empty) value is EXPLICITLY
        # REJECTED with a failure — "fail fast" instead of "silently fall
        # back to the least secure mode".
        raise RuntimeError(
            f"Unknown RADAR_ENV value: {env_name!r} — valid values: "
            f"{[e.value for e in Environment]}. Does NOT silently fall back "
            f"to 'development' (that could create a security configuration "
            f"weakness that would go undetected in a live environment)."
        ) from exc

    # --------------------------------------------------------------
    # Project root
    # --------------------------------------------------------------

    base_dir = Path(__file__).resolve().parents[3]

    # --------------------------------------------------------------
    # Database defaults
    # --------------------------------------------------------------

    if environment is Environment.TESTING:

        default_db = ":memory:"

    else:

        default_db = str(
            base_dir
            / "radar_sistemi.db"
        )

    # --------------------------------------------------------------
    # Database backend — see docs/postgres-migration.md: "sqlite" is
    # fully tested and is the default; "postgres" is implemented
    # (core/database_postgres.py) and validated against a real,
    # containerized PostgreSQL server (see docker-compose.postgres.yml).
    # --------------------------------------------------------------

    db_backend = _env_str("RADAR_DB_BACKEND", "sqlite").lower()

    if db_backend not in ("sqlite", "postgres"):
        raise RuntimeError(
            f"Unknown RADAR_DB_BACKEND value: {db_backend!r} — valid values: "
            f"'sqlite', 'postgres'. Does NOT silently fall back to 'sqlite' "
            f"(same fail-fast principle as the RADAR_ENV check above)."
        )

    postgres_dsn = os.environ.get("RADAR_POSTGRES_DSN")

    if db_backend == "postgres" and not postgres_dsn:
        raise RuntimeError(
            "RADAR_DB_BACKEND=postgres is set, but RADAR_POSTGRES_DSN "
            "was not provided. Example: postgresql://user:pass@host:5432/radar"
        )

    # --------------------------------------------------------------
    # Country / timezone configuration
    # --------------------------------------------------------------

    country_code = _env_str(
        "RADAR_COUNTRY_CODE",
        "AZ",
    ).upper()

    timezone = _env_str(
        "RADAR_TIMEZONE",
        "Asia/Baku",
    )

    # --------------------------------------------------------------
    # Token signing key
    # --------------------------------------------------------------

    signing_key = os.environ.get(
        "RADAR_TOKEN_SIGNING_KEY"
    )

    if not signing_key:

        # Development/testing fallback.
        #
        # This key is intentionally ephemeral.
        # Restarting the process invalidates tokens.
        #
        # Production MUST provide a persistent secret through
        # RADAR_TOKEN_SIGNING_KEY.

        signing_key = secrets.token_hex(32)

        if (
            environment
            in _ENVIRONMENTS_REQUIRING_PERSISTENT_SECRETS
        ):

            raise RuntimeError(
                "RADAR_TOKEN_SIGNING_KEY is required "
                "in staging/production. Automatic temporary "
                "keys are not allowed."
            )

    # --------------------------------------------------------------
    # Encryption key
    # --------------------------------------------------------------

    encryption_key = os.environ.get(
        "RADAR_ENCRYPTION_KEY"
    )

    if not encryption_key:

        # Fernet key for encrypted PII fields.
        #
        # Development/testing fallback is ephemeral.
        #
        # Production MUST provide a persistent key
        # through RADAR_ENCRYPTION_KEY.

        from cryptography.fernet import Fernet

        encryption_key = (
            Fernet.generate_key()
            .decode("ascii")
        )

        if (
            environment
            in _ENVIRONMENTS_REQUIRING_PERSISTENT_SECRETS
        ):

            raise RuntimeError(
                "RADAR_ENCRYPTION_KEY is required "
                "in staging/production. Automatic temporary "
                "keys are not allowed."
            )

    # --------------------------------------------------------------
    # Evidence signing key (Phase 1 audit — see
    # docs/evidence-integrity-roadmap.md §4: migration from the HMAC
    # "signature" placeholder to a real asymmetric (RSA) signature)
    # --------------------------------------------------------------

    evidence_signing_private_key_pem = os.environ.get(
        "RADAR_EVIDENCE_SIGNING_KEY_PEM"
    )

    if not evidence_signing_private_key_pem:

        # Left as `None` — `RSASigningAdapter` will generate an ephemeral
        # key pair itself for development/testing (see
        # `security/kms_adapter.py`). Production MUST provide a
        # PEM-encoded RSA private key (either exported from a real
        # HSM/KMS or at least a persistently stored key) — otherwise
        # EVERY process restart would render ALL previously signed
        # evidence unverifiable.
        evidence_signing_private_key_pem = None

        if (
            environment
            in _ENVIRONMENTS_REQUIRING_PERSISTENT_SECRETS
        ):

            raise RuntimeError(
                "RADAR_EVIDENCE_SIGNING_KEY_PEM is required "
                "in staging/production. Automatic temporary "
                "signing keys are not allowed (every process "
                "restart would invalidate all previously signed evidence)."
            )

    else:

        # `RSASigningAdapter` (see `security/kms_adapter.py`) ONLY
        # supports RSA-PSS+SHA256 — EC/Ed25519/other key types can be
        # loaded SUCCESSFULLY as PEM, BUT will blow up on the first
        # `sign()` call (with RSA-specific PSS padding parameters). We
        # catch this at process STARTUP (fail-fast), not on the first
        # signing attempt.
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa as _rsa

        try:
            _parsed_evidence_key = serialization.load_pem_private_key(
                evidence_signing_private_key_pem.encode("utf-8"),
                password=None,
            )

        except Exception as exc:

            raise RuntimeError(
                "RADAR_EVIDENCE_SIGNING_KEY_PEM is not a valid "
                "PEM-encoded private key."
            ) from exc

        if not isinstance(
            _parsed_evidence_key,
            _rsa.RSAPrivateKey,
        ):

            raise RuntimeError(
                "RADAR_EVIDENCE_SIGNING_KEY_PEM must be an RSA private "
                "key. RSASigningAdapter only supports RSA-PSS+SHA256 "
                "(see security/kms_adapter.py) — EC and other key types "
                "are not accepted."
            )

    # --------------------------------------------------------------
    # Build immutable configuration
    # --------------------------------------------------------------

    return Settings(

        # ----------------------------------------------------------
        # Deployment / localization
        # ----------------------------------------------------------

        environment=environment,

        country_code=country_code,

        timezone=timezone,

        # ----------------------------------------------------------
        # Database
        # ----------------------------------------------------------

        db_path=_env_str(
            "RADAR_DB_PATH",
            default_db,
        ),

        db_pool_size=_env_int(
            "RADAR_DB_POOL_SIZE",
            5,
        ),

        db_max_concurrent_writers=_env_int(
            "RADAR_DB_MAX_CONCURRENT_WRITERS",
            2,
        ),

        db_busy_timeout_ms=_env_int(
            "RADAR_DB_BUSY_TIMEOUT_MS",
            5000,
        ),

        db_retry_attempts=_env_int(
            "RADAR_DB_RETRY_ATTEMPTS",
            3,
        ),

        db_retry_backoff_seconds=_env_float(
            "RADAR_DB_RETRY_BACKOFF_SECONDS",
            0.1,
        ),

        db_backend=db_backend,

        postgres_dsn=postgres_dsn,

        postgres_statement_timeout_ms=_env_int(
            "RADAR_POSTGRES_STATEMENT_TIMEOUT_MS",
            30000,
        ),

        # ----------------------------------------------------------
        # Data retention
        # ----------------------------------------------------------

        record_retention_days=_env_int(
            "RADAR_RECORD_RETENTION_DAYS",
            90,
        ),

        audit_log_retention_days=_env_int(
            "RADAR_AUDIT_LOG_RETENTION_DAYS",
            365,
        ),

        login_history_retention_days=_env_int(
            "RADAR_LOGIN_HISTORY_RETENTION_DAYS",
            365,
        ),

        radar_health_retention_days=_env_int(
            "RADAR_HEALTH_RETENTION_DAYS",
            30,
        ),

        stale_cache_minutes=_env_int(
            "RADAR_STALE_CACHE_MINUTES",
            30,
        ),

        # ----------------------------------------------------------
        # Authentication / password policy
        # ----------------------------------------------------------

        max_login_attempt=_env_int(
            "RADAR_MAX_LOGIN_ATTEMPT",
            5,
        ),

        lockout_minutes=_env_int(
            "RADAR_LOCKOUT_MINUTES",
            30,
        ),

        password_expiry_days=_env_int(
            "RADAR_PASSWORD_EXPIRY_DAYS",
            90,
        ),

        password_history_size=_env_int(
            "RADAR_PASSWORD_HISTORY_SIZE",
            5,
        ),

        password_min_length=_env_int(
            "RADAR_PASSWORD_MIN_LENGTH",
            12,
        ),

        # ----------------------------------------------------------
        # Session management
        # ----------------------------------------------------------

        session_ttl_minutes=_env_int(
            "RADAR_SESSION_TTL_MINUTES",
            60,
        ),

        refresh_token_ttl_days=_env_int(
            "RADAR_REFRESH_TOKEN_TTL_DAYS",
            30,
        ),

        session_idle_timeout_minutes=_env_int(
            "RADAR_SESSION_IDLE_TIMEOUT_MINUTES",
            20,
        ),

        max_concurrent_sessions=_env_int(
            "RADAR_MAX_CONCURRENT_SESSIONS",
            3,
        ),

        # ----------------------------------------------------------
        # Rate limiting
        # ----------------------------------------------------------

        login_rate_limit_per_ip=_env_int(
            "RADAR_LOGIN_RATE_LIMIT_PER_IP",
            20,
        ),

        login_rate_limit_window_minutes=_env_int(
            "RADAR_LOGIN_RATE_LIMIT_WINDOW_MINUTES",
            15,
        ),

        captcha_after_attempts=_env_int(
            "RADAR_CAPTCHA_AFTER_ATTEMPTS",
            3,
        ),

        api_rate_limit_per_ip=_env_int(
            "RADAR_API_RATE_LIMIT_PER_IP",
            120,
        ),

        api_rate_limit_window_seconds=_env_int(
            "RADAR_API_RATE_LIMIT_WINDOW_SECONDS",
            60,
        ),

        # ----------------------------------------------------------
        # OTP
        # ----------------------------------------------------------

        otp_length=_env_int(
            "RADAR_OTP_LENGTH",
            6,
        ),

        otp_ttl_minutes=_env_int(
            "RADAR_OTP_TTL_MINUTES",
            5,
        ),

        # ----------------------------------------------------------
        # AI / OCR
        # ----------------------------------------------------------

        ocr_confidence_threshold=_env_float(
            "RADAR_OCR_THRESHOLD",
            70.0,
        ),

        # ----------------------------------------------------------
        # Object storage
        # ----------------------------------------------------------

        archive_storage_dir=_env_str(
            "RADAR_ARCHIVE_STORAGE_DIR",
            str(
                base_dir
                / "archive_storage"
            ),
        ),

        # ----------------------------------------------------------
        # Logging
        # ----------------------------------------------------------

        log_dir=_env_str(
            "RADAR_LOG_DIR",
            str(
                base_dir
                / "logs"
            ),
        ),

        log_level=_env_str(
            "RADAR_LOG_LEVEL",
            (
                "DEBUG"
                if environment
                is not Environment.PRODUCTION
                else "INFO"
            ),
        ),

        log_max_bytes=_env_int(
            "RADAR_LOG_MAX_BYTES",
            5 * 1024 * 1024,
        ),

        log_backup_count=_env_int(
            "RADAR_LOG_BACKUP_COUNT",
            5,
        ),

        # ----------------------------------------------------------
        # Secrets
        # ----------------------------------------------------------

        token_signing_key=signing_key,

        encryption_key=encryption_key,

        evidence_signing_private_key_pem=evidence_signing_private_key_pem,
    )


@lru_cache(
    maxsize=1
)
def get_settings() -> Settings:
    """
    Return the process-wide immutable Settings instance.

    Environment variables are intentionally read once per process.

    Tests that need to rebuild configuration may call:

        get_settings.cache_clear()

    before calling get_settings() again.
    """

    return _build_settings()
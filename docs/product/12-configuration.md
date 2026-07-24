# 12. Configuration

## Configuration Model — Implemented, Validated

All runtime configuration is supplied via environment variables (see
`.env.example` for the complete, documented list, and
`radar_sistemi/app/config/settings.py` for the authoritative parsing and
validation logic). There is no separate configuration file format to
maintain — this keeps configuration container/orchestrator-native
(Docker Compose `environment:`, Kubernetes `ConfigMap`/`Secret`).

## Fail-Fast Validation — Implemented, Validated

When `RADAR_ENV=production`, the application validates required secrets
(`RADAR_TOKEN_SIGNING_KEY`, `RADAR_ENCRYPTION_KEY`,
`RADAR_EVIDENCE_SIGNING_KEY_PEM`) and required backend configuration
(e.g. `RADAR_POSTGRES_DSN` when `RADAR_DB_BACKEND=postgres`) at startup.
Missing or invalid configuration raises immediately, rather than the
application starting in a silently insecure or broken state. An
unrecognized `RADAR_ENV` value is also rejected at startup rather than
silently defaulting.

## Configuration Categories

| Category | Examples |
|---|---|
| Environment / localization | `RADAR_ENV`, `RADAR_COUNTRY_CODE`, `RADAR_TIMEZONE` |
| Database | `RADAR_DB_BACKEND`, `RADAR_DB_PATH`, `RADAR_POSTGRES_DSN`, pool sizing, retry/backoff |
| Secrets | `RADAR_TOKEN_SIGNING_KEY`, `RADAR_ENCRYPTION_KEY`, `RADAR_EVIDENCE_SIGNING_KEY_PEM` |
| Object storage | `RADAR_ARCHIVE_STORAGE_DIR` |
| Rate limiting | Login and API rate-limit thresholds and windows |
| Password / session policy | Minimum length, history size, expiry, lockout, session TTL, concurrent-session limit |
| OTP / OCR | OTP length/TTL, OCR confidence threshold |
| Retention | Per-table retention windows (records, audit log, login history, health telemetry) |
| Logging | Log directory, level, rotation size/backup count |

## Country/Locale Configuration — Implemented, Validated (software logic)

See [17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md)
for the country-profile abstraction
(`radar_sistemi/app/validators/country_profiles/`) that lets
license-plate/VIN validation rules be adapted per deploying country via
`RADAR_COUNTRY_CODE`, without a code fork.

## Secret Rotation

Token-signing, encryption, and evidence-signing keys can be rotated by
supplying new values and restarting the application (evidence-signing
key rotation additionally preserves prior keys for verifying
historically signed evidence — see
[07-evidence-and-cryptographic-integrity.md](07-evidence-and-cryptographic-integrity.md)).
There is no automated secret-rotation scheduler bundled with the
platform; rotation cadence and automation is expected to be governed by
the deploying organization's own secrets-management infrastructure
(e.g. HashiCorp Vault, a cloud KMS, or a Kubernetes External Secrets
Operator), which is **Customer-Provided**.

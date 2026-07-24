# Intelligent National Traffic Enforcement Platform — Security Architecture (Phase 3)

This document explains how the "Phase 3 – Building the Security Architecture"
requirements document has been implemented AND how it aligns with
international principles (§20). Every item explicitly indicates WHICH FILE
it lives in and what remains at an ILLUSTRATIVE/PREPARATORY stage — the
goal is to avoid creating a FALSE sense of security.

## 1. Authentication

| Requirement | Status | File |
|---|---|---|
| PBKDF2-HMAC-SHA256, 100k iterations, unique salt | ✅ COMPLETE | `security/hashing.py` |
| Argon2 readiness | 📝 Documented (hashing.py is the single place that would need to change) | — |
| Password policy (12 characters, upper/lower/digit/special, must differ from username) | ✅ COMPLETE | `security/password_policy.py` |
| Ban on reusing the last 5 passwords | ✅ COMPLETE | `services/authentication_service.py`, `PasswordHistory` table |
| Password expiry after 90 days | ✅ COMPLETE | `Settings.password_expiry_days` |
| MFA — TOTP (Google Authenticator) | ✅ COMPLETE (RFC 6238, stdlib-only) | `security/mfa.py` |
| MFA — SMS/Email OTP | ✅ COMPLETE (code generation/verification), DELIVERY is a stub | `authentication_service.send_otp_challenge/verify_otp_challenge` |
| MFA — Hardware Token | 📝 Documented, NOT IMPLEMENTED | — |

## 2. Authorization (RBAC)

| Requirement | Status | File |
|---|---|---|
| Roles: SuperAdmin/SystemAdmin/Traffic Authority Operator/Auditor/Support/ReadOnly/Monitoring Operator | ✅ COMPLETE | `services/authorization_service.py` |
| Permission system (CAN_*) | ✅ COMPLETE, bound to EVERY sensitive method | `security/rbac.py: require_permission` |
| Dynamic permissions (new permissions without code changes) | ✅ COMPLETE | `AuthorizationService.create_permission/grant_permission` (`CAN_MANAGE_ROLES`) |
| Principle of Least Privilege | ✅ The role-to-permission map is built around least-privilege (e.g. `ReadOnly` holds no permissions at all) | `authorization_service.py` |

**Fixed (internal audit finding)**: `test_authorization_coverage.py`
(the existing AST-based regression guard) ONLY scans method PARAMETERS
shaped like `actor_username` AND DELIBERATELY excludes methods prefixed
with `get_`/`list_` (under the assumption that "a getter doesn't mutate
privileges") — this assumption turned out to be WRONG for methods that
READ PII WITHOUT MUTATING anything. Three REAL gaps were found and closed:
`VehicleService.get_by_vin/get_by_plate/get_current_owner/
get_ownership_history` (owner name/phone PII could be read with NO
permission check at all — now requires `CAN_MANAGE_VEHICLES`),
`SecurityMonitoringService.get_dashboard()` (locked accounts/failed-login
IPs — now requires the NEW `CAN_VIEW_SECURITY_DASHBOARD`), and
`RetentionService`'s bulk-deletion methods (the human-initiated
`trigger_purge_as`/`trigger_cleanup_as` calls now require the NEW
`CAN_MANAGE_RETENTION` — the system/cron invocation path is UNCHANGED).
See `tests/integration/services/test_rbac_gaps_phase1.py`.

## 3. Session Management

| Requirement | Status | File |
|---|---|---|
| Session ID/Login Time/Expiration/IP/Browser/Device | ✅ COMPLETE | `Session` table (migrations/0002) |
| Device Fingerprint | ✅ Column exists, populated by the caller | `Session.device_fingerprint` (migrations/0003) |
| Session Timeout (inactive sessions closed) | ✅ COMPLETE (idle timeout, sliding) | `AuthenticationService.verify_session` |
| Administrators can revoke any session | ✅ COMPLETE, protected by RBAC (`CAN_MANAGE_USERS`) | `revoke_session_as_admin` |
| Concurrent Session Control | ✅ COMPLETE (oldest session auto-revoked once the limit is exceeded) | `Settings.max_concurrent_sessions` |
| **Refresh token reuse detection** | ✅ COMPLETE — if a refresh token that has already been rotated (revoked) is presented AGAIN, this is treated as a THEFT SIGNAL: ALL of the user's sessions are bulk-revoked, a `SECURITY.refresh_token_reuse_detected` audit entry is written, and an admin notification is sent. A token that was "never issued" (unknown) does NOT trigger the same drastic response (it is simply rejected) — the two cases are clearly distinguished | `AuthenticationService.refresh()`, `AdminRepository.get_session_by_refresh_hash_including_revoked()` |

## 4. Login Protection

| Requirement | Status | File |
|---|---|---|
| 5 failed attempts -> 30 minute lockout | ✅ COMPLETE | `Settings.max_login_attempt/lockout_minutes` |
| Audit record | ✅ COMPLETE | `LoginHistory` + `AuditLog` (SECURITY) |
| Admin notification | ✅ COMPLETE (via NotificationService, delivery is a stub) | `_notify_admin_of_lockout` |
| Per-IP rate limiting | ✅ COMPLETE (sliding-window rate limiter) | `security/rate_limiter.py` |
| Per-user rate limiting | ✅ COMPLETE | `authentication_service.py` |
| CAPTCHA readiness | ✅ Signaling method exists (`requires_captcha`), NO ACTUAL VERIFICATION | `rate_limiter.should_require_captcha` |

## 5. Audit Trail

| Requirement | Status | File |
|---|---|---|
| Who/what/when/IP/device/browser/success/duration/before/after | ✅ COMPLETE | `AuditLog` schema |
| Audit records CANNOT be modified/deleted | ✅ COMPLETE — enforced at the DB LEVEL (SQLite trigger) | `migrations/0003: trg_auditlog_no_update/no_delete` |
| Hash-based protection | ✅ COMPLETE (hash chain, same logic as EvidenceChain) | `AuditRepository.insert`, `AuditService.verify_integrity()` |

## 6. SQL Injection Protection
✅ **COMPLETE.** All queries are `?`-parameterized prepared statements
(`core/database.py: QueryBuilder`, all repositories). Nowhere is user data
placed into SQL via f-strings/`%`/`.format()` — see
`tests/security/test_security_hardening.py:
test_repository_uses_parametrized_queries_not_string_concat`.

## 7. XSS Protection
📝 **Documented, NOT IMPLEMENTED.** There is currently no Web Panel/HTML
rendering (`app/api/` contains none). HTML Escape/Output Encoding/Input
Validation principles are noted for a future frontend layer.

## 8. CSRF Protection
📝 **Documented, NOT IMPLEMENTED.** The REST API layer has not been built
yet. CSRF Token/SameSite Cookie/Origin Validation must be added TOGETHER
WITH the `app/api/` integration (see the README "Path to Production").

## 9. Input Validation
✅ **COMPLETE.** Plate, VIN (ISO 3779 + North American check digit), Radar
Code, GPS (lat/lon range), Speed (plausibility threshold), Timestamp
(timezone-aware, future-date rejection) — see `app/validators/`.

## 10. Encryption

| Requirement | Status |
|---|---|
| Email/Phone/Personal data | ✅ COMPLETE — Fernet (AES-128-CBC+HMAC), see `security/encryption.py`, `VehicleRepository` |
| API keys/Certificates | 📝 Infrastructure NOT YET present (no API keys are stored) — the mechanism (`encrypt_field`) is READY |

**Why `cryptography` (a new dependency)?** The Python stdlib has NO
reversible (encryption, as opposed to `hashlib`/`hmac`) symmetric cipher.
Writing your own primitives (see OWASP "Cryptographic Failures") is FAR
RISKIER than using a proven library — see the comment in `requirements.txt`.

## 11. Secret Management
✅ **COMPLETE.** No secret exists in code — all of them live in `Settings`
(env-var-based, see `config/settings.py`): `RADAR_TOKEN_SIGNING_KEY`,
`RADAR_ENCRYPTION_KEY`, `RADAR_EVIDENCE_SIGNING_KEY_PEM` (see §13).
In production these MUST be supplied (a `RuntimeError` is raised
otherwise) — in development a temporary, process-local fallback is
generated ONLY.

**Fixed (internal audit finding)**: `RADAR_ENV` PREVIOUSLY fell back
SILENTLY to `development` on an unrecognized/misspelled value (e.g. a
"prodution" typo) — even if the operator's INTENT was to set
`RADAR_ENV=production`, a single typo could silently start the system in
an ephemeral, non-hardened development configuration (WITHOUT the
production secret checks). Now an UNRECOGNIZED (non-empty) value is
REJECTED with a `RuntimeError` — see `config/settings.py: _build_settings()`.

## 12. File Security
✅ **COMPLETE (at the metadata level).** MIME allowlist, size limit,
filename sanitization — see `app/validators/file_security.py`. NOTE: a
raw file upload pipeline does not exist yet (see the README "No image
capability required") — the validators operate on the metadata inside
`PassEventDTO`; once a real file-upload API is built, the SAME functions
will be applied directly.

## 13. Evidence Integrity
✅ **COMPLETE (with a real asymmetric signature).** SHA256
hash + Timestamp + hash chain (`EvidenceChain`) + **RSA-2048/
PSS/SHA256 signature** (`security/kms_adapter.py: RSASigningAdapter` —
REPLACING the earlier HMAC placeholder, see below) + **Chain of Custody**
(`ChainOfCustodyLog` — who/when/which operation — CREATED/VIEWED/
EXPORTED — touched the evidence). See `services/evidence_service.py`.

`EvidenceService.sign()`/`verify_signature()` are NO
LONGER HMAC-based (shared secret) — they now use a REAL asymmetric
signature through the vendor-neutral `SigningAdapter` interface in
`security/kms_adapter.py` (verification is possible ONLY with the PUBLIC
key; forgery is STRUCTURALLY impossible).

**Key rotation is implemented and GENUINE** — PREVIOUSLY it was ONLY
LOGGED. The
`RotatingSigningKeyRegistry` (`security/kms_adapter.py`) now generates an
actual new RSA key pair and makes it the CURRENT signing key, while still
RETAINING old keys — thanks to the `key_id` embedded in the signature
string (`"{key_id}:{hex_signature}"`), evidence signed with an OLD key can
still be verified AFTER rotation, with NO DB schema change required.
Rotation is an RBAC-protected (`CAN_MANAGE_DATA_GOVERNANCE`) operator
action performed via `DataGovernanceService.rotate_signing_key()` (NOT
YET automatic/scheduled).

The private key(s) are STILL stored within the application process (NOT
real HSM custody — `RADAR_EVIDENCE_SIGNING_KEY_PEM`, MANDATORY in
production). For the precise boundary and integration points for
migrating to certificate chains and independent WORM/object-lock storage,
see: **`docs/evidence-integrity-roadmap.md`**.

## 14. API Security
✅ **There is a REAL, working HTTP layer** (see `app/api/`,
FastAPI-based):
- **Authentication**: `Authorization: Bearer <access_token>` — wired to
  the existing `AuthenticationService.verify_session()` (see
  `api/deps.py: get_current_actor`); NO new authentication logic was
  written.
- **Authorization (RBAC)**: every endpoint USES the existing
  `require_permission`/`check_permission` (e.g.
  `/api/v1/security/dashboard` requires `CAN_VIEW_SECURITY_DASHBOARD`) —
  the HTTP layer does NOT reimplement RBAC, it ONLY calls into the
  existing service-level checks.
- **Rate Limiting**: `security/rate_limiter.py` is applied to BOTH login
  (unchanged) AND general write endpoints (`api/rate_limit.py`, per-IP
  sliding window).
- **API Versioning**: `/api/v1` prefix.
- **Correlation ID**: EVERY request is bound to `core/context.py:
  RequestContext` (`api/middleware.py: CorrelationIdMiddleware`) — an
  `X-Request-ID` response header AND a `request_id` field in structured
  error responses.
- **Structured error responses**: all `AppException` subclasses are
  automatically converted to the
  `{"error": {"error_code", "message", "details"}, "request_id"}` format
  with the correct HTTP status (see `exceptions/*.py:
  default_http_status`) via `api/errors.py`.
- **Pagination**: `GET /api/v1/violations` (`limit`/`offset`, DB-level
  `LIMIT`/`OFFSET` — see `violation_repository.py: list_page()`).
- **Health/Readiness**: `/health/live` (liveness), `/health/ready`
  (actually checks the DB connection, returns 503 on failure).
- **Metrics**: `GET /metrics` — HTTP request/worker/DB-pool/
  auth metrics in Prometheus format (see `core/metrics.py`), labeled by
  route TEMPLATE to guard against cardinality explosions (e.g.
  `/violations/{id}` is RECORDED, not `/violations/42`). NOTE: this
  endpoint currently does NOT require authentication — in production it
  should be restricted at the NETWORK level (e.g. reachable only from an
  internal monitoring network), NOT at the application level.

**Not yet implemented**: HTTPS termination (belongs at the reverse-proxy
level, not in the application itself), CSRF (relevant ONLY for
cookie-based sessions — this API uses the `Authorization` header and is
NOT exposed to CSRF), and SEPARATE authentication for radar/camera
DEVICES (distinct from human admin sessions) — see the module comment in
`api/__init__.py`: `/api/v1/passes` CURRENTLY requires a human token; a
real production deployment should use `DeviceIdentityService`-based
device credentials instead.

## 15. Security Logging
✅ **COMPLETE.** Failed logins/locked accounts/unauthorized attempts/
permission violations/OTP-MFA events — all written to `AuditLog` with the
`AuditLogType.SECURITY` prefix (see `AuthenticationService`,
`AuthorizationService.check_permission`, `EvidenceService`). "Suspicious
IP" — rate-limiter blocks are logged. "Configuration change" —
`SystemSettings` changes

**Correlation ID (Phase 2, P2):** the `RequestContext` mechanism in
`core/context.py` (previously WRITTEN but NEVER INVOKED anywhere) is now
ACTIVE in `TrafficProcessingService.process_pass()` — every `AuditLog`
entry generated while processing a single pass carries the SAME
`request_id`. Other entry points (e.g. IAM operations) do not yet use
this — once the future HTTP layer is built, `middleware/context_middleware.py`
will apply the same mechanism to EVERY request.
are audited (see `system_settings.py`; migrating this to the
service layer is future work, see "Known gaps" below).

## 16-17. Backup Security / Disaster Recovery
✅ **COMPLETE.** `scripts/backup.py` (SQLite `.backup()` API + SHA256 +
HMAC signature) / `scripts/restore.py` (hash+signature VERIFICATION
BEFORE restore, REJECTED on mismatch). The `BackupLog` table
(migrations/0003) is ready to store records (currently `scripts/backup.py`
does NOT write to it — it's a simple file-based script with no DB
connection; integration is future work).

## 18. Security Monitoring
✅ **Partial (genuine, within the existing infrastructure).** Disk usage
(`shutil.disk_usage`), radar health, failed logins by IP over the last
hour, locked accounts, count of SECURITY audit events — see
`services/security_monitoring_service.py`. CPU/RAM/API-attack counters
were DELIBERATELY NOT included (without real server/API infrastructure
they would be a MISLEADING indicator). `GET /metrics`
(see §14) EXPORTS HTTP-level request count/latency, worker
success/retry/dead-letter counts, DB pool exhaustion, and auth failed-
login/rate-limit-block counters in Prometheus format — usable for REAL
monitoring/alerting with an actual Prometheus/Grafana setup (no such
setup exists in this sandbox and it has not been tested here).

## 19. Security Testing
✅ **309 tests, all passing** (see `tests/README.md` — the structure is
organized into `tests/unit/`, `tests/integration/`,
`tests/security/`, `tests/concurrency/`, `tests/performance/`,
`tests/e2e/`). Coverage: Authentication (policy/lockout/rate-limit/
refresh-token-reuse), Authorization (RBAC enforcement, INCLUDING the HTTP
layer), Session (concurrent limit/idle/admin-revoke), SQL Injection
(parameterization + allowlist), Encryption (PII is NOT stored as
plaintext in the database), File Security (MIME/size/name), Audit
immutability (DB trigger + hash-chain tamper detection), Evidence RSA-PSS
signature + key rotation (verification = tamper detection; old evidence
still verifies after rotation). Overall code coverage
(`--cov=radar_sistemi.app`): ~88% (not re-measured against the most
recently added functionality).

## 20. Compliance Mapping

| Principle | How it is reflected |
|---|---|
| **OWASP Top 10 — A02 Cryptographic Failures** | PBKDF2 (passwords), Fernet (PII), no secret stored in plaintext |
| **OWASP Top 10 — A03 Injection** | 100% parameterized queries |
| **OWASP Top 10 — A01 Broken Access Control** | RBAC + `require_permission` on EVERY sensitive method |
| **OWASP Top 10 — A07 Identification/Auth Failures** | Lockout, rate limiting, password policy/history, MFA |
| **OWASP Top 10 — A09 Security Logging Failures** | Structured audit + SECURITY category + immutability |
| **ISO/IEC 27001 (A.9 Access Control, A.12 Operations Security)** | RBAC, backup/restore, audit trail |
| **NIST Cybersecurity Framework (Identify/Protect/Detect/Respond/Recover)** | Protect: RBAC/encryption; Detect: SecurityMonitoringService/audit; Respond: lockout/session revoke; Recover: backup/restore |
| **Principle of Least Privilege (PoLP)** | The `ReadOnly` role holds no permissions at all; every role holds ONLY the `CAN_*` permissions it strictly needs |

## Known Gaps (IMPORTANT, not hidden)
- ~~No HTTP API layer~~ **RESOLVED** — see §14, `app/api/`.
  Remaining: HTTPS termination (a reverse-proxy responsibility),
  device-level authentication for radar/camera devices (which must NOT
  be the same as a human admin token).
- ~~Evidence "signature" is HMAC-based~~ **RESOLVED** (RSA-PSS,
  see §13, `docs/evidence-integrity-roadmap.md`). ~~Key rotation is ONLY
  LOGGED~~ **RESOLVED** (real `RotatingSigningKeyRegistry`, see
  §13). The backup "signature" is STILL HMAC-based — DELIBERATELY
  (different threat model, see the roadmap document §5). True
  non-repudiation STILL requires storing the private key in an HSM (it
  currently resides within the application process).
- ~~**HIGH SEVERITY: SQLite concurrency defect (roughly 10-14% error
  rate under load)**~~ **RESOLVED.** Root cause: (1)
  nothing LIMITED the number of concurrent threads attempting
  `BEGIN IMMEDIATE` simultaneously, (2) `Database.execute()` returned the
  connection to the pool before the cursor was FULLY READ — found and
  fixed (`Database._writer_gate`, `_MaterializedCursor`, see
  `core/database.py`). The SAME load test (100 AND 200 concurrent
  threads) NOW passes with 0 errors.
- No external provider integration exists for SMS/Email/CAPTCHA/Hardware
  Token.
- The rate limiter (both login and API) is in-process — a multi-instance
  (horizontal scale) deployment requires migrating to a distributed
  (Redis) version (THIS HAS NOT BEEN DONE YET — unlike the
  `PostgresDatabase` covered in `docs/postgres-migration.md`, no code has
  been written for a Redis-based rate limiter; it is noted only).

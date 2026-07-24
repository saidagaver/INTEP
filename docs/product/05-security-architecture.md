# 5. Security Architecture

For the full control-by-control reference, including the OWASP Top 10 /
ISO 27001 / NIST CSF compliance mapping, see
[`docs/security.md`](../security.md). This document summarizes the
security architecture for a technical evaluator.

## Authentication — Implemented, Validated

- Password hashing with a modern algorithm, a 12-character minimum
  length policy, password history (reuse prevention), and expiry.
- Account lockout after repeated failed attempts, with a configurable
  lockout window.
- Multi-factor authentication via TOTP (enrollment and verification are
  fully functional).
- SMS/Email one-time-passcode (OTP) generation and verification are
  fully functional; only the code is real — only the hash is persisted,
  never the code itself. The delivery channel (an actual SMS/email
  provider) is a **Customer-Provided** integration point (see
  [17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md)).
- IP-based brute-force protection, independent of per-account lockout.

## Session Management — Implemented, Validated

- Device fingerprinting, idle timeout, and a configurable concurrent-
  session limit (oldest session is automatically revoked past the
  limit).
- Administrator-initiated session revocation.
- Refresh-token reuse detection: presenting an already-rotated refresh
  token triggers mass session revocation — a standard signal of
  credential theft.

## Authorization — Implemented, Validated

See [06-identity-and-access-management.md](06-identity-and-access-management.md)
for the full RBAC/ABAC/JIT/break-glass model.

## Data Protection — Implemented, Validated

- Field-level encryption for personally identifiable information
  (contact phone/email, national ID number).
- Parameterized queries throughout the repository layer (no
  string-interpolated SQL).
- File-upload validation: MIME type allow-list, size limits, filename
  sanitization.

## Audit Integrity — Implemented, Validated

- Database-level audit-log immutability, enforced by triggers (a
  direct `UPDATE`/`DELETE` against the audit table is rejected at the
  database level, not merely by application logic).
- A cryptographic hash chain over the audit log, independently
  verifiable, detecting any gap or alteration.

## Evidence Integrity

See [07-evidence-and-cryptographic-integrity.md](07-evidence-and-cryptographic-integrity.md).

## Secrets Management — Implemented, Validated

- All cryptographic material (token signing key, encryption key,
  evidence signing key) is supplied via environment variables — never
  committed to source control, never defaulted to a fixed value in
  production.
- Fail-fast startup validation: if `RADAR_ENV=production` and a required
  secret is missing, the application refuses to start rather than
  silently falling back to an insecure default.

## What Is Explicitly Not Included

- **No production-grade Hardware Security Module (HSM) / KMS custody.**
  Evidence-signing and encryption keys currently reside in application
  process memory. See
  [`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md)
  for the documented path to HSM-backed custody — this is a
  **Supported Integration Point**, not yet implemented.
- **No device-level (radar/camera) mutual-TLS or hardware attestation**
  distinct from human administrator authentication. Device identity is
  tracked via an internal certificate registry
  (`device_identity_service`), but this is not equivalent to a
  hardware-rooted trust chain.
- **No WORM/object-lock storage** for archived evidence — the object
  storage layer writes real files with recorded hashes, but does not
  currently enforce write-once-read-many immutability at the storage
  layer itself.

This list is not exhaustive; see
[19-known-limitations.md](19-known-limitations.md) for the complete,
current limitations register.

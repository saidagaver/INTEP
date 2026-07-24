# 7. Evidence and Cryptographic Integrity

For the roadmap toward HSM-backed key custody, see
[`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md).
This document describes the current, implemented state.

## Evidence Signing — Implemented, Validated

Every piece of evidence (a violation record and its associated
photo/data) is signed using RSA-2048 with PSS padding and SHA-256. This
replaced an earlier HMAC-based placeholder specifically so that evidence
integrity can be verified by a third party using only the platform's
public key — a symmetric scheme (HMAC) cannot offer that property, since
verification would require possessing the same secret used to sign.

## Key Rotation — Implemented, Validated

The signing-key registry supports real rotation: rotating a key
actually changes which key is used to sign new evidence and retains
prior keys for verifying historical evidence signed under them. This is
tracked in a rotating-key registry, not merely logged as an event.

## Chain of Custody — Implemented, Validated

Every access to evidence (viewing, verification, export) is recorded:
who accessed it, when, and what action was taken. This produces an
auditable history answering "who has seen this evidence, and when" —
a standard evidentiary requirement in most jurisdictions.

## Audit Log Integrity — Implemented, Validated

- **Database-level immutability**: triggers reject direct
  `UPDATE`/`DELETE` statements against the audit log table, so even a
  party with direct database access cannot silently alter history
  without leaving evidence of the attempt.
- **Cryptographic hash chain**: each audit entry incorporates a hash of
  the previous entry, so a gap or alteration anywhere in the chain is
  independently detectable by walking and re-verifying the chain (an
  operation the platform exposes as `verify_integrity()`).

## What Is Explicitly Not Included

- **Private key custody is in-process**, not held in a Hardware
  Security Module (HSM) or cloud KMS. A party with sufficient access to
  the running application process could, in principle, extract the
  signing key. This is the single most significant gap between the
  current implementation and a top-tier evidentiary custody standard,
  and it is documented, not hidden — see
  [`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md)
  for the concrete integration points (a PKCS#11 or cloud-KMS-backed
  signing provider) that would close it. This is a **Supported
  Integration Point**.
- **No WORM/object-lock enforcement** at the archival storage layer.
  Archived evidence files are written with recorded content hashes
  (tamper-evidence), but the storage layer does not currently enforce
  write-once-read-many immutability at the filesystem/object-store
  level.
- **No independent third-party timestamping authority (RFC 3161)**
  integration. Evidence timestamps are the platform's own system clock
  at the time of signing, not an externally-witnessed timestamp.

## Why This Matters to a Buyer

Evidence integrity is not a bolt-on report generator; it is enforced at
the point evidence is created and re-verifiable at any later point
without trusting the application's runtime state. A buyer's legal or
compliance team evaluating evidentiary admissibility should review this
document alongside
[`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md)
to determine whether the current in-process key custody model, or a
future HSM-backed model, is required for their jurisdiction.

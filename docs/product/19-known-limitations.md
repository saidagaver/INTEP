# 19. Known Limitations

This is the current, honest limitations register for the Intelligent
National Traffic Enforcement Platform reference implementation.
Nothing in this document is a defect to be silently fixed before sale —
these are deliberate scope boundaries of a software platform, most of
which are standard integration points for any enterprise deployment.
See [18-supported-integration-boundaries.md](18-supported-integration-boundaries.md)
for the technical interface provided at each boundary.

## Cryptographic / Security

- **Evidence-signing and encryption keys reside in application process
  memory**, not a Hardware Security Module (HSM) or cloud KMS. See
  [`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md).
- **No independent third-party timestamping authority (RFC 3161)**
  integration for evidence timestamps.
- **No WORM/object-lock enforcement** at the archival storage layer.
- **No device-level mutual-TLS or hardware attestation** distinct from
  the internal certificate-based device identity registry.
- **No independent third-party penetration test** has been performed
  against this codebase as part of this delivery.
- **ABAC (region-scoping) is not yet wired into every read endpoint.**
  The ABAC policy engine is implemented and tested standalone (see
  [06-identity-and-access-management.md](06-identity-and-access-management.md)),
  but the violations list/detail endpoints currently authorize on RBAC
  (any authenticated actor) alone, without an additional region check.
  This is a self-documented scope boundary, not a hidden defect — see
  `radar_sistemi/app/api/routers/violations.py` for the in-code note.

## Data / Content

- **Bundled law articles, fine amounts, and penalty points are
  illustrative sample data**, not real, currently applicable legal
  citations for any jurisdiction. They must be replaced before
  production use — see
  [17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md).
- **Bundled AI/CV detection categories and example device adapters are
  illustrative** of the platform's pattern, not warranted to match any
  specific commercial AI provider's output format or any specific
  device vendor's wire protocol as shipped.

## Infrastructure / Operations

- **Kubernetes manifests are syntax-validated only** — not applied
  against a live cluster as part of this delivery.
- **No load testing has been performed against the PostgreSQL backend**
  at the scale exercised against the SQLite backend; PostgreSQL
  concurrency correctness (20 concurrent writers, zero errors) has been
  validated, but not a dedicated throughput/latency benchmark.
- **No database high-availability (replication/automatic failover) is
  implemented by the application itself** — this is expected to be
  provided by the deploying organization's database infrastructure.
- **No built-in log/metrics aggregation backend** — the platform emits
  logs and Prometheus-compatible metrics but does not bundle a storage
  or dashboarding system for them.
- **No automated secret-rotation scheduler.**

## Integration

- **SMS/Email delivery is stub/log-only** — OTP and notification
  generation logic is real and fully tested; the delivery transport
  requires connecting a real provider.
- **No real government back-office, external Identity Provider, or
  AI/CV provider is connected** in this delivery — see
  [09-integration-architecture.md](09-integration-architecture.md).

## Testing Scope

- The **automated test suite validates the SQLite and PostgreSQL
  backends' data-layer correctness**, RBAC coverage, security hardening
  scenarios, and concurrency behavior — see
  [15-testing-and-validation.md](15-testing-and-validation.md) for exact,
  reproducible figures. It does not constitute a security certification,
  a formal compliance audit, or a warranty of fitness for any specific
  jurisdiction's legal requirements.

## Statement of Intent

None of the items above are hidden or downplayed elsewhere in this
documentation package — each is cross-referenced from the section where
the corresponding capability is described, specifically so a technical
evaluator does not need to read this document in isolation to get an
accurate picture.

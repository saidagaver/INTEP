# Technical Whitepaper: Evidentiary Integrity and Governed AI in Automated Traffic Enforcement

## Abstract

Automated traffic enforcement systems increasingly rely on multi-vendor
sensor networks and AI/computer-vision detection, yet the software
layer connecting a detection event to a legally defensible enforcement
outcome is, across most of the industry, either vendor-proprietary and
closed, or built ad hoc per deployment. This whitepaper describes an
architecture that treats three problems as first-class engineering
concerns rather than after-the-fact compliance additions: vendor-neutral
device integration, cryptographically verifiable evidence integrity,
and structurally enforced human oversight of AI-assisted decisions. It
is written for a technical evaluator — a solution architect,
security reviewer, or engineering due-diligence lead — and every
claim below is directly traceable to source code and an automated,
independently reproducible test suite (see
[Testing and Validation](../15-testing-and-validation.md)).

## 1. The Problem: Three Compounding Failure Modes

**Vendor lock-in at the integration layer.** A traffic authority that
deploys radar and camera hardware from multiple vendors over a
multi-year program typically ends up with either (a) one backend per
vendor, or (b) a single vendor's closed platform that cannot absorb a
competitor's device. Both outcomes increase long-term cost and reduce
negotiating leverage on future hardware purchases.

**Weak or unverifiable evidentiary integrity.** A citation that
cannot demonstrate an unbroken, tamper-evident chain from sensor
reading to legal record is vulnerable to challenge. Many back-office
systems rely on simple checksums or unsigned timestamps rather than
asymmetric cryptographic signing with independently verifiable key
provenance.

**Ungoverned AI adoption.** As camera-based secondary-violation
detection (lane discipline, seatbelt use, phone use) scales, the
temptation is to let AI output flow directly into an enforcement
outcome with only a UI-level review step that can be skipped or
rubber-stamped. Regulators — most concretely the EU AI Act's
high-risk-system provisions — are moving to require structural,
auditable human oversight, not a procedural one.

## 2. Architecture

The platform is a layered backend (`api/` → `services/` →
`repositories/` → `core/`) with dependency inversion enforced via a
`DatabaseLike` protocol (`core/db_protocol.py`) that makes the SQLite
(single-host/evaluation) and PostgreSQL (horizontally scaled
production) backends interchangeable without service-layer changes. A
single composition root (`composition_root.py`) performs explicit
constructor-based dependency injection for the full object graph. See
[System Architecture](../04-system-architecture.md) for the full
diagraming and [Database Architecture](../08-database-architecture.md)
for schema detail.

## 3. Device Integration: Canonical Data Model

Rather than each service knowing about each vendor's wire format, an
adapter layer (`integrations/device_adapter.py`) normalizes incoming
device payloads into one internal Canonical Data Model
(`integrations/canonical_models.py`) before any business logic runs.
Adding a new device vendor is bounded to writing a new adapter against
a stable internal interface — not a change to the violation-detection
or evidence pipeline. Outbound calls to external systems use retry
logic with a dead-letter queue (`integrations/external_system_adapter.py`),
so a downstream outage degrades gracefully rather than losing events.

## 4. Evidence Integrity: Signing, Rotation, and Chain of Custody

Evidence records are signed using RSA-PSS with SHA-256
(`security/kms_adapter.py`), replacing an earlier, explicitly
insufficient HMAC-based scheme once a non-repudiation requirement was
identified — the codebase's own history documents this as a deliberate
security upgrade, not a default choice. Key rotation is functional,
not cosmetic: a `RotatingSigningKeyRegistry` retains prior keys so
historical signatures remain verifiable, and embeds a `key_id` in each
signature so the verifying key is always unambiguous.

Independently of evidence signing, every evidence record is
hash-chained: each record's hash incorporates the previous record's
hash (`services/evidence_service.py`), so undetected tampering with
historical evidence requires recomputing the entire subsequent chain —
and any break is detectable via `verify_chain()`. Every access to
evidence (creation, viewing, export) is logged to a chain-of-custody
record.

The audit log itself is protected independently: a database-level
trigger rejects `UPDATE`/`DELETE` statements against the audit table
outright (`migrations/0003_security_hardening.sql`), so tampering
resistance does not depend solely on application-layer discipline —
even direct, privileged database access cannot silently alter history.
This was directly, adversarially tested during this platform's own
validation: `main.py`'s reference demo attempts a raw `UPDATE` against
the audit table and confirms it is rejected at the database engine
level, not merely by application code.

**Current limitation, disclosed rather than hidden:** signing and
encryption keys currently reside in application-process memory rather
than a Hardware Security Module or cloud KMS — see
[Known Limitations](../19-known-limitations.md) and
[`docs/evidence-integrity-roadmap.md`](../../evidence-integrity-roadmap.md)
for the path to HSM-backed custody.

## 5. Governed AI: Structural Human-in-the-Loop

A computer-vision detection event never becomes a `Violation` record
by itself. `human_review_service.py` enforces that an operator must
explicitly review and approve each detection before it acquires legal
weight; critical event categories (e.g., a suspected fake or concealed
plate) additionally require a second, independent supervisor
approval — a maker/checker separation enforced at the authorization
layer, not merely by process convention. This extends to the AI models
themselves: `ai_model_service.py` implements a
registered → tested → evaluated → approved → deployed lifecycle, and
the account that registers a model is structurally prevented from also
approving it for production. Rejected detections are captured as
structured feedback records (original prediction, reviewer, reasoning)
to support future model retraining, which remains outside the
platform's scope by design.

This is directly relevant to regulatory frameworks that require
demonstrable, auditable human oversight of high-risk automated
decisions — the platform provides the enforcement mechanism and audit
trail such a requirement needs, rather than leaving oversight to
optional UI convention.

## 6. Identity and Access Governance

Authorization is two-layered: role-based access control, where every
privileged service method requires an explicit permission check that
is enforced not just by convention but by an automated,
AST-walking regression test in CI
(`tests/security/test_authorization_coverage.py`) that fails the build
if a new privileged method ships without one; and an attribute-based
policy engine (`security/abac.py`) for context-dependent rules (region
match, on-shift status, device trust, security posture). See
[Identity and Access Management](../06-identity-and-access-management.md)
for the current integration scope of each layer, including the honest
disclosure of where ABAC is not yet wired into every endpoint.

## 7. Empirical Validation

Every claim above is backed by a specific, reproducible verification
step documented in [Testing and Validation](../15-testing-and-validation.md):
a 347-test automated suite (independently re-run as part of this
whitepaper's preparation), zero `mypy` errors across 135 source files,
a zero-finding `ruff` static-analysis gate enforced in CI, and a
dedicated PostgreSQL integration validation run against a real,
containerized PostgreSQL 16.14 server — not mocks.

## 8. Conclusion

The architecture described here treats evidentiary integrity,
multi-vendor integration, and AI governance as structural engineering
properties rather than compliance paperwork layered on afterward. That
is the platform's core technical thesis, and it is the basis for the
component-first commercialization strategy described in
[Go-to-Market Strategy](go-to-market-strategy.md): each of the three
subsystems above is independently valuable to organizations that never
touch traffic enforcement at all — digital evidence management,
public-safety AI governance, and multi-vendor sensor integration are
each larger, standalone markets in their own right.

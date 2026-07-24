# 3. Key Capabilities

## Traffic Violation Processing — Implemented, Validated

- Instant-speed violation detection at any single radar/camera.
- Multi-segment average-speed violation detection across an
  arbitrary-length route, using the formula
  `T_min = Σ(distance_i / limit_i)` across the fastest legally-permitted
  route between two points, evaluated independently against the
  driver's actual travel time.
- Mixed speed-limit zones within a single segment.
- Road-closure-aware route recalculation (a closed segment is excluded
  from average-speed route-finding).
- Single-fine selection when both instant- and average-speed violations
  would otherwise apply to the same vehicle pass (the platform applies
  the larger of the two, not both).
- Externally configurable, versioned law/fine data — law articles are
  never hard-coded; amendments are versioned with an effective-date
  range and a full audit trail of who approved the change and why.

## AI/Computer-Vision-Assisted Detection — Implemented, Validated (software logic)

- Camera-based detection of secondary violation types: lane discipline,
  seatbelt use, mobile-phone use, wrong-way driving, distraction,
  red-light running, bus-lane use, and license-plate concealment (the
  bundled detection **categories** are illustrative and reflect the
  reference implementation; connecting a real computer-vision model or
  provider is a **Supported Integration Point** — see
  [18-supported-integration-boundaries.md](18-supported-integration-boundaries.md)).
- A strict human-in-the-loop decision policy: a CV detection event never
  becomes a `Violation` record on its own. An operator must review and
  approve it.
- Four-eyes (separation-of-duties) approval: certain critical event
  types (e.g. a suspected fake/concealed plate) additionally require an
  independent supervisor approval before becoming a legal violation.
- Rejected detections are captured as AI feedback records (original
  prediction, reviewer, and reasoning) to support future model
  retraining — the retraining process itself is outside the platform's
  scope.

## AI Model Governance — Implemented, Validated

- An AI model registry with a lifecycle (registered → tested →
  evaluated → approved → deployed to production).
- Mandatory maker/checker separation: the account that registers a model
  cannot also approve it for production use — enforced at the
  authorization layer, not just by process convention.

## Evidence Integrity — Implemented, Validated

- RSA-PSS/SHA-256 asymmetric evidence signing.
- Real signing-key rotation (rotation actually changes the active key
  and is tracked in a key registry, not merely logged).
- Chain-of-custody tracking — every access to evidence is recorded
  (who, when, what action).
- A cryptographic hash chain protecting the audit log against
  undetected tampering, combined with database-level immutability
  triggers.

## Identity and Access Governance — Implemented, Validated

- Role-based access control (RBAC), covering every privileged service
  method, enforced by an automated static-analysis regression test that
  fails the build if a new privileged operation is added without a
  permission check.
- Attribute-based access control (ABAC) layered on top of RBAC (e.g.
  region-scoped access, security-posture-aware rules).
- Just-in-time (JIT) temporary access grants.
- Break-glass emergency access, with mandatory post-hoc review.
- Periodic access certification campaigns.
- Multi-factor authentication (TOTP), password policy and history,
  account lockout, session management (device fingerprinting, idle
  timeout, concurrent-session limits, administrator-initiated
  revocation), and refresh-token reuse detection (a standard signal of
  credential theft, which triggers mass session revocation).

## Enterprise Integration Architecture — Implemented, Validated (software logic)

- A Canonical Data Model that normalizes vendor-specific device payloads
  into one internal representation.
- An adapter pattern with example adapters (illustrating the pattern,
  not warranting compatibility with any specific commercial device
  line).
- Retry logic with a dead-letter queue for outbound integration calls.

## Dual Database Backend — Implemented, Validated

- SQLite for local development, evaluation, and single-host deployment.
- PostgreSQL for horizontally scalable, multi-instance deployment —
  validated against a real, containerized PostgreSQL 16.14 server (see
  [15-testing-and-validation.md](15-testing-and-validation.md)).

## HTTP API — Implemented, Validated

- Versioned REST endpoints (`/api/v1/...`), RBAC-protected.
- Per-IP rate limiting, correlation IDs on every request, structured
  error responses.
- Liveness/readiness health-check endpoints and a Prometheus `/metrics`
  endpoint with cardinality-safe route-template labels.

## Operational Tooling — Implemented, Validated

- A durable, database-backed background job queue that survives process
  restarts, with exponential backoff on failed jobs.
- Automated backup/restore with a tamper-detection verification step.
- A load-testing harness covering multiple realistic traffic scenarios.
- Kubernetes manifests for a production-style deployment topology
  (**syntax-validated only** — see
  [19-known-limitations.md](19-known-limitations.md)).

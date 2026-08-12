# Commercial Overview

**A concise, buyer-facing summary. For full detail, see the documents
linked throughout — this file intentionally does not duplicate them.**

## 1. What INTEP Is

The Intelligent National Traffic Enforcement Platform (INTEP) is a
**vendor-neutral, country-adaptable software reference implementation**
for radar- and camera-based traffic violation detection, enforcement
workflow, evidence integrity, and regulatory audit. It is a backend
platform — it connects to radar/camera hardware and AI/CV inference
providers via defined integration points rather than including them.

It is **not** a deployed national production system, and it is not
positioned as one. It is a complete, tested, well-documented software
asset suitable for licensing, technology acquisition, or use as the
technical foundation for a customer-specific deployment.

## 2. The Business Problem It Addresses

National and municipal traffic-enforcement authorities, and the
systems integrators/hardware vendors who serve them, typically face:

- Vendor lock-in to a single radar/camera manufacturer's proprietary
  backend, with no standard integration layer for a mixed device fleet.
- Evidence handling that cannot demonstrate cryptographic integrity or
  a tamper-evident chain of custody when a citation is legally
  challenged.
- AI/CV-assisted detection deployed without an auditable human-in-the-
  loop approval policy, creating legal and procurement risk.
- Identity and access control that is either too coarse (basic RBAC
  only) or too costly to build in-house (RBAC + ABAC + JIT + break-glass
  + access certification).

INTEP is architected specifically around these four problems, with
each capability directly traceable to source code and an automated
test.

## 3. Main Implemented Technology Components

| Component | Summary |
|---|---|
| **Device Integration Hub** | Canonical Data Model + Adapter Pattern for heterogeneous radar/camera vendors, with retry logic and a dead-letter queue. |
| **Evidence Integrity & Chain-of-Custody Engine** | RSA-PSS/SHA-256 asymmetric evidence signing with real, working key rotation; a hash-chained, database-trigger-immutable audit log; full chain-of-custody tracking. |
| **AI/CV Human-Review Governance Workflow** | No AI/CV detection reaches a legal outcome without human confirmation; critical event types require a second, independent supervisor approval (four-eyes / separation of duties); a model registry with mandatory maker/checker separation. |
| **Identity & Access Governance (IAM/IAG)** | RBAC enforced by an automated, CI-gated regression test; an independently unit-tested ABAC policy engine; just-in-time access; break-glass emergency access with mandatory post-hoc review; periodic access certification. |
| **Violation Processing Engine** | Instant- and multi-segment average-speed calculation, mixed speed-limit zones, road-closure-aware routing, and configurable (never hard-coded) law/fine data. |
| **Dual Database Backend** | SQLite for single-host deployment; a PostgreSQL backend validated against a real, containerized PostgreSQL 16 server. |
| **Production-Oriented HTTP API** | Versioned REST endpoints, per-IP rate limiting, correlation IDs, structured error responses, and Prometheus metrics. |

See [`docs/product/`](docs/product/README.md) for the full,
evidence-labeled capability documentation, and
[`docs/product/commercial/technical-whitepaper.md`](docs/product/commercial/technical-whitepaper.md)
for the deep technical case.

## 4. What a Buyer Would Receive

- **Source code** — the full `radar_sistemi/app/` application (Clean
  Architecture layers: API, services, repositories, security, core,
  integrations, workers, validators, models/schemas).
- **Documentation** — the full `docs/product/` commercial documentation
  package (architecture, security, identity/access, integration model,
  deployment, licensing structure), plus `docs/architecture.md` and
  `docs/security.md`.
- **Automated tests** — a multi-hundred-test pytest suite spanning
  unit, integration, security, concurrency, and end-to-end coverage,
  including an AST-walking static check that fails the build if a new
  privileged operation ships without a permission check. See
  [`docs/product/15-testing-and-validation.md`](docs/product/15-testing-and-validation.md)
  and [`docs/product/PRODUCTION_READINESS_STATEMENT.md`](docs/product/PRODUCTION_READINESS_STATEMENT.md)
  for exactly what has been directly verified and how to reproduce it.
- **Deployment artifacts** — a `Dockerfile`, `docker-compose.yml` (SQLite)
  and `docker-compose.postgres.yml` (PostgreSQL validation overlay), and
  a syntax-validated Kubernetes manifest set (`k8s/`) with resource
  limits, probes, HPA, default-deny NetworkPolicy, and PodDisruptionBudgets.
- **Architecture** — a documented Clean Architecture layering, a
  Canonical Data Model/Adapter Pattern for device integration, and a
  documented extension point (`SigningAdapter`) for external KMS/HSM
  providers.

## 5. Current Limitations

Stated plainly, without hedging — see
[`docs/product/19-known-limitations.md`](docs/product/19-known-limitations.md)
for the complete, current list:

- **No reference customer or production deployment.** This is
  delivered, tested software, not an operationally proven system.
- **Evidence-signing key custody is in-process**, not a Hardware
  Security Module (HSM) or cloud KMS. A `SigningAdapter` interface and
  a working `RotatingSigningKeyRegistry` are implemented and shipped;
  an HSM/KMS-backed implementation of that same interface (e.g. AWS
  KMS, Azure Key Vault, Google Cloud KMS) is a defined but
  not-yet-implemented extension point — see
  [`docs/evidence-integrity-roadmap.md`](docs/evidence-integrity-roadmap.md).
- **ABAC region-scoping is not wired into every read endpoint.** The
  ABAC policy engine is implemented and independently unit-tested, but
  the violations list/detail endpoints currently authorize on RBAC
  alone — see
  [`docs/product/06-identity-and-access-management.md`](docs/product/06-identity-and-access-management.md).
- **No compliance certification** (SOC 2, ISO 27001, or any
  jurisdiction-specific type-approval) has been obtained.
- **No independent third-party penetration test** has been performed.
- **Physical radar/camera hardware, real AI/CV inference providers,
  and SMS/email delivery transport are not included** — these are
  customer-provided integration points, not gaps in the delivered
  code. See
  [`docs/product/17-customer-integration-responsibilities.md`](docs/product/17-customer-integration-responsibilities.md).

## 6. Intended Commercial Models

- **Commercial License** — a perpetual, annual-enterprise, or
  subscription license to the base platform, scoped to a defined
  deployment size.
- **OEM License** — exclusive or field-of-use-restricted rights for a
  hardware vendor or systems integrator to embed a specific module
  (most likely the Device Integration Hub or the Evidence Integrity
  Engine) into their own product line.
- **Technology / IP Acquisition** — an outright sale of the codebase
  and associated IP, in whole or for a specific standalone module.
- **Component / Standalone-Module Licensing** — the Device Integration
  Hub, the Evidence Integrity & Chain-of-Custody Engine, and the AI/CV
  Human-Review Governance Workflow are each independently licensable,
  and solve problems that exist outside traffic enforcement
  specifically.

See
[`docs/product/licensing/README.md`](docs/product/licensing/README.md)
for the legal licensing-structure template (not legal advice; pricing
and jurisdiction are negotiated terms, not pre-filled) and
[`docs/product/commercial/pricing-and-licensing-guide.md`](docs/product/commercial/pricing-and-licensing-guide.md)
for indicative pricing ranges across these models.

## 7. Reference Implementation Statement

This repository is a **reference implementation**. Production
deployment into any specific customer's environment additionally
requires: physical device integration against that customer's actual
hardware fleet, a production-grade backed-up database instance,
customer-specific law/fine data validated against the applicable
jurisdiction's official sources, real SMS/email/AI-provider
connections, and standard production infrastructure (TLS termination,
load balancing, log/metrics aggregation). None of these are defects in
the delivered code — they are standard integration points that no
reference implementation can validate in advance on a customer's
behalf. See
[`docs/product/PRODUCTION_READINESS_STATEMENT.md`](docs/product/PRODUCTION_READINESS_STATEMENT.md)
for the exact, evidence-based boundary between what has been verified
directly and what depends on the target deployment environment.

## Further Reading

- [`README.md`](README.md) — technical entry point and quick start.
- [`docs/product/README.md`](docs/product/README.md) — full commercial
  documentation package.
- [`docs/product/commercial/README.md`](docs/product/commercial/README.md)
  — sales collateral (whitepaper, brochure, competitive analysis,
  pricing, sales deck, go-to-market strategy).
- [`docs/product/due-diligence/README.md`](docs/product/due-diligence/README.md)
  — an independent, evidence-based technical and commercial audit for
  an acquirer's or investor's diligence team.

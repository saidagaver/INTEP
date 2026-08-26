# INTEP — Enterprise Traffic Enforcement Platform — Company Presentation — Content Outline

A slide-by-slide content structure for a company-facing presentation
(e.g. to a prospective buyer's executive or technical evaluation
committee). This is a content outline for a presentation-design tool,
not a delivered slide deck — each slide lists the key message and
supporting points; a presentation designer should apply visual design,
diagrams, and branding separately. Content is sourced from
[`docs/product/`](../README.md); no claim here goes beyond what that
package states as validated.

## Slide 1 — Title

**The Platform**
A centralized, evidence-grade platform for radar and camera-based
traffic enforcement.
*[Presenter: insert company/presenter name, date, audience.]*

## Slide 2 — The Problem

- Heterogeneous radar/camera vendors, integrated ad hoc, per-deployment.
- Evidence that must withstand legal challenge — chain of custody,
  cryptographic integrity, not just a database record.
- Growing reliance on AI/computer vision detection, without a governance
  model that keeps a human accountable for the legal outcome.

*(Source: [02-executive-summary.md](../02-executive-summary.md))*

## Slide 3 — The Solution

One backend platform connecting the device layer to the enforcement/
legal process: normalize, evaluate, sign, review, audit.

*(Source: [01-product-overview.md](../01-product-overview.md))*

## Slide 4 — End-to-End Workflow

Radar/camera event → vehicle detected → plate recognized → violation
evaluated → evidence created → evidence signed → reviewed → human
approval/rejection → fine/enforcement → audit trail → reporting.

*(Source: [demo/README.md](../demo/README.md) — this exact workflow is
directly demonstrable, not aspirational.)*

## Slide 5 — Architecture

Clean Architecture: API → Services (business rules + RBAC) →
Repositories (data access) → Database (SQLite or PostgreSQL). Every
dependency injected through one composition root.

*(Source: [04-system-architecture.md](../04-system-architecture.md))*

## Slide 6 — Core Capabilities

Instant/average-speed violation processing · AI/CV secondary-violation
detection with human-in-the-loop review · AI model governance
(maker/checker separation) · evidence signing and chain of custody ·
identity and access governance (RBAC/ABAC/JIT/break-glass) · enterprise
integration adapters.

*(Source: [03-key-capabilities.md](../03-key-capabilities.md))*

## Slide 7 — Security and Evidence Integrity

RSA-PSS/SHA-256 evidence signing with real key rotation · database-
enforced audit-log immutability · cryptographic audit hash chain ·
MFA, session management, refresh-token reuse detection.

*(Source: [05-security-architecture.md](../05-security-architecture.md),
[07-evidence-and-cryptographic-integrity.md](../07-evidence-and-cryptographic-integrity.md))*

## Slide 8 — Integration and Vendor Neutrality

Canonical Data Model + adapter pattern decouples business logic from any
specific device vendor. Versioned REST API and API-client model for
external/government-system integration.

*(Source: [09-integration-architecture.md](../09-integration-architecture.md))*

## Slide 9 — Deployment Options

Single-host (SQLite) for pilots and evaluation. Horizontally scalable
(PostgreSQL) for production, validated against a real PostgreSQL 16.14
server. Kubernetes manifests provided as a production-topology template.

*(Source: [11-deployment-options.md](../11-deployment-options.md))*

## Slide 10 — Validation and Engineering Quality

348 automated tests passing (SQLite) · 9/9 real, non-mocked PostgreSQL
integration tests passing, run twice · 0 mypy errors across 135 files ·
0 static-analysis findings · an automated RBAC-coverage regression gate.

*(Source: [15-testing-and-validation.md](../15-testing-and-validation.md)
— exact, reproducible commands provided.)*

## Slide 11 — Customer Integration Model

What the Platform supplies versus what the deploying
organization supplies (hardware, government connections, production
infrastructure, HSM if required, SMS/email providers, legal/format
data).

*(Source: [17-customer-integration-responsibilities.md](../17-customer-integration-responsibilities.md))*

## Slide 12 — Implementation Approach

Evaluation → Scoping → Customization → Infrastructure Provisioning →
Deployment and Validation → Operations and Support.

*(Source: [20-commercial-deployment-model.md](../20-commercial-deployment-model.md))*

## Slide 13 — Commercial Delivery Model

Multiple licensing structures available (perpetual, annual enterprise,
subscription/SaaS, source-code, deployment-scoped), each pairable with
integration/customization services and a support/maintenance agreement.

*(Source: [licensing/README.md](../licensing/README.md) — a template;
actual terms are negotiated per engagement.)*

## Slide 14 — Next Steps

*[Presenter: insert the specific next steps being proposed to this
audience — e.g. a technical deep-dive session, a proof-of-concept
scoping call, or a demo walkthrough using
[demo/README.md](../demo/README.md).]*

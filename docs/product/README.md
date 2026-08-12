# Intelligent National Traffic Enforcement Platform — Commercial Documentation

This package is the buyer-facing documentation set for the Intelligent
National Traffic Enforcement Platform. It is written for a technical
evaluator, a solution architect, or a procurement stakeholder at an
organization considering deploying or licensing the platform.

Every claim in this package is labeled with its evidence status:

| Label | Meaning |
|---|---|
| **Implemented** | The capability exists in the codebase and is exercised by the automated test suite. |
| **Validated** | The capability has been directly, empirically verified — either by the automated test suite against a real backend, or by a documented manual verification procedure. |
| **Supported Integration Point** | The platform provides a defined interface/adapter for this capability, but the concrete external system (hardware, provider, or government service) is supplied by the customer and has not been connected to a real instance of it. |
| **Customer-Provided** | This is explicitly outside the platform's scope and must be supplied by the deploying organization. |
| **Optional / Future** | A capability that could be added but is deliberately not included in the current release. |
| **Not Yet Validated** | Implemented in code but not yet exercised against a live, real-world counterpart. |

No claim in this package goes beyond what is directly observable in the
repository (source code, tests, and their results) as of this writing.
Where earlier internal drafts of this documentation stated that
PostgreSQL integration testing "has not been performed," that claim is
now stale and has been corrected throughout this package — see
[15-testing-and-validation.md](15-testing-and-validation.md) for the
current, evidence-based status.

## Contents

1. [Product Overview](01-product-overview.md)
2. [Executive Summary](02-executive-summary.md)
3. [Key Capabilities](03-key-capabilities.md)
4. [System Architecture](04-system-architecture.md)
5. [Security Architecture](05-security-architecture.md)
6. [Identity and Access Management](06-identity-and-access-management.md)
7. [Evidence and Cryptographic Integrity](07-evidence-and-cryptographic-integrity.md)
8. [Database Architecture](08-database-architecture.md)
9. [Integration Architecture](09-integration-architecture.md)
10. [API and Adapter Model](10-api-and-adapter-model.md)
11. [Deployment Options](11-deployment-options.md)
12. [Configuration](12-configuration.md)
13. [Operations and Monitoring](13-operations-and-monitoring.md)
14. [Backup and Disaster Recovery](14-backup-and-disaster-recovery.md)
15. [Testing and Validation](15-testing-and-validation.md)
16. [Scalability and High Availability](16-scalability-and-high-availability.md)
17. [Customer Integration Responsibilities](17-customer-integration-responsibilities.md)
18. [Supported Integration Boundaries](18-supported-integration-boundaries.md)
19. [Known Limitations](19-known-limitations.md)
20. [Commercial Deployment Model](20-commercial-deployment-model.md)

**[Production Readiness Statement](PRODUCTION_READINESS_STATEMENT.md)** —
a one-page, evidence-based summary of exactly what has been verified,
what has been statically reviewed only, and what remains
environment-dependent.

## Related Packages

- **[demo/](demo/README.md)** — a guided, step-by-step product demonstration script covering the full radar-to-enforcement workflow.
- **[proposal/](proposal/README.md)** — a technical proposal template suitable for adaptation into a customer-facing RFP response.
- **[licensing/](licensing/README.md)** — commercial licensing structures and rights documentation (template — no legal advice).
- **[presentation/](presentation/README.md)** — a slide-by-slide company presentation outline.
- **[commercial/](commercial/README.md)** — sales collateral: technical whitepaper, enterprise brochure, competitive analysis, pricing guide, sales deck, and go-to-market strategy.
- **[due-diligence/](due-diligence/README.md)** — an independent, evidence-based technical and commercial audit of this platform, including buyer analysis and standalone-product breakdown, written for an acquirer's or investor's diligence team.

## Related Technical Documentation

- [`docs/architecture.md`](../architecture.md) — the Clean Architecture layer reference (developer-oriented).
- [`docs/security.md`](../security.md) — the full security control and compliance-mapping reference.
- [`docs/postgres-migration.md`](../postgres-migration.md) — the SQLite → PostgreSQL migration guide.
- [`docs/national-platform.md`](../national-platform.md) — the national-platform governance capability scope map.
- [`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md) — the roadmap from in-process key custody to HSM-backed custody.

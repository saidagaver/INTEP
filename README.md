# Intelligent National Traffic Enforcement Platform

**A centralized, evidence-grade platform for radar and camera-based traffic
violation detection, enforcement workflow, and regulatory audit —
built as a vendor-neutral, country-adaptable reference implementation.**

The Platform connects radar and camera devices to a single enforcement
backend that calculates instant and average-speed violations, evaluates
AI/CV-detected secondary violations (lane discipline, seatbelt, phone
use, wrong-way driving, red-light running, bus-lane use, helmet use,
plate concealment) under a strict human-in-the-loop review policy,
produces cryptographically signed evidence, applies configurable
law/fine data, and maintains a tamper-evident audit trail — all behind
a role- and attribute-based access control layer suitable for a
multi-agency government or enterprise deployment.

This repository is a **software reference implementation**. It is a
complete, tested, and — for its core data paths — externally validated
backend platform. It intentionally does not include physical radar or
camera hardware, a live national government integration, or a
production KMS/HSM; see
[`docs/product/19-known-limitations.md`](docs/product/19-known-limitations.md)
for the exact, evidence-based boundary between what is implemented and
validated, what is a supported integration point, and what remains a
customer responsibility.

For the full commercial documentation package (architecture, security,
integration model, deployment options, licensing, and more), start at
[`docs/product/README.md`](docs/product/README.md).

---

## Key Capabilities

- **Traffic violation processing** — instant-speed and multi-segment
  average-speed calculation, mixed speed-limit zones, road-closure-aware
  routing, single-fine selection when multiple violations would
  otherwise apply, and dynamic law/fine data (never hard-coded).
- **AI/CV-assisted secondary violation detection** with a strict
  **human-in-the-loop decision policy** — no AI/CV detection reaches a
  legal outcome without human operator confirmation, and critical event
  types require a second, independent supervisor approval (four-eyes /
  separation of duties).
- **Evidence integrity** — RSA-PSS/SHA-256 asymmetric evidence signing
  with real key rotation, chain-of-custody tracking, and a
  cryptographic hash chain protecting the audit log itself.
- **Identity and access governance** — role-based access control (RBAC)
  enforced by an automated regression guard, attribute-based access
  control (ABAC), just-in-time access, break-glass emergency access
  with mandatory post-hoc review, and periodic access certification.
- **AI model governance** — a model registry and lifecycle with
  mandatory maker/checker separation (the person who registers a model
  cannot approve it for production use).
- **Enterprise integration architecture** — a Canonical Data Model and
  adapter pattern for heterogeneous radar/camera vendors, with retry
  logic and a dead-letter queue.
- **Dual database backend** — SQLite for local development and single-host
  deployment, and a PostgreSQL backend validated against a real
  PostgreSQL 16 server (see [Validation Status](#validation-status)
  below) for horizontally scalable deployment.
- **Production-oriented HTTP API** — versioned REST endpoints, RBAC,
  per-IP rate limiting, correlation IDs, structured error responses,
  and Prometheus metrics.

## Repository Structure

```
.
├── README.md                        This file
├── LICENSE                          Proprietary license (all rights reserved)
├── docs/product/                    Commercial documentation package (start here)
├── docs/                            Technical documentation (architecture, security, deployment)
├── radar_sistemi/app/               Application source (Clean Architecture layers)
│   ├── api/                         FastAPI HTTP layer (routers, middleware, error handling)
│   ├── services/                    Business rules (22 services)
│   ├── repositories/                Data access — all SQL lives here (21 repositories)
│   ├── security/                    Hashing, MFA, RBAC, ABAC, encryption, signing, rate limiting
│   ├── core/                        Database layer (SQLite + PostgreSQL), logging, events, metrics
│   ├── integrations/                Adapter pattern + Canonical Data Model
│   ├── workers/                     Background job processing (durable, SQLite-backed queue)
│   ├── validators/                  Input validation (plate/VIN/GPS/speed/timestamp/file security)
│   ├── models/, schemas/            Domain entities and self-validating input DTOs
│   ├── config/                      Environment-driven configuration and law/fine data
│   └── composition_root.py          Dependency-injection container
├── migrations/                      Versioned SQL migrations (source of truth for the schema)
├── schema.sql / schema_postgres.sql Generated reference schema snapshots
├── scripts/                         Operational scripts (migrate, backup/restore, load test, ...)
├── tests/                           pytest suite — unit, integration, security, concurrency, e2e
├── Dockerfile, docker-compose.yml   Local development / single-host deployment (SQLite)
├── docker-compose.postgres.yml      PostgreSQL integration validation overlay
└── k8s/                             Kubernetes manifests (syntax-validated; see k8s/README.md)
```

## Quick Start

Requires Python 3.9+.

### Run the reference demo

```bash
pip install -r requirements.txt
python3 main.py
```

This creates a local SQLite database (migrations apply automatically),
seeds an example road/radar network, and runs through the platform's
full demonstration scenario set — see
[`docs/product/demo/README.md`](docs/product/demo/README.md) for a
guided walkthrough of the end-to-end enforcement workflow this exercises.

### Run the test suite

```bash
pip install -r requirements-dev.txt
pytest tests/                                           # full suite (~2 min)
pytest tests/ -m "not performance"                       # exclude performance smoke tests
pytest tests/ --cov=radar_sistemi.app --cov-report=html   # coverage report (htmlcov/)
```

### Run the HTTP API

```bash
uvicorn radar_sistemi.app.api.app:app --reload
curl http://127.0.0.1:8000/health/live
curl http://127.0.0.1:8000/health/ready
```

### Run with Docker Compose (local development, SQLite)

```bash
cp .env.example .env   # fill in RADAR_TOKEN_SIGNING_KEY / RADAR_ENCRYPTION_KEY / RADAR_EVIDENCE_SIGNING_KEY_PEM
docker compose up --build
```

### Run with Docker Compose against a real PostgreSQL instance

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up -d --build
```

See [`docs/product/09-integration-architecture.md`](docs/product/09-integration-architecture.md)
and [`docs/postgres-migration.md`](docs/postgres-migration.md) for details.

### Static analysis and type checking

```bash
ruff check .            # hard gate — CI fails the build on any finding
mypy radar_sistemi/      # 0 errors across all source files at last validation
```

## Validation Status

The following is the current, evidence-based validation status of this
repository (see [`docs/product/15-testing-and-validation.md`](docs/product/15-testing-and-validation.md)
for full detail and how to reproduce each result):

| Area | Status |
|---|---|
| SQLite backend (default) | **Implemented and validated** — full test suite passing |
| PostgreSQL backend | **Implemented and validated** against a real PostgreSQL 16.14 Docker container — schema bootstrap, CRUD, transactions, nested SAVEPOINT rollback, concurrent writes, and duplicate-event idempotency all directly exercised (non-mocked) |
| Static typing (mypy) | **Validated** — 0 errors |
| Static analysis (ruff) | **Validated** — 0 findings, hard CI gate |
| Kubernetes manifests | **Syntax-validated only** — not yet applied against a live cluster |
| Real HSM/KMS custody | **Not implemented** — evidence-signing keys currently reside in application process memory; see [`docs/evidence-integrity-roadmap.md`](docs/evidence-integrity-roadmap.md) |
| Physical radar/camera hardware, real AI/CV models, SMS/email delivery | **Not included** — see [`docs/product/17-customer-integration-responsibilities.md`](docs/product/17-customer-integration-responsibilities.md) |

## Important Notices

- Law articles, fine amounts, and license-plate/VIN format rules
  bundled in this repository are **illustrative** and must be
  reconfirmed against the applicable jurisdiction's official sources
  before any production use.
- RBAC is enforced and covered by an automated regression test that
  fails the build if a new privileged service method is added without
  a permission check — but this guard covers `services/`; care is
  still required when adding new privileged operations.
- MFA (TOTP) is fully functional. SMS/email one-time-passcode
  generation and verification are fully functional; only the delivery
  channel (a real SMS/email provider) is a customer-provided
  integration point.
- Evidence signing uses real asymmetric cryptography (RSA-PSS/SHA-256)
  with real key rotation. Private key custody is currently in-process,
  not a Hardware Security Module — see
  [`docs/evidence-integrity-roadmap.md`](docs/evidence-integrity-roadmap.md).
- The background job queue and event system are in-process and
  SQLite-backed (durable across restarts); there is no external
  message broker. See
  [`docs/product/19-known-limitations.md`](docs/product/19-known-limitations.md)
  for the full, current list of boundaries and optional future
  integrations.

## Documentation

- **[COMMERCIAL_OVERVIEW.md](COMMERCIAL_OVERVIEW.md)** — concise
  summary for a commercial/technology buyer: what this is, what you'd
  receive, current limitations, and intended licensing models.
- **[docs/product/](docs/product/README.md)** — commercial documentation
  package: product overview, architecture, security, integration model,
  deployment, licensing, and more.
- **[docs/product/commercial/](docs/product/commercial/README.md)** —
  sales collateral: technical whitepaper, brochure, competitive
  analysis, pricing, sales deck, go-to-market strategy.
- **[docs/product/due-diligence/](docs/product/due-diligence/README.md)**
  — an independent, evidence-based technical and commercial audit,
  buyer analysis, and standalone-product breakdown, for an acquirer's
  or investor's diligence team.
- **[docs/architecture.md](docs/architecture.md)** — Clean Architecture layer
  reference.
- **[docs/security.md](docs/security.md)** — security architecture and
  compliance mapping (OWASP Top 10 / ISO 27001 / NIST CSF).
- **[docs/postgres-migration.md](docs/postgres-migration.md)** — SQLite →
  PostgreSQL migration guide.
- **[docs/infrastructure.md](docs/infrastructure.md)** — infrastructure
  sizing guidance.
- **[docs/national-platform.md](docs/national-platform.md)** — scope map for
  national-platform governance capabilities (CV/AI governance, ABAC/JIT/
  break-glass, data governance, enterprise integration).

## License

Copyright (c) 2024-2026 Said Agaverdiyev. All Rights Reserved.

This is proprietary software. See [`LICENSE`](LICENSE) for the full
license text and [`docs/product/licensing/`](docs/product/licensing/)
for the commercial licensing model.

# 4. System Architecture

For the full developer-oriented layer reference, see
[`docs/architecture.md`](../architecture.md). This document summarizes
the architecture for a technical evaluator.

## Architectural Style

The Intelligent National Traffic Enforcement Platform follows Clean Architecture principles: business rules are
isolated from frameworks and infrastructure, dependencies point inward,
and every dependency is injected through a single composition root
(`radar_sistemi/app/composition_root.py`) rather than constructed ad hoc.

```
                     ┌─────────────────────────┐
                     │   HTTP API (FastAPI)     │  radar_sistemi/app/api/
                     └───────────┬─────────────┘
                                 │
                     ┌───────────▼─────────────┐
                     │   Services (business     │  radar_sistemi/app/services/
                     │   rules, RBAC checks)     │  (22 services)
                     └───────────┬─────────────┘
                                 │
                     ┌───────────▼─────────────┐
                     │   Repositories (data      │  radar_sistemi/app/repositories/
                     │   access — all SQL here)  │  (21 repositories)
                     └───────────┬─────────────┘
                                 │
                     ┌───────────▼─────────────┐
                     │   Database layer          │  radar_sistemi/app/core/
                     │   (SQLite / PostgreSQL)    │
                     └───────────────────────────┘

   Cross-cutting: security/ (auth, RBAC, ABAC, encryption, signing),
   validators/ (input validation), workers/ (background jobs),
   integrations/ (adapter pattern + Canonical Data Model),
   models/ + schemas/ (entities and DTOs), config/ (settings + law data)
```

## Layers

- **API layer** (`api/`) — FastAPI routers, middleware (correlation ID),
  centralized exception-to-HTTP-response mapping, rate limiting. Thin by
  design: it validates input shape and delegates to services.
- **Service layer** (`services/`) — business rules and authorization
  checks live here. Every privileged operation calls
  `AuthorizationService.check_permission()` before acting; this is
  enforced by an automated coverage test (see
  [05-security-architecture.md](05-security-architecture.md)).
- **Repository layer** (`repositories/`) — the only layer that contains
  SQL. Repositories implement a common interface so services are
  unaware of which database backend is active.
- **Database (core) layer** (`core/`) — connection pooling, transaction
  management (including SAVEPOINT-based nested transactions), retry-on-
  lock, and a query builder. Implemented once per backend
  (`database.py` for SQLite, `database_postgres.py` for PostgreSQL)
  behind a shared `DatabaseLike` interface.
- **Security** (`security/`) — authentication, password hashing, MFA,
  RBAC/ABAC enforcement, field-level encryption, evidence signing, rate
  limiting.
- **Validators** (`validators/`) — input validation (license plate, VIN,
  GPS, speed, timestamp, file upload security), including a
  country-profile abstraction (see
  [17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md)).
- **Workers** (`workers/`) — a durable, database-backed background job
  queue (notifications, archival, image processing, cleanup) that
  survives process restarts.
- **Integrations** (`integrations/`) — the Canonical Data Model and
  device-adapter pattern for normalizing heterogeneous vendor payloads.
- **Models / Schemas** (`models/`, `schemas/`) — domain entities and
  self-validating input DTOs (pydantic-style validation at the
  boundary).
- **Composition root** (`composition_root.py`) — the single place where
  every repository and service is constructed and wired together,
  applying pending database migrations on startup.

## Why This Matters to a Buyer

- **Testability.** Because every dependency is injected, the test suite
  can substitute a real `:memory:` SQLite database per test (fast,
  isolated) or run against a real PostgreSQL server (see
  [15-testing-and-validation.md](15-testing-and-validation.md)) without
  changing any service or API code.
- **Backend portability.** The repository/`DatabaseLike` abstraction is
  what makes the SQLite → PostgreSQL migration a configuration change
  (`RADAR_DB_BACKEND=postgres`) rather than a rewrite.
- **Auditable authorization.** Because authorization checks live
  uniformly in the service layer and are coverage-tested, a reviewer can
  verify RBAC completeness mechanically rather than by manual code
  review alone.

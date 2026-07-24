# Intelligent National Traffic Enforcement Platform — Backend Architecture (Phase 2)

This document explains how the requirements set out in the "Phase 2 – Full
Refactoring of the Backend Architecture" specification have been
implemented. References to the specification's clause numbers (§N) are
included throughout so that requirements can be traced directly to code.

## Layer Structure (Clean Architecture)

```
┌─────────────────────────────────────────────────────────────┐
│  main.py / scripts/*  (composition root consumers)           │
└───────────────────────────┬───────────────────────────────────┘
                             │ build_container()
┌───────────────────────────▼───────────────────────────────────┐
│  app/composition_root.py  — Dependency Injection (§21)        │
└───────────────────────────┬───────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        ▼                    ▼                    ▼
┌───────────────┐   ┌────────────────┐   ┌─────────────────┐
│ app/services/  │   │ app/security/  │   │ app/workers/     │
│ (§4 — Business │◄──┤ app/validators/│   │ (§19 — Background│
│  Logic)        │   │ (§6, §15)      │   │  Workers)        │
└───────┬────────┘   └────────────────┘   └─────────────────┘
        │ Calls ONLY the repository interface
        ▼
┌────────────────┐
│ repositories/  │  (§3 — Repository Pattern: ALL SQL lives here)
└───────┬────────┘
        ▼
┌────────────────┐
│ app/core/      │  (§2 — Database: pool/transaction/retry/QueryBuilder)
│ database.py    │
└───────┬────────┘
        ▼
     SQLite (schema.sql / migrations/)
```

**The dependency arrow ALWAYS points DOWNWARD**: `services/` calls
`repositories/`, never the reverse. `models/` and `schemas/` may be used by
either side (they are pure data structures and carry no logic).
`exceptions/`, `utils/`, and `config/` are "horizontal" modules that can be
used by any layer without introducing dependencies.

## Layer Responsibilities

| Layer | Responsibility | Example File |
|---|---|---|
| `config/` | Environment-based settings (§17), regulatory data | `settings.py`, `law_data.py` |
| `exceptions/` | Structured error hierarchy (§14) | `base.py`, `auth.py`, `domain.py` |
| `core/` | DB pool/transactions (§2, real SAVEPOINT nested tx + SQLite/Postgres backend selection), logger (§16), event bus (§18), context, migrator, Prometheus metrics | `database.py`, `database_postgres.py`, `metrics.py`, `logger.py` |
| `security/` | Hashing, password policy, tokens, MFA, RBAC decorator (§5, §6) | `hashing.py`, `mfa.py`, `rbac.py` |
| `validators/` | Input validation (§15) | `plate.py`, `vin.py`, `gps.py` |
| `models/` | Domain objects representing DB rows | `entities.py` |
| `schemas/` | Request DTOs, self-validating | `dto.py` |
| `repositories/` | ALL SQL LIVES HERE (§3) | `violation_repository.py` |
| `services/` | Business rules, orchestration (§4, §7, §8, §9, §10, §11, §12, §13) | `fine_service.py`, `route_service.py` |
| `workers/` | Async/background processing (§19) | `base_worker.py` |
| `middleware/` | Context/audit wrappers (ready for a future HTTP layer) | `audit_middleware.py` |
| `events/` | Event names + `EventBus` (§18) | `event_names.py` |
| `api/` | HTTP layer (FastAPI) — wraps existing services with RBAC/rate-limiting/correlation-ID, Prometheus `/metrics` | `api/app.py`, `api/routers/` |

## Dependency Injection (§21)

`app/composition_root.py: build_container()` is the SINGLE place where the
decision of "who creates whom" is made. Every repository/service class
receives its dependencies as CONSTRUCTOR parameters:

```python
class FineService:
    def __init__(self, violation_repository, whitelist_repository,
                 law_service, evidence_service, authorization_service,
                 audit_service, event_bus=None):
        ...
```

This makes tests easy to write (see `tests/` — each test gets its own
isolated `:memory:` container via the `tests/conftest.py: container`
fixture).

## Unit of Work (Transaction Scoping)

`TrafficProcessingService.process_pass()` opens a `db.transaction()` and,
INSIDE that block, calls services such as `FineService`,
`AverageSpeedService`, and `EvidenceService`. Even though these services'
repository calls (`self.db.execute(...)`) receive NO `conn` parameter
directly, the "currently active transaction" is detected automatically
inside `Database` via a `contextvars.ContextVar`, and the SAME connection
is reused — as a result, the entire chain (writing the VehiclePass,
creating the Violation, appending to the Evidence Chain, the Audit record)
executes within a SINGLE atomic SQLite transaction: if any step fails, ALL
of them are rolled back (see the module-level comment in
`app/core/database.py`).

**Nested `db.transaction()` — real SAVEPOINT semantics.** If a service
calls `self.db.transaction()` AGAIN from
within an already-active transaction (for example, an internal function
written as its own "atomic" block), it now acquires a genuine
`SAVEPOINT`/`RELEASE SAVEPOINT`/`ROLLBACK TO SAVEPOINT` — PREVIOUSLY, a
nested call would ONLY SHARE the connection (no SAVEPOINT at all), meaning
that if the caller swallowed an exception from the inner block (instead of
re-raising it), the rows written up to that point were NOT immediately
rolled back — they were only resolved when the outermost transaction ended
(and only if THAT one also failed). Now EVERY nested call gets ITS OWN
SAVEPOINT — if the inner block fails, ONLY its writes are rolled back,
while the outer transaction (along with its prior writes) remains intact.
Test: `tests/integration/core/test_database.py::
test_nested_transaction_uses_real_savepoint_for_partial_rollback`.

## RBAC Enforcement (§6) — Closing the Phase 1 Gap

Previously (per the Phase 1 specification), `rbac.has_permission()`
existed but was NOT WIRED to any function. Now, the
`security/rbac.py: require_permission()` decorator calls
`AuthorizationService.check_permission()` and has been applied to
EVERY sensitive service method (`LawService.amend`,
`RadarService.set_speed_limit`, `FineService.review_violation`,
`WhitelistService.add`, etc.) — an unauthorized call no longer even
REACHES the function BODY.

## What is NOT Included (by design) — Scope Decisions

- ~~**HTTP API layer**~~ **NOW IMPLEMENTED** (`app/api/`,
  FastAPI) — a versioned REST API (`/api/v1`) with RBAC/rate-limiting/
  correlation-ID/structured error responses wired to the existing
  components (see `docs/security.md` §14). Remaining gap: there is still
  no authentication for radar/camera DEVICES that is separate from
  human-admin sessions (see the module comment in `app/api/__init__.py`).
- **External message queue** (Kafka/RabbitMQ) — `EventBus`/
  `BackgroundWorker` are in-process implementations, NOT a distributed
  system. `BackgroundWorker` is now PERSISTENT in SQLite (jobs
  survive a process restart, see `workers/base_worker.py`) — this is NOT a
  REPLACEMENT for Kafka, ONLY a single-host durability guarantee.
- **Real SMS/Email/Push provider** — `NotificationService` consists ONLY of
  stubs that log intent (network/secrets requirements are out of scope for
  this prototype).
- ~~**Real asymmetric digital signatures**~~ **NOW IMPLEMENTED**
  (`security/kms_adapter.py: RSASigningAdapter`, RSA-2048+PSS+SHA256).
  ~~**Genuine key rotation**~~ **NOW IMPLEMENTED**
  (`RotatingSigningKeyRegistry`) — the private key(s) are STILL held within
  the application process (NOT genuine HSM custody), see
  `docs/evidence-integrity-roadmap.md`.
- ~~**Wiring PostgreSQL into the composition root**~~ **DONE**
  (`RADAR_DB_BACKEND=postgres`) — HOWEVER, this sandbox has NO real
  Postgres server available for integration testing, so
  `PostgresDatabase` (`core/database_postgres.py`) has STILL only been
  verified with fake-pool unit tests, NOT against a real server — see
  `docs/postgres-migration.md`.
- **Object Storage** — the `core/object_storage.py: ObjectStorage`
  interface AND `LocalFilesystemObjectStorage` (a fully functional
  local-disk backend) have been WRITTEN, and `archive_worker.py` uses it —
  a real S3/MinIO backend does not yet exist (implementing the SAME
  interface in a new class is all that would be required).
- **A\* routing algorithm** — implemented (`RouteService.find_route_a_star`),
  but for ANALYTICS PURPOSES ONLY — legal/regulatory computation ALWAYS
  uses Dijkstra (see the module-level comment in `route_service.py`).
- **Kubernetes / multi-instance deployment** — manifests have been WRITTEN
  (`k8s/`), but ONLY their YAML syntax has been validated; they have NOT
  been APPLIED to a real cluster — see `k8s/README.md`. A SQLite
  concurrency defect discovered through load testing has been RESOLVED
  (see the "Known Gaps" section of `docs/security.md`) — the real
  Postgres backend, however, has STILL not been validated against a real
  server.

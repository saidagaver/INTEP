# 1. Technical Audit

Scope: the full repository (207 Python source files under
`radar_sistemi/app/`, 61 test files, CI/CD, Docker/Kubernetes,
migrations, and the existing `docs/product/` documentation set).
Findings below are drawn from direct code reading, a full local test
run (`pytest`, `ruff`, `mypy`), and a full read of the existing
documentation package — not from the documentation's own claims about
itself.

Every score is 1–10. 10 is not "perfect" — it is "a buyer's own
technical diligence team would find nothing meaningful to push back
on." Scores below reflect a pre-acquisition codebase, not a mature,
multi-year enterprise product; that distinction matters more than any
single number.

## Scorecard

| Category | Score | Why |
|---|---|---|
| Architecture | 8/10 | Genuine layered/hexagonal design: `api/` → `services/` → `repositories/` → `core/`, with a real `DatabaseLike` Protocol (`core/db_protocol.py`) making SQLite and PostgreSQL interchangeable behind one interface. Dependency direction is correct throughout. |
| Folder structure | 7/10 | Conventional, predictable Python package layout (`services/`, `repositories/`, `security/`, `validators/`, `workers/`). Docked one point because the top-level package is still named `radar_sistemi` (Azerbaijani for "radar system") — a naming leftover from before this became an English-market product. |
| Code quality | 6.5/10 | Strong DI and exception-handling discipline undercut by a real bug (see Security/Correctness below) and dense in-code "engineering log" commentary (e.g. `core/database.py:41-110`) that reads as narrated development history rather than production code comments. |
| Naming | 5/10 | Class/function names are clean, consistent English. But user-facing exception messages and several log strings are in Azerbaijani across 19+ files (`api/deps.py:48`, `exceptions/domain.py`, `core/database.py`, `core/events.py`, `services/fine_service.py`, `services/ai_drift_service.py`). Every HTTP error body an English-speaking integrator sees mixes English JSON keys with Azerbaijani prose. This is the single most visible "not ready for an international enterprise buyer" signal in the codebase. |
| SOLID | 7/10 | Dependency Inversion is genuinely well executed (protocol-based DB swap, constructor injection throughout `composition_root.py`). Single Responsibility is violated in `FineService`, which knowingly conflates fine-calculation and full violation lifecycle management (`services/fine_service.py:27-31,55-173`, self-documented in a comment as an intentional trade-off). |
| DRY | 6/10 | A real copy-paste defect: `CameraService` was cloned from `RadarService` and, prior to this review's fixes, raised `UnknownRadarException`/`RadarOfflineException` for camera errors — now corrected (see "Fixes Applied" below). `RadarPassRequest` (API schema) and `PassEventDTO` (internal DTO) hand-duplicate ~25 fields with no shared source of truth. |
| KISS | 7/10 | No evidence of over-engineering — no speculative abstraction layers, no unused plugin systems, no premature microservice-splitting. The dual SQLite/PostgreSQL backend is the one place complexity could look like scope creep, but it maps to a real dev-vs-scale need and both backends share one Protocol, so it doesn't fork the codebase. |
| YAGNI | 7/10 | Consistent with KISS above — the codebase generally builds only what a traffic-enforcement backend needs. Minor exception: `main.py` (499 lines) is a demo/reference script, not the real entrypoint, and mixing "demo" and "documentation" concerns into one script is dual-purpose scope. |
| Design patterns | 8/10 | Adapter pattern for device integration (`integrations/device_adapter.py`, `integrations/canonical_models.py`), Repository pattern throughout, decorator-based cross-cutting authorization (`security/rbac.py`'s `@require_permission`), and a real Composition Root — all textbook-correct, not just named after patterns. |
| Layer separation | 8/10 | Routers never touch the database directly; services never construct HTTP concerns; repositories are the only SQL-touching layer. Confirmed by direct reading of `api/routers/violations.py`, `services/*.py`, `repositories/base.py`. |
| Dependency direction | 8/10 | Domain/business logic does not depend on infrastructure; infrastructure implements interfaces the domain defines (`core/db_protocol.py`). This is correct Dependency Inversion, not just layering by folder name. |
| Maintainability | 6.5/10 | Held back by the Azerbaijani-string issue (a real, repository-wide localization debt) and the narrative-comment style in `core/database.py`, which makes that file harder to skim than its logic warrants. |
| Readability | 7/10 | Individual functions and services are short and single-purpose. Docked for the volume of "Phase 2G FIX" / "Final closure pass" style historical commentary embedded in logic files rather than kept in commit messages or a changelog. |
| Scalability | 7/10 | Real horizontal-scale story: PostgreSQL backend, Kubernetes HPA on CPU+memory, durable database-backed worker queue surviving restarts (`migrations/0007_durable_worker_queue.sql`). Capped below 8 by an in-memory, single-process rate limiter (`security/rate_limiter.py`) that will not function correctly across multiple replicas — a real gap for the multi-instance deployment the rest of the stack is built for. |
| Security | 7/10 | See the dedicated finding below — this is the strongest area of the codebase. PBKDF2 at 600,000 iterations, RSA-PSS evidence signing with real key rotation, a DB-trigger-enforced immutable audit hash chain, fail-fast production secret validation, refresh-token theft detection. Held to 7 (not higher) because of one real access-control gap and in-process (non-HSM) key custody, both discussed below. |
| Performance | 7/10 | `tests/performance/` and `tests/concurrency/` are not placeholders — `tests/concurrency/test_writer_gate.py` documents and regression-tests a real, previously-reproduced SQLite writer-lock defect with a concrete root cause and fix. No independent throughput/latency benchmark exists for the PostgreSQL backend yet (self-disclosed in `docs/product/15-testing-and-validation.md`). |
| Database | 8/10 | 56 tables, real foreign keys/checks/unique constraints, ~60 indexes including deduplication-unique indexes for idempotency, immutability triggers on the audit log, and a hand-converted PL/pgSQL trigger layer to preserve identical exception semantics between SQLite and PostgreSQL — a level of care a superficial "add Postgres for the checkbox" effort would not include. |
| ORM usage | 6/10 | No ORM — hand-written, parameterized SQL behind a repository layer, with an explicit column allow-list for the one dynamic `UPDATE` builder (`repositories/violation_repository.py`). This is a defensible choice for a security-sensitive, dual-backend system (ORMs often paper over backend differences badly), but it means every new query is hand-written and reviewed by hand rather than generated — a real ongoing engineering cost, scored as a trade-off rather than a defect. |
| Configuration | 8/10 | `config/settings.py` fails fast in staging/production if required secrets (`RADAR_TOKEN_SIGNING_KEY`, `RADAR_ENCRYPTION_KEY`, `RADAR_EVIDENCE_SIGNING_KEY_PEM`) are missing; dev/test get ephemeral auto-generated keys instead. `.env.example` is genuinely a template, not a leaked real config. |
| Logging | 6/10 | Structured logging exists (`core/logger.py`) and is used consistently, but a meaningful fraction of log/exception text is in Azerbaijani (same issue as Naming, above) — a real problem for a buyer's own ops team reading production logs. |
| Testing | 8/10 | 347 passing / 9 skipped (skipped tests require a live PostgreSQL DSN and are not failures) — independently reproduced during this audit, matching `docs/product/15-testing-and-validation.md` after a one-test documentation-drift correction. Real regression tests exist for previously-found concurrency and RBAC-coverage defects, not just happy-path assertions. Coverage is uneven: 14+ of 27 service modules have no dedicated test file (though several are exercised indirectly via integration/e2e tests). |
| Error handling | 8/10 | A single, structured exception hierarchy (`exceptions/base.py`) maps uniformly to HTTP responses (`api/errors.py`) with a consistent JSON envelope; unexpected exceptions are logged server-side but never leak stack traces to callers. |
| Validation | 8/10 | Dedicated validators for plates, VIN, GPS, speed, timestamps, and radar codes, plus a country-profile registry (`validators/country_profiles/`) for jurisdiction-specific plate formats — a genuinely reusable pattern for a multi-country product. |
| API design | 7/10 | Versioned REST (`/api/v1/...`), consistent pagination, correlation IDs, structured errors. One real, self-documented access-control gap: the violations list/detail endpoints require only authentication, not a `CAN_VIEW_*` permission or ABAC region scoping (`api/routers/violations.py:1-8`) — acceptable for a single-tenant pilot, a real gap for a multi-region national deployment. |
| Documentation | 7.5/10 | Unusually disciplined for a project this size: every capability claim in `docs/product/` is labeled Implemented / Validated / Supported Integration Point / Customer-Provided / Not Yet Validated, and a dedicated, specific known-limitations register exists. Before this audit's fixes, it contained a copyright-holder name inconsistency, a one-test count discrepancy between two documents, and one section (ABAC) that overstated integration completeness relative to the code — all corrected as part of this engagement (see below). |
| CI/CD | 6/10 | Real CI (`.github/workflows/ci.yml`): matrix-tested pytest with coverage, `ruff` and `mypy` as hard gates, a schema-drift check, a dependency-review scan on PRs, and a Docker build smoke test. No SAST/secret scanning (no CodeQL/gitleaks/bandit equivalent), no container image vulnerability scan, and — most significantly — no CD stage at all. Nothing in this repository builds/pushes a release image or deploys anywhere; deployment is entirely manual today. |
| Docker | 8/10 | Multi-stage build, non-root UID, `HEALTHCHECK`, and reasonable image hygiene. No image digest pinning (`image: intep:latest` in Kubernetes manifests) and no registry-push pipeline. |
| Deployment | 7/10 | Genuinely production-shaped Kubernetes manifests: resource requests/limits, liveness/readiness probes, `readOnlyRootFilesystem`, dropped capabilities, topology spread, zero-downtime rolling updates, HPA, default-deny NetworkPolicy, PodDisruptionBudgets. Ingress and Secret manifests are `.example` only (not applied by default), and the CI's own k8s-validation job is admittedly YAML-syntax-only, not a live-cluster dry run. |
| Observability | 8/10 | Real, not stub: `/health/live` and `/health/ready` execute an actual `SELECT 1` against the database; `/metrics` uses the real `prometheus_client` library with HTTP, radar-pass, worker-queue, DB-pool, and auth-failure metrics with cardinality-safe labeling. |
| Monitoring | 6/10 | The platform emits metrics and logs correctly but bundles no aggregation, storage, alerting, or dashboarding system — self-disclosed in `docs/product/19-known-limitations.md`. This is a reasonable scope boundary (most enterprise buyers bring their own Prometheus/Grafana/ELK stack), but it means "monitoring" here means "instrumented," not "monitored out of the box." |
| Metrics | 8/10 | Same evidence as Observability — genuine Prometheus instrumentation at the HTTP, business-event, and infrastructure layers, not a placeholder `/metrics` route. |
| Licensing | 5/10 | The `LICENSE` file and copyright metadata are consistent (post-fix — see below) and clean (Proprietary/All Rights Reserved). But `docs/product/licensing/README.md` is explicitly a structural template with no committed pricing, jurisdiction, or license structure — meaning there is currently no executable commercial offer, only a framework for building one. This is normal at this stage of a product's life, not a defect, but it is a real gap between "documented" and "sellable today." |
| Developer Experience | 7/10 | Clean `pip install -r requirements.txt` + `python main.py` quick start with no external services required; clear test/lint/type-check commands; a genuinely runnable demo script. Held back by the mixed-language error/log strings, which will surprise a new contributor mid-debug. |
| Enterprise Readiness | 6/10 | The security and data-integrity engineering is enterprise-grade. The commercial packaging (pricing, support SLAs, compliance certifications, a resolved product name/version history, a completed CD pipeline) is not yet — this is a well-engineered pre-commercial platform, not a shipped enterprise product. |

**Overall technical score: 7.0/10** — meaningfully above typical
prototype/demo quality (real cryptographic evidence integrity, real
DI, real dual-backend data layer, a passing 347-test suite, honest
documentation), held back by a handful of concrete, cheap-to-fix
defects (a naming/localization debt spanning the codebase, one
copy-paste exception bug, incomplete CD/scanning automation, and a
licensing framework with no committed numbers yet) rather than by any
structural design flaw.

## Fixes Applied During This Engagement

The following were identified during this audit and corrected directly
in the repository (all 347 tests, `ruff`, and `mypy` re-verified clean
after each change):

1. **`CameraService` exception bug** (`services/camera_service.py`) —
   was raising `UnknownRadarException`/`RadarOfflineException` (copied
   from `RadarService`) for camera errors, so API clients received a
   `"UNKNOWN_RADAR"` error code for a missing *camera*. Added proper
   `UnknownCameraException`/`CameraOfflineException` types
   (`exceptions/domain.py`) and updated the service and its test
   (`tests/integration/national_platform/test_camera_and_cv_pipeline.py`).
2. **Copyright-holder inconsistency** — `docs/product/licensing/README.md`
   named a different legal name than `LICENSE`, `pyproject.toml`, and
   `README.md`. Corrected to match.
3. **Test-count documentation drift** — `docs/product/15-testing-and-validation.md`
   claimed "348 passed"; a direct local run produced **347 passed, 9
   skipped**, matching `PRODUCTION_READINESS_STATEMENT.md`. Corrected
   the discrepant document.
4. **Stale internal repository name** — `docs/product/demo/README.md`
   instructed `cd radar-sistemi-v3.1`, a leftover from an earlier
   internal project name. Corrected to the current repository name.
5. **ABAC integration-status oversell** — `docs/product/06-identity-and-access-management.md`
   described ABAC as "Layered on top of RBAC" without qualification.
   In fact the ABAC policy engine (`security/abac.py`) is implemented
   and independently tested but not yet wired into the violations
   read endpoints. Corrected the claim and added the gap explicitly to
   `docs/product/19-known-limitations.md`, rather than rush an
   unvalidated schema change (region modeling does not yet exist on
   the relevant entities) under time pressure.

## Not Fixed — and Why (Judgment Calls)

- **Azerbaijani strings across 19+ files.** This is the single largest
  remaining technical debt item, but it is a genuine localization
  project (every exception/log string, reviewed and replaced, then
  re-verified against every test that asserts on message content),
  not a one-line fix. Attempting it under time pressure risked
  breaking test assertions silently. It is the top item on the
  hardening roadmap in the [Final Due-Diligence Report](05-final-due-diligence-report.md).
- **In-memory rate limiter.** Replacing it with a distributed
  (Redis-backed) limiter is a real feature, not a bug fix — it needs
  its own design, dependency addition, and test coverage, and doing it
  half-way would be worse than leaving the current, honestly-disclosed
  single-instance limitation in place.
- **In-process evidence/token signing keys (no HSM/KMS).** Already
  correctly and prominently disclosed in the product documentation
  (`docs/product/19-known-limitations.md`,
  `docs/evidence-integrity-roadmap.md`). This is a legitimate roadmap
  item requiring a specific customer's KMS/HSM target, not something
  to bolt on speculatively.

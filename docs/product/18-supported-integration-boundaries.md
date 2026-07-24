# 18. Supported Integration Boundaries

This document lists the concrete technical interfaces the Intelligent
National Traffic Enforcement Platform exposes
for each external integration point named in
[17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md) —
i.e. exactly where a deploying organization's own system, hardware, or
provider is expected to connect.

| Integration Point | Interface Provided by the Platform | What the Customer Connects |
|---|---|---|
| Radar/camera device ingestion | Canonical Data Model + device-adapter pattern (`integrations/device_adapter.py`); illustrative example adapters included | An adapter matching the customer's actual device vendor's wire protocol |
| External Authority System (government back office) | Versioned REST API (`/api/v1/...`) + API-client registration with scoped permissions | The customer's or integrator's client code calling that API |
| AI/CV detection provider | `computer_vision_service.submit_detection()` — accepts an event type, confidence score, plate candidate, and originating AI model ID | A real computer-vision model or provider producing those detection events |
| AI model governance | AI model registry with a maker/checker-enforced lifecycle (register → test → evaluate → approve → deploy) | The customer's actual AI model(s), registered through this lifecycle |
| SMS delivery | `NotificationJob(channel="SMS", ...)` enqueued to the durable background worker; OTP generation/verification is real | A real SMS gateway integration in the worker's delivery step (currently a stub/log-only delivery) |
| Email delivery | `NotificationJob(channel="EMAIL", ...)` enqueued the same way | A real email service integration in the worker's delivery step (currently a stub/log-only delivery) |
| External Identity Provider (SSO) | The platform's own authentication/session model (username+password, MFA, JWT-style sessions) | A SAML/OIDC federation layer, if desired, would be a new integration built in front of or alongside this model |
| PostgreSQL production infrastructure | `RADAR_DB_BACKEND=postgres` + `RADAR_POSTGRES_DSN`, validated against a real PostgreSQL 16 server | A production-grade, backed-up, appropriately available PostgreSQL instance/DSN |
| HSM / cloud KMS for evidence-key custody | RSA-PSS/SHA-256 signing with a rotating-key registry, currently backed by in-process key material | A PKCS#11 or cloud-KMS-backed signing provider — see `docs/evidence-integrity-roadmap.md` for the documented integration shape |
| TLS termination | The application serves plain HTTP on port 8000 | A reverse proxy / load balancer / ingress controller performing TLS termination in front of it |
| Log/metrics aggregation | Structured rotating logs + a Prometheus-compatible `/metrics` endpoint | A log pipeline and a Prometheus-compatible metrics backend (or equivalent) |
| Country-specific plate/VIN validation | A pluggable country-profile registry (`validators/country_profiles/`), selected via `RADAR_COUNTRY_CODE` | A new country-profile module, if the deploying jurisdiction's format isn't already covered by the bundled `az`/`generic` profiles |
| Applicable law/fine data | A versioned, audited law-article amendment mechanism | The deploying jurisdiction's actual legal citations, fine amounts, and penalty points, replacing the illustrative seed data |

Every row above is a **Supported Integration Point**: the platform's
side of the interface is implemented and (where noted elsewhere in this
package) tested, but the specific external counterpart has not been
connected or validated against a real instance of it as part of this
delivery.

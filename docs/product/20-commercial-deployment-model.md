# 20. Commercial Deployment Model

This document describes, at a product level, how the Intelligent
National Traffic Enforcement Platform is intended
to be commercially delivered and deployed. For specific licensing
structures and contractual terms, see [licensing/](licensing/README.md)
(a template — not legal advice, and not a substitute for a negotiated
agreement).

## What Is Supplied by the Platform

- The complete application codebase: API layer, business-rule services,
  data-access layer, security/identity subsystem, evidence-integrity
  subsystem, background workers, integration adapters, and their
  automated test suite.
- Deployment artifacts: a Dockerfile, Docker Compose files (SQLite
  default and PostgreSQL validation overlay), and Kubernetes manifest
  templates.
- The commercial and technical documentation package this document is
  part of.
- A demo package ([demo/](demo/README.md)) suitable for a proof-of-
  concept or sales demonstration.

## What Is Supplied by the Customer

See [17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md)
for the complete list: physical radar/camera hardware, connections to
external government/authority systems, a production PostgreSQL
instance (if using that backend), an HSM/KMS (if required by the
deployment's evidentiary standard), SMS/email delivery providers,
cloud/datacenter infrastructure, TLS termination, observability
infrastructure, and confirmation of jurisdiction-specific legal/format
data.

## Typical Engagement Phases

1. **Evaluation** — the customer reviews this documentation package and
   runs the platform locally (SQLite quick start) or against the
   PostgreSQL validation overlay.
2. **Scoping** — identifying which Supported Integration Points (see
   [18-supported-integration-boundaries.md](18-supported-integration-boundaries.md))
   the customer's deployment requires, and which are already available
   in the customer's environment versus need to be built.
3. **Customization** — country-profile addition (if needed), law/fine
   data replacement, device-adapter development for the customer's
   actual hardware vendor, and any Identity Provider federation.
4. **Infrastructure provisioning** — the customer (or an integrator)
   provisions production infrastructure per
   [11-deployment-options.md](11-deployment-options.md) and
   [`docs/infrastructure.md`](../infrastructure.md).
5. **Deployment and validation** — deployment to the customer's
   infrastructure, followed by acceptance testing against the
   customer's own criteria.
6. **Operations and support** — ongoing operation by the customer's
   team, optionally with a support/maintenance agreement (see
   [licensing/](licensing/README.md)).

## Acceptance / Validation Model

A deploying organization's acceptance criteria are ultimately its own,
but this package's [15-testing-and-validation.md](15-testing-and-validation.md)
provides a reproducible baseline (exact commands and results) that any
acceptance process can build on or reference directly.

## What This Document Does Not Cover

Pricing, specific contract terms, service-level agreements, support
response times, and jurisdiction-specific legal terms are commercial
matters between the platform provider and a specific customer, and are
intentionally not stated here — see [licensing/](licensing/README.md)
for the licensing structures under which such terms would be
negotiated.

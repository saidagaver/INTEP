# 1. Product Overview

## What the Intelligent National Traffic Enforcement Platform Is

The Platform is a backend software
platform for centralized, evidence-grade traffic violation detection,
enforcement workflow, and regulatory audit. It ingests events from radar
speed-detection devices and cameras, evaluates them against configurable
traffic law, produces cryptographically signed evidence, routes
ambiguous or high-severity cases through a human review workflow, and
maintains a tamper-evident audit trail suitable for legal and regulatory
scrutiny.

It is designed for deployment by a **Traffic Authority**, **Law
Enforcement Authority**, or similarly mandated government or municipal
body, either directly or through a systems integrator.

## What the Platform Is Not

- It is not a hardware vendor. It does not manufacture or supply radar
  units, cameras, or roadside infrastructure.
- It is not a government system of record. It is a platform that a
  Traffic Authority operates and that can integrate with external
  government/authority systems (see
  [09-integration-architecture.md](09-integration-architecture.md)).
- It is not a general-purpose surveillance platform. Its data model,
  workflows, and access controls are purpose-built for traffic
  enforcement and its regulatory obligations (evidentiary integrity,
  audit retention, appeal handling, four-eyes review of high-severity
  determinations).

## Origin and Maturity

The Platform began as a domain-logic prototype (average-speed and
instant-speed violation calculation) and was progressively hardened into
a layered, tested, typed backend platform: a full Clean Architecture
refactor, a security-architecture pass (authentication, RBAC, evidence
signing, audit integrity), a national-platform governance layer
(computer-vision human review, AI model governance, identity and access
governance, enterprise integration), and a PostgreSQL backend validated
against a real database server.

This is a **reference implementation**: a complete, internally
consistent, tested software platform, ready to be evaluated,
customized, and integrated by a deploying organization. It is not a
finished national deployment — see
[19-known-limitations.md](19-known-limitations.md) and
[17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md)
for the exact boundary between what is delivered and what the deploying
organization must supply.

## Who This Documentation Is For

- **Technical evaluators / solution architects** — start with
  [04-system-architecture.md](04-system-architecture.md),
  [05-security-architecture.md](05-security-architecture.md), and
  [15-testing-and-validation.md](15-testing-and-validation.md).
- **Procurement / commercial stakeholders** — start with
  [02-executive-summary.md](02-executive-summary.md) and
  [20-commercial-deployment-model.md](20-commercial-deployment-model.md).
- **Integration engineers at a deploying organization** — start with
  [09-integration-architecture.md](09-integration-architecture.md) and
  [17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md).
- **Anyone wanting to see the platform run** — see
  [demo/README.md](demo/README.md).

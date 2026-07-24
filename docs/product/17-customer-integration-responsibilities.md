# 17. Customer Integration Responsibilities

This document lists what a deploying organization ("customer") must
supply, connect, or operate in order to run the Intelligent National
Traffic Enforcement Platform as a production
system. See [18-supported-integration-boundaries.md](18-supported-integration-boundaries.md)
for the corresponding integration interfaces the platform exposes for
each item.

## Physical Infrastructure

- **Radar and camera hardware.** The Platform is a software platform; it
  does not manufacture, sell, or supply physical radar units, cameras,
  mounting infrastructure, or roadside networking equipment.
- **Datacenter or cloud hosting infrastructure** for running the
  application containers/servers.
- **Network connectivity** between roadside devices and the platform's
  ingestion endpoints.

## External Systems

- **Government/authority back-office systems** (national vehicle
  registry, citizen fine-payment portal, judiciary case management,
  etc.) — the platform exposes a REST API and API-client registration
  mechanism for this purpose; the specific integration to a specific
  government system is customer-scoped work.
- **External Identity Provider** for SSO/federated login, if desired,
  in place of or alongside the platform's built-in authentication.
- **SMS and/or Email delivery provider** for OTP and notification
  delivery — the platform generates and verifies OTPs correctly; only
  the transport (an actual SMS gateway or email service) must be
  connected.
- **AI/Computer Vision detection provider or in-house model service**
  for the secondary-violation detection categories (seatbelt, phone
  use, lane discipline, etc.) — the platform's human-review and AI
  governance workflow operates on whatever detection events are
  submitted to it.

## Production Infrastructure

- **Production-grade PostgreSQL infrastructure** (if choosing the
  PostgreSQL backend) — a managed database service or a
  self-operated, appropriately backed-up, appropriately available
  PostgreSQL instance.
- **Hardware Security Module (HSM) or cloud KMS**, if the deploying
  organization's evidentiary or regulatory requirements call for
  key custody stronger than the platform's current in-process key
  storage — see
  [`docs/evidence-integrity-roadmap.md`](../evidence-integrity-roadmap.md).
- **TLS termination** (a reverse proxy, load balancer, or ingress
  controller with a valid certificate) — the application itself serves
  plain HTTP; TLS termination in front of it is a standard, expected
  deployment-topology decision left to the deploying organization.
- **Backup storage and scheduling infrastructure** — see
  [14-backup-and-disaster-recovery.md](14-backup-and-disaster-recovery.md).
- **Observability infrastructure** (log aggregation, metrics
  storage/dashboards, alerting) — see
  [13-operations-and-monitoring.md](13-operations-and-monitoring.md).

## Legal and Regulatory

- **Confirmation of applicable law/fine data.** The law articles, fine
  amounts, and penalty-point values bundled in this repository
  (`radar_sistemi/app/config/law_data.py`) are **illustrative sample
  data** for demonstration purposes and must be replaced with the
  deploying jurisdiction's actual, current legal citations before any
  production use. The law-versioning and amendment-audit mechanism is
  implemented and validated; the specific legal content it holds is
  always customer-supplied.
- **Confirmation of applicable license-plate/VIN formats.** A
  country-profile abstraction
  (`radar_sistemi/app/validators/country_profiles/`) already supports
  pluggable plate/VIN validation rules, selected via
  `RADAR_COUNTRY_CODE`; a deploying jurisdiction whose format is not
  already implemented needs a new country profile added (a small,
  isolated, well-defined change — see the existing `az.py` and
  `generic.py` profiles as a template), not a change to core
  violation-processing logic.
- **Data protection and privacy compliance.** Field-level encryption for
  PII is implemented; determining and implementing full compliance with
  the deploying jurisdiction's specific data-protection law (e.g.
  retention periods, data-subject rights, cross-border transfer rules)
  is a legal/compliance responsibility of the deploying organization.

## Organizational

- **Staffing and procedures** for reviewing CV detection events,
  supervising four-eyes approvals, operating the security monitoring
  dashboard, and running access-certification campaigns — the platform
  provides the workflow and audit trail; operating it is an
  organizational function.
- **A registered administrator population and role assignments**
  appropriate to the deploying organization's actual org chart —
  the platform ships with a role catalog and seed mechanism, not
  pre-populated real accounts.

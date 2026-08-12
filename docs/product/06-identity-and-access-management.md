# 6. Identity and Access Management

## Role-Based Access Control (RBAC) — Implemented, Validated

The platform ships with a role catalog covering the full traffic
enforcement and national-platform workflow:

| Role | Purpose |
|---|---|
| SuperAdmin | Full authority — access to all functions |
| SystemAdmin | System configuration, user/role management |
| Traffic Authority Operator | Day-to-day operations (radar/road setup, whitelist, VIN registry) |
| Auditor | Read-only audit/report access |
| Support | Technical support — radar health/configuration |
| ReadOnly | Read-only access |
| Monitoring Operator | Real-time monitoring (radar health, security indicators) |
| Police | Violation review / appeal investigation |
| AI Administrator | AI model registration/lifecycle management (no approval authority) |
| Security Administrator | Break-glass activation / JIT access grants / security administration |
| Supervisor | Supervisor-level approval of CV human-review and operational-command decisions (four-eyes) |

Every privileged service method calls an explicit permission check
(`CAN_*` permission constants — over 30 distinct permissions covering
radar/road management, law amendment, evidence access, AI model
approval, break-glass, access certification, and more). This is not
merely a convention: an automated AST-walking regression test
(`tests/security/test_authorization_coverage.py`) scans the service
layer and fails the build if a new privileged method is added without a
corresponding permission check.

Dynamic permissions can also be created and attached to a role at
runtime (`CAN_MANAGE_ROLES`), without a code change — useful for
customer-specific role customization post-deployment.

## Attribute-Based Access Control (ABAC) — Implemented, Validated (policy engine); Partially Integrated

A standalone ABAC policy-evaluation engine (`security/abac.py`) is
implemented and unit-tested independently of RBAC: access decisions can
depend on context attributes such as the acting user's assigned region
versus a resource's region, on-shift status, device trust, or the
current security posture (e.g. a declared `LOCKDOWN` state that changes
which roles may act).

In this release, the engine is called by the operations-command module;
it is **not yet wired into every read endpoint** that would benefit from
region-scoping (e.g. the violations list/detail endpoints currently
authorize on RBAC alone — see
[19-known-limitations.md](19-known-limitations.md)). Wiring `evaluate()`
into a new endpoint requires only supplying an `AccessContext`; it does
not require new data-model work for the currently-integrated call sites,
but broader rollout (e.g. region-scoped violation visibility) requires
first modeling a `region` attribute on the relevant resources, which the
reference schema does not yet carry.

## Just-in-Time (JIT) Access — Implemented, Validated

A Security Administrator can grant a user a specific permission for a
bounded time-to-live, for a stated business reason. The grant expires
automatically and is fully audited.

## Break-Glass Emergency Access — Implemented, Validated

A Security Administrator can activate emergency access during a
critical incident. Activation automatically creates a `SECURITY` audit
entry and requires a documented post-hoc review before the incident is
considered closed.

## Access Certification — Implemented, Validated

Periodic access-review campaigns: a reviewer works through a list of
user/role assignments and records a CERTIFIED/REVOKED decision for
each, producing an auditable access-recertification record.

## Device Identity and API Clients — Implemented, Validated (software logic)

- A certificate-based device identity registry for radar/camera devices
  (issuance, trust lookup).
- Registration of external API clients with scoped permissions (e.g.
  `read:violations`, `read:vehicles`) and a client secret shown only at
  creation time (never persisted in retrievable form).

This is an internal trust registry, not a substitute for a hardware
root of trust or a certificate authority — see
[05-security-architecture.md](05-security-architecture.md) for the exact
boundary.

## External Identity Federation — Supported Integration Point

The platform's authentication model is self-contained (its own
username/password + MFA + session model). Federating identity with an
external Identity Provider (SAML/OIDC, a national digital-identity
system, or a corporate directory) is a **Supported Integration Point**,
not implemented in the current release — see
[17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md)
and [18-supported-integration-boundaries.md](18-supported-integration-boundaries.md).

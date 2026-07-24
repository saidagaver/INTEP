# 9. Integration Architecture

## Design Principle: Vendor Neutrality

The Intelligent National Traffic Enforcement Platform does not assume a specific radar/camera hardware vendor, a
specific government back-office system, or a specific external identity
provider. Every external dependency is mediated through an explicit
adapter or configuration point, so a deploying organization's specific
vendor mix is an integration exercise, not a platform fork.

## Canonical Data Model (CDM) — Implemented, Validated (software logic)

Incoming device events (a vehicle pass reading, whatever its vendor
wire-format) are normalized into one internal representation (the
Canonical Data Model) before entering the violation-processing pipeline.
This decouples the business-rule/violation-processing code entirely
from any given vendor's payload format.

## Device Adapter Pattern — Implemented, Validated (software logic)

`radar_sistemi/app/integrations/device_adapter.py` implements the
adapter pattern with illustrative example adapters (parsing a
vendor-specific raw payload into the Canonical Data Model). These
adapters demonstrate the integration pattern; they are not warranted to
match the wire protocol of any specific commercial device line as
shipped — connecting a real device requires writing (or having the
Platform's professional services write) an adapter matching that device's actual
protocol. This is a **Supported Integration Point**.

## Integration Hub — Implemented, Validated (software logic)

Outbound calls to external systems go through an integration hub with
configurable retry attempts and a dead-letter queue for calls that
exhaust their retries — so a transient outage in an external system
does not silently lose an integration event.

## External Authority System Integration — Supported Integration Point

The platform is designed to expose data (violations, evidence, vehicle
records) to an External Authority System (a national vehicle registry,
a citizen-facing fine-payment portal, a judiciary case-management
system, etc.) via its REST API and the API-client registration
mechanism (see
[06-identity-and-access-management.md](06-identity-and-access-management.md)).
No specific government system integration is implemented or has been
validated against a real government endpoint in the current release —
this is explicitly a **Supported Integration Point**, to be scoped
per-deployment.

## AI/CV Provider Integration — Supported Integration Point

The Computer Vision + Human Review pipeline
(see [03-key-capabilities.md](03-key-capabilities.md)) is built to
accept detection events from an AI/CV provider (`ai_model_id`,
confidence score, plate candidate, event type). No real computer-vision
model is bundled; connecting a real AI/CV provider or in-house model
service is a **Supported Integration Point**. The AI Model Governance
layer (registry, maker/checker approval) is implemented and applies to
whatever model is ultimately connected.

## Notification Provider Integration — Supported Integration Point

SMS/Email one-time-passcode and notification generation logic is fully
implemented; the actual delivery channel (a real SMS gateway or email
service provider) is **Customer-Provided** — see
[17-customer-integration-responsibilities.md](17-customer-integration-responsibilities.md).

## Summary Table

| Integration Point | Status |
|---|---|
| Radar/camera device ingestion (Canonical Data Model + adapter pattern) | Implemented, Validated (software logic); real-device adapters are Supported Integration Points |
| External Authority System (government back office) | Supported Integration Point |
| AI/CV detection provider | Supported Integration Point |
| SMS/Email delivery provider | Customer-Provided |
| External Identity Provider (SSO/federation) | Supported Integration Point |
| PostgreSQL production infrastructure | Customer-Provided (see [11-deployment-options.md](11-deployment-options.md)) |
| HSM/KMS for evidence-key custody | Supported Integration Point |

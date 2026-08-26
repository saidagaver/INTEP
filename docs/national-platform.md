# INTEP — Enterprise Traffic Enforcement Platform — Specification Traceability & Extensions

This document maps which parts of the user-supplied "Extensions.docx" specification
(7 VOLUMES, 65 sections) HAVE been implemented as code, and which parts have been
DELIBERATELY left out (because they constitute physical infrastructure or
organizational process rather than software). The goal is to avoid creating a
false sense of security or completeness.

## Why "everything" was not implemented

The specification itself describes more than 20 distinct "enterprise" platforms
(National Identity Federation, SOC/SIEM, National Data Governance Center, Asset
Management, ITSM, Document Management, GIS/Digital Twin, etc.) — each of which,
in the real world, either takes years to build from scratch or means purchasing
and integrating an off-the-shelf product (Splunk, Okta, ServiceNow, ArcGIS; see
the time/budget estimate from the earlier discussion). This prototype demonstrates
ONLY the **Platform-specific CORE LOGIC of each platform that can reasonably be
expressed in code**.

## What has been implemented

| Specification section | Status | File |
|---|---|---|
| §1.4 Camera Management | Done — full CRUD + health monitoring, parallel to radar | `services/camera_service.py` |
| §1.5-1.9 Computer Vision + Human Review | Done — AI Decision Policy (no automated legal outcome), Four-Eyes | `services/computer_vision_service.py`, `services/human_review_service.py` |
| §7.11 AI Feedback | Done — rejected events are written to `AIFeedbackRecord` | `repositories/cv_repository.py` |
| §8.10 AI Model Lifecycle | Done — full lifecycle + Separation of Duties (maker ≠ checker) | `services/ai_model_service.py` |
| §8.x AI Model Drift Detection | Done — window-comparison drift analysis (STABLE/WARNING/DRIFT) based on `AIFeedbackRecord`/`CVDetectionEvent`; it only DETECTS drift and does NOT automatically replace or deactivate the model | `services/ai_drift_service.py` |
| §6.7/§10 Device Identity | Done — certificate METADATA only (NOT a real PKI) | `services/device_identity_service.py` |
| §11 API Client Management | Done | `services/device_identity_service.py` |
| §21 JIT Access | Done — fully functional, automatic expiry | `services/iag_service.py` |
| §21 Break-Glass | Done — mandatory post-use review | `services/iag_service.py` |
| §21 Access Certification | Done — campaign/decision workflow | `services/iag_service.py` |
| §21 PAM Session | Done — metadata/command log only (NOT real "session recording") | `services/iag_service.py` |
| §21.5 ABAC | Done — Region/Shift/Device-Trust/Lockdown policies | `security/abac.py` |
| §7 Data Dictionary | Done — AUTOMATICALLY generated from the schema | `services/data_governance_service.py` |
| §7/§22 Data Catalog + Quality | Done — 4 concrete quality checks | `services/data_governance_service.py` |
| §22 KMS (key rotation) | Done — registration/history only (NOT a real HSM) | `services/data_governance_service.py` |
| §51 Incident Lifecycle | Done — full state machine (DETECTED → REVIEWED) | `services/operations_command_service.py` |
| §51 Alert Correlation | Done — simple time-window-based correlation | `services/operations_command_service.py` |
| §51 Shift Management | Done | `services/operations_command_service.py` |
| §51 Command Workflow | Done — maker-checker (Separation of Duties) | `services/operations_command_service.py` |
| §20 Canonical Data Model + Adapter Pattern | Done — 3 sample vendor adapters (Bosch/Hikvision/Generic) | `integrations/device_adapter.py` |
| §20 Integration Hub (retry/DLQ) | Done | `integrations/integration_hub.py` |
| VOLUME III Separation of Duties | Done — applied in AI Model and Operational Command | — |

## Parts deliberately left WITHOUT code

| Specification section | Reason |
|---|---|
| Physical data centers, geo-replication, real Disaster Recovery | Construction/infrastructure, not code |
| Real Computer Vision/AI models (license plate recognition, seatbelt detection, etc.) | Requires thousands of labeled samples and months of training (see time estimate) |
| Real network equipment (SDN/SD-WAN/routers), Section 50 | Physical equipment — cannot be managed by code |
| SOC/SIEM/SOAR (Sections 23, 54) | This means buying an off-the-shelf product such as Splunk/Sentinel — building it from scratch makes no sense |
| GIS/Digital Twin (Section 52) | Requires a mapping engine (ArcGIS/Mapbox), which is NOT present in this prototype |
| Asset/ITSM/Document/Vendor/Training platforms (Sections 53, 57, 58, 62-64) | These are off-the-shelf products such as ServiceNow/SharePoint |
| Real PKI/HSM key custody (private key custody) | `EvidenceService.sign()` uses a REAL asymmetric (RSA-PSS) signature, and REAL key rotation is implemented (see `docs/evidence-integrity-roadmap.md`) — BUT the private key(s) are stored within the application process; this is NOT real HSM custody. The backup signature is STILL (deliberately, under a different threat model) HMAC-based |
| Real MFA hardware tokens, real CAPTCHA verification | Requires an external provider |
| 24/7 NOC/SOC staffing, certification audits | Organizational processes, not code |
| VOLUMES V/VI/VII (Engineering Standards, Security Framework, Operations Manual) | The specification provides ONLY headings for these — there is no content |

## New roles and permissions

Roles: `AI Administrator`, `Security Administrator`, `Supervisor` (added ON TOP
OF the existing SuperAdmin/SystemAdmin/Traffic Authority Operator/Auditor/
Support/ReadOnly/Monitoring Operator set). New permissions:
`CAN_MANAGE_CAMERA`, `CAN_REVIEW_CV_EVENT`, `CAN_APPROVE_CV_EVENT`,
`CAN_MANAGE_AI_MODELS`, `CAN_APPROVE_AI_MODEL`, `CAN_MANAGE_DEVICE_IDENTITY`,
`CAN_MANAGE_API_CLIENTS`, `CAN_GRANT_JIT_ACCESS`, `CAN_USE_BREAK_GLASS`,
`CAN_REVIEW_BREAK_GLASS`, `CAN_MANAGE_ACCESS_CERTIFICATION`,
`CAN_MANAGE_DATA_GOVERNANCE`, `CAN_MANAGE_INCIDENTS`,
`CAN_APPROVE_OPERATIONAL_COMMAND`, `CAN_EXECUTE_OPERATIONAL_COMMAND` (see
`services/authorization_service.py`).

## New tables (migrations/0004)

Camera, CameraHealth, CVDetectionEvent, AIFeedbackRecord, AIModel,
DeviceCertificate, APIClient, JITAccessGrant, BreakGlassAccessLog,
AccessCertificationCampaign/Item, PAMSession, DataCatalogEntry,
DataQualityIssue, KeyRotationLog, Incident, AlertCorrelationGroup/
IncidentCorrelation, OperatorShift, OperationalCommand — 20 tables in total.

## Test coverage

`tests/integration/national_platform/` (previously `tests/test_national_platform/`;
the test suite has since been reorganized, see `tests/README.md`) — 48 tests:
Camera/CV/Human-Review (AI Decision Policy + Four-Eyes), AI Model Lifecycle
(Separation of Duties), Device Identity, IAG (JIT/Break-Glass/Access
Certification/PAM), ABAC, Data Governance (Data Dictionary + Quality),
NOCCP (Incident/Correlation/Shift/Command), Integrations (Adapter
Pattern/Hub). Total test count (full suite): **309 tests** — see the
changelog tables in README.md for the complete growth history.

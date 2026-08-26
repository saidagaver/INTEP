# INTEP — Enterprise Traffic Enforcement Platform — Product Demonstration Package

This package walks through the Platform's end-to-end workflow, using the platform's own reference demo
script (`main.py`) as the source of truth. Every step below corresponds
to a real, runnable scenario in that script — nothing in this document
describes a capability that isn't directly executable today.

## Demo Objectives

By the end of this walkthrough, a technical evaluator will have
observed, first-hand:

1. The full enforcement pipeline: **radar/camera event → vehicle
   detected → plate recognized → violation evaluated → evidence created
   → evidence signed → reviewed → human approval/rejection → fine
   determination → audit trail → reporting.**
2. RBAC enforcement (a role without permission is denied, not silently
   allowed).
3. AI/CV human-in-the-loop governance, including four-eyes approval for
   critical events.
4. Evidence and audit-log cryptographic integrity, including a tamper
   attempt being detected and rejected.
5. Security controls in action: MFA, account lockout, rate limiting,
   PII encryption, session management.

## Environment and Prerequisites

- Python 3.9+ and the repository's dependencies (`pip install -r
  requirements.txt`).
- No external services required — the demo runs entirely against a
  local SQLite database created fresh on each run (any existing
  `radar_sistemi.db` in the working directory is removed first).
- Approximate run time: under one minute.

## Running the Demo

```bash
git clone <repository>   # or use your existing local checkout
cd intelligent-national-traffic-enforcement-platform
pip install -r requirements.txt
python3 main.py
```

The script prints each scenario's action and result to standard output
in sequence. What follows maps each phase of the printed output to the
underlying capability it demonstrates.

## Step-by-Step Walkthrough

### 1. Identity and Access Setup (Scenario 0)

An administrator account is created and logs in. A second account with
the `Operator` role attempts to amend a law article — a privileged,
`CAN_EDIT_LAW`-gated operation — and is correctly **denied** with a
`PermissionDeniedException`. This demonstrates RBAC is enforced at the
service layer, not merely hidden from the UI.

**Expected result:** the SuperAdmin login succeeds; the Operator's law
amendment attempt is rejected with an explicit permission-denied
message.

### 2. Radar/Camera Network Setup

Five radar devices are registered along a road, with segments and speed
limits between them, plus one camera. This is the physical-network
configuration a Traffic Authority would perform once, via the API or an
administrative tool, before live enforcement begins.

### 3. Vehicle Detected → Plate Recognized → Violation Evaluated (Scenarios 1-7)

A sequence of vehicle-pass events is submitted, each demonstrating a
distinct rule:

- **Average-speed violation** across a multi-segment route with mixed
  speed limits.
- **Route selection**: the platform independently evaluates the fastest
  legally-permitted route between two points.
- **Instant vs. average speed**: when both could apply, only the larger
  fine is issued — never both.
- **Exempt (whitelisted) vehicle**: the violation is still recorded (for
  transparency/audit purposes) but the fine is zero.
- **Law versioning**: an older event is fined under the law version in
  effect at the time it occurred; a newer event under the amended
  version — both from the same amendment, applied correctly by
  timestamp.
- **Plate format tolerance**: differently-formatted but equivalent plate
  strings (`77xy777` vs `77 XY 777`) normalize identically; a
  motorcycle-format plate is accepted.

**Expected result:** the printed `VIOLATION` table at the end of the
script shows each violation's plate, type, measured/limit speed, law
code, fine amount, penalty points, and status — directly observable
proof the calculation engine produced the expected outcome for each
scenario.

### 4. Evidence Created and Signed, Chain Verified (Scenario 8e, 9f)

The evidence chain's cryptographic integrity is verified
(`evidence_service.verify_chain()`), and the custody log for a piece of
evidence is inspected, showing exactly who/when it was accessed.

**Evidence verification, via the API:**
```bash
curl -H "Authorization: Bearer <token>" \
     http://127.0.0.1:8000/api/v1/violations/<id>
```
(Run `uvicorn radar_sistemi.app.api.app:app --reload` separately to
exercise the HTTP API rather than the in-process demo script.)

### 5. Computer Vision Detection → Human Review → Approval (Scenario 10c-10f)

- An AI model is registered, tested, evaluated, and approved for
  production — with the platform correctly **rejecting** the model's
  own registrant from approving it (maker/checker separation).
- A CV detection event (seatbelt violation) is submitted. It does
  **not** become a `Violation` until an operator reviews and approves
  it — demonstrating the human-in-the-loop policy is structural, not a
  UI convention.
- A **critical** event type (suspected fake plate) additionally requires
  independent supervisor approval — the operator cannot approve it as
  their own supervisor (four-eyes enforcement).
- A rejected detection produces an AI feedback record, capturing the
  original prediction and the reviewer's reasoning for future model
  improvement.

### 6. Fine / Enforcement Outcome

Every processed violation (Scenarios 1-7 and the CV-derived violations
in Scenario 10) has a fine amount, penalty points, and status recorded
against it, ready for downstream enforcement action (payment
processing, appeal handling) by systems the deploying organization
connects — see
[`docs/product/09-integration-architecture.md`](../09-integration-architecture.md).

### 7. Audit Trail (Scenario 9g)

The demo attempts a direct `UPDATE` against the `AuditLog` table,
bypassing the application layer entirely — and it is **rejected by a
database-level trigger**, not merely by application code. The audit hash
chain is then independently re-verified.

### 8. Reporting (Scenario 9h)

A CSV export of violations is generated via
`report_service.export_violations_csv()`, gated behind
`CAN_EXPORT_REPORT` — the same mechanism a reporting dashboard or a
government back-office integration would call via the API.

## Failure and Recovery Demonstration

Two failure-handling behaviors are directly demonstrated within the
script itself:

- **Audit tampering is rejected, not silently accepted** (Scenario 9g,
  above) — proof the audit trail resists a direct-database-access
  attack, not just an application-layer one.
- **Account lockout under repeated failed logins** (Scenario 8c) and
  **IP-based rate limiting under a login flood** (Scenario 9a) — both
  fail closed (denying further attempts) rather than failing open.

For a database-level failure/recovery demonstration (not part of
`main.py`), run the automated backup/restore verification, which
includes a deliberately tampered backup being detected and rejected:

```bash
python scripts/backup.py
python scripts/verify_backup_restore.py
```

See [`docs/product/14-backup-and-disaster-recovery.md`](../14-backup-and-disaster-recovery.md).

## What This Demo Does Not Show

This demo runs against a local SQLite database with fabricated sample
data and illustrative law/fine content — see
[`docs/product/19-known-limitations.md`](../19-known-limitations.md). It
does not demonstrate a real radar/camera device, a real AI/CV model, a
real government system integration, or a real PostgreSQL deployment.
For the PostgreSQL integration validation demonstration, see
[`docs/product/15-testing-and-validation.md`](../15-testing-and-validation.md).

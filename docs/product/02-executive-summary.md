# 2. Executive Summary

## The Problem

Traffic authorities that deploy radar and camera enforcement face three
compounding challenges: (1) unifying heterogeneous device vendors behind
one enforcement workflow, (2) producing evidence that will withstand
legal challenge — with a demonstrable chain of custody and cryptographic
integrity — and (3) governing an increasing reliance on AI/computer
vision detection without surrendering human accountability for legal
outcomes.

Point solutions from individual hardware vendors typically solve none of
these at the platform level: they are device-specific, offer limited
evidentiary rigor, and were not built with AI governance or multi-agency
identity/access requirements in mind.

## The Solution

The Intelligent National Traffic Enforcement Platform is a vendor-neutral backend platform that sits between the
device layer (radars, cameras) and the enforcement/legal process. It:

- Normalizes events from different device vendors into a single
  Canonical Data Model via an adapter pattern.
- Calculates instant-speed and multi-segment average-speed violations
  against externally configurable, versioned law/fine data.
- Evaluates AI/CV-detected secondary violations (lane discipline,
  seatbelt, phone use, wrong-way driving, and others) under a strict
  human-in-the-loop policy — no AI detection becomes a legal outcome
  without human confirmation, and critical event types require a second,
  independent supervisor approval.
- Produces RSA-PSS/SHA-256-signed evidence with real key rotation and a
  recorded chain of custody.
- Enforces role-based and attribute-based access control suitable for a
  multi-agency deployment, with just-in-time access, break-glass
  emergency access, and periodic access certification.
- Maintains a cryptographically hash-chained, database-immutable audit
  log.

## Why This Matters to a Buyer

- **Reduced integration risk.** The adapter pattern and Canonical Data
  Model mean onboarding a new device vendor is a bounded, isolated
  change, not a platform rewrite.
- **Defensible evidence.** Cryptographic signing, chain of custody, and
  audit-log integrity are built into the data path, not bolted on for a
  compliance checklist.
- **Governable AI adoption.** The platform lets a Traffic Authority use
  computer vision to scale detection while keeping a human, accountable
  decision-maker in the loop for every legal outcome — including a
  maker/checker separation for the AI models themselves.
- **Deployment flexibility.** A dual database backend (SQLite for
  single-host/pilot deployments, PostgreSQL for horizontally scaled
  production) is implemented and, for PostgreSQL, validated against a
  real server (see [15-testing-and-validation.md](15-testing-and-validation.md)).
- **Engineering rigor a buyer can verify.** The codebase carries a
  passing automated test suite, zero static-type-checking errors, and a
  zero-finding static-analysis gate — see
  [15-testing-and-validation.md](15-testing-and-validation.md) for exact,
  reproducible figures.

## What This Delivery Includes, and What It Does Not

The Platform is delivered as a complete, tested software platform. It does
**not** include physical radar/camera hardware, a live connection to any
government system, a production-grade Hardware Security Module (HSM),
or a completed national deployment. See
[20. Commercial Deployment Model](20-commercial-deployment-model.md) and
[17. Customer Integration Responsibilities](17-customer-integration-responsibilities.md)
for the precise division of responsibility between the platform and the
deploying organization.

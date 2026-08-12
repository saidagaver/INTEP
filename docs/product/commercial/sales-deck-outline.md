# Sales Deck Outline

A slide-by-slide outline for a first customer/partner meeting.
Designed for 12–15 slides, 20 minutes of content plus discussion. Pull
supporting detail from the linked documents rather than duplicating it
on the slide.

1. **Title** — Intelligent National Traffic Enforcement Platform:
   evidence that holds up, devices that don't lock you in, AI you can
   govern.
2. **The Problem** — three compounding failures: vendor lock-in at
   integration, weak evidentiary integrity, ungoverned AI adoption.
   Source: [Executive Summary](../02-executive-summary.md).
3. **Who This Is For** — traffic authorities, ITS integrators,
   enforcement hardware vendors, violation-processing operators. Tailor
   this slide to the specific audience in the room using
   [Buyer Analysis](../due-diligence/03-buyer-analysis.md).
4. **What It Does — Device Integration** — Canonical Data Model +
   adapter pattern; live-demo a new device type being onboarded if
   possible. Source: [Key Capabilities](../03-key-capabilities.md).
5. **What It Does — Evidence Integrity** — signing, key rotation, hash
   chain, DB-immutable audit log; show the tamper-rejection demo.
   Source: [Evidence and Cryptographic Integrity](../07-evidence-and-cryptographic-integrity.md).
6. **What It Does — AI Governance** — structural human-in-the-loop,
   four-eyes for critical events, maker/checker model approval.
   Source: [Key Capabilities](../03-key-capabilities.md) §AI/CV.
7. **What It Does — Access Governance** — RBAC + ABAC + JIT +
   break-glass + access certification. Source:
   [Identity and Access Management](../06-identity-and-access-management.md).
8. **Proof, Not Promises** — 347 tests, 0 mypy errors, 0 ruff findings,
   real PostgreSQL validation; invite the technical evaluator in the
   room to run it themselves. Source:
   [Testing and Validation](../15-testing-and-validation.md).
9. **What We Don't Claim** — one slide, stated plainly: no bundled AI
   model, no HSM yet, no reference deployment yet, no compliance
   certification yet. This slide is a trust-building asset, not a
   weakness to hide — say so explicitly. Source:
   [Known Limitations](../19-known-limitations.md).
10. **How It's Different** — comparison against incumbent suites,
    ANPR/video platforms, and integrator back-offices. Source:
    [Competitive Analysis](competitive-analysis.md).
11. **Deployment Model** — SQLite for evaluation, PostgreSQL +
    Kubernetes for production; what we deliver vs. what the customer
    provides. Source: [Commercial Deployment Model](../20-commercial-deployment-model.md).
12. **Licensing Options** — component license, full-platform license,
    OEM, SDK. Source: [Pricing and Licensing Guide](pricing-and-licensing-guide.md).
13. **Engagement Path** — evaluate (local demo, today) → scope →
    pilot → deploy → support. Source:
    [Commercial Deployment Model](../20-commercial-deployment-model.md) §Typical Engagement Phases.
14. **Ask** — the specific next step for this audience: a technical
    evaluation session, a pilot scoping call, or an OEM/component
    licensing conversation — pick one per meeting, don't ask for all
    three at once.
15. **Contact / Next Steps**.

**Presenter notes:** lead with the problem, not the feature list — this
audience (ITS/public-safety technical buyers) is skeptical of vendor
claims by professional habit; the fastest way to earn attention is
slide 9 (what we don't claim) landing as credible, specific, and
early, not buried at the end.

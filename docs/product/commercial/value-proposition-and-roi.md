# Value Proposition and ROI Analysis

## Value Proposition by Buyer Role

| Role | What They Care About | What This Platform Delivers |
|---|---|---|
| Traffic Authority CTO/CIO | Vendor independence, reduced integration cost over a multi-year hardware lifecycle | Canonical Data Model + adapter pattern removes single-vendor lock-in; a new device vendor is an isolated adapter, not a rebuild. |
| Chief Legal Counsel / Prosecutor's Office | Evidence surviving legal challenge | Cryptographic signing with key rotation, hash-chained and DB-immutable audit log, full chain-of-custody tracking. |
| Compliance / Regulatory Affairs | Demonstrable human oversight of AI-assisted decisions (EU AI Act and equivalent frameworks) | Structural (not UI-only) human-in-the-loop policy; four-eyes approval for critical events; auditable AI model lifecycle with maker/checker separation. |
| CISO / Security Lead | Least-privilege access, auditability, secret hygiene | RBAC with CI-enforced coverage; ABAC context rules; fail-fast production secret validation; refresh-token theft detection. |
| Procurement / Finance | Total cost of ownership vs. building or buying incumbent suites | Component-priced entry point (see [Pricing and Licensing Guide](pricing-and-licensing-guide.md)) well below a full incumbent-suite replacement; avoids the sunk cost of building an integration/evidence layer in-house. |

## Cost-of-the-Problem, Absent This Platform

These are illustrative, order-of-magnitude figures for ROI framing —
not measured customer data (none exists yet; see
[Known Limitations](../19-known-limitations.md)) — and should be
replaced with a specific prospect's own figures in any real proposal.

- **Custom per-vendor integration cost:** a bespoke integration project
  for a single new device vendor, built ad hoc rather than against a
  reusable adapter interface, is commonly a multi-month systems-
  integration engagement (illustratively, $80,000–$250,000 in
  integrator fees) each time a new device line is introduced.
- **Cost of a successfully challenged citation.** A single
  successfully challenged enforcement action, at volume, can cost far
  more in reputational and legal-process terms than the marginal cost
  of stronger evidentiary tooling — this is the core argument for
  investing in verifiable-by-design evidence integrity rather than
  discovering a weakness during litigation.
- **Regulatory exposure from ungoverned AI.** As AI-oversight
  obligations become enforceable (e.g., under the EU AI Act's
  high-risk-system provisions), retrofitting structural human-review
  controls into an existing system after a regulator flags a gap is
  materially more expensive and reputationally costly than building
  it in from the start.

## Illustrative ROI Framing

| Investment | Illustrative Avoided/Reduced Cost | Payback Logic |
|---|---|---|
| Device Integration Hub license (~$40K–$120K/yr) | One avoided bespoke integration project (~$80K–$250K) pays for multiple years of licensing | Reusable adapter interface amortizes integration cost across every future device vendor, not just the first. |
| Evidence Integrity Engine license (~$60K–$200K/yr) | Reduced legal/reputational exposure from a weaker evidentiary chain; avoided cost of building equivalent cryptographic tooling in-house | A single avoided successful evidentiary challenge, or avoided in-house build cost, plausibly exceeds several years of licensing. |
| AI/CV Governance Workflow license (~$50K–$150K/yr) | Reduced regulatory-compliance retrofit risk as AI-oversight obligations become enforceable | Building this control structurally now is cheaper than retrofitting it under regulatory pressure later. |

**Honest caveat:** these figures are directional, not measured. A
credible ROI conversation with a specific buyer should be built from
that buyer's actual integration-project costs, litigation/appeal
history, and compliance-program budget — not from this document's
illustrative ranges. Present this framing as a starting structure for
that conversation, not as a substantiated claim.

## Why "Buy" Beats "Build" Here Specifically

Building a comparable evidence-integrity and AI-governance layer
in-house requires cryptography, security, and compliance expertise
that most ITS organizations do not carry as a core competency — and
getting it subtly wrong (a checksum instead of asymmetric signing, a
UI-only review step instead of an enforced backend rule) is the kind
of mistake that only becomes visible during a legal challenge or a
regulatory audit, when it is most expensive to fix. This is precisely
the kind of narrow, hard-to-get-right, unglamorous middleware that
favors buying a purpose-built component over building an
approximation internally.

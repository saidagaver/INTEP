# 4. Product Portfolio — Standalone Products Hidden Inside This Repository

Selling "the whole national traffic enforcement platform" to a single
buyer is the slowest, highest-friction path to revenue: it requires a
buyer with a full-platform-shaped need, a long procurement cycle, and
enough trust to bet an entire program on a pre-commercial vendor. This
repository contains at least six genuinely independent products, each
sellable on its own, faster, to a wider set of buyers than the full
platform alone. "Independent" here means: has its own code boundary,
solves a problem that exists outside traffic enforcement specifically,
and could be extracted and packaged without dragging in unrelated
modules.

Ranked by commercial potential (near-term revenue probability ×
addressable-market breadth), most to least attractive.

---

## 1. Device Integration Hub (Canonical Data Model + Adapter Framework)

- **Description:** A vendor-neutral ingestion layer that normalizes
  heterogeneous radar/camera/sensor payloads into one internal
  representation, via an explicit adapter pattern
  (`integrations/canonical_models.py`, `integrations/device_adapter.py`,
  `integrations/external_system_adapter.py`, `integrations/integration_hub.py`),
  with retry logic and a dead-letter queue for outbound calls.
- **Target customer:** Any traffic authority, tolling operator, or
  systems integrator running (or planning to run) a multi-vendor
  device fleet — which is nearly all of them, since no city buys all
  its radar/camera hardware from one vendor over a 10+ year period.
- **Market need:** Real and underserved — "our new camera vendor's data
  doesn't fit our old backend" is one of the most common, expensive
  integration problems in ITS deployments, usually solved with
  one-off custom code per project.
- **Competitors:** No dedicated commercial product occupies this exact
  niche; it is usually built ad hoc by systems integrators
  project-by-project, or absorbed as a proprietary feature inside a
  single vendor's closed platform (Jenoptik, Vitronic, etc.), which
  only unifies that vendor's own devices.
- **Commercial value:** High — broadest applicability of any module in
  this repository, and the easiest to demo convincingly in a short
  sales cycle (bring one new device type live against it).
- **Estimated development remaining:** Low — mostly packaging,
  additional example adapters, and a standalone SDK distribution; the
  core pattern is implemented and tested today.
- **Estimated standalone price:** $40K–$120K/year per deployment
  (mid-market ITS integrator), or $150K+/year for a national-scale
  program with many device types.
- **OEM licensing potential:** High — a natural OEM component for any
  camera/radar hardware vendor that lacks a modern multi-vendor
  ingestion story.
- **SDK potential:** High — this is the module most naturally shaped
  as a developer-facing SDK/library rather than a full platform.
- **Enterprise licensing potential:** High.
- **Subscription potential:** Moderate (more naturally a licensed
  component than a hosted subscription, given it typically runs at the
  network edge close to devices).
- **Priority:** 1 (highest).
- **Revenue potential:** High, fastest path to first dollar.

---

## 2. Evidence Integrity & Chain-of-Custody Engine

- **Description:** RSA-PSS/SHA-256 evidence signing with real key
  rotation (`security/kms_adapter.py`), a hash-chained and
  database-trigger-immutable audit log (`repositories/audit_repository.py`,
  `migrations/0003_security_hardening.sql`), and full chain-of-custody
  tracking (`services/evidence_service.py`).
- **Target customer:** Not limited to traffic — any organization
  producing digital evidence that must survive legal or regulatory
  challenge: body-worn camera vendors, digital forensics platforms,
  public-safety record-management systems, tolling operators,
  regulatory-compliance archiving.
- **Market need:** Real and durable — evidentiary integrity is a
  standing legal requirement, not a trend, and most vendors in this
  space bolt on weaker protections (simple checksums, unsigned
  timestamps) rather than asymmetric signing with rotation and an
  independently verifiable hash chain.
- **Competitors:** General-purpose digital-evidence-management
  platforms (e.g., evidence.com-style products) exist but are usually
  built for a specific vertical (policing case management) rather than
  offered as an embeddable integrity layer; this module's value is
  specifically its narrow, embeddable, backend-agnostic scope.
- **Commercial value:** High — the strongest differentiation and the
  hardest for a competitor to casually replicate well (cryptographic
  correctness is easy to get subtly wrong).
- **Estimated development remaining:** Moderate — production
  readiness for a security-conscious buyer requires HSM/KMS
  integration (currently in-process key custody, honestly disclosed)
  before this can be sold into the highest-trust deployments.
- **Estimated standalone price:** $60K–$200K/year as a licensed
  component; a fully HSM-integrated, certified version could command
  $250K+/year in regulated markets.
- **OEM licensing potential:** High.
- **SDK potential:** Moderate — more naturally a backend service/library
  than a pure client SDK, given its dependency on a signing-key
  custody model.
- **Enterprise licensing potential:** High.
- **Subscription potential:** Moderate-High if offered as a managed
  signing/verification service.
- **Priority:** 2.
- **Revenue potential:** High, but slower to close than #1 due to the
  security-diligence cycle involved in any evidentiary-trust purchase.

---

## 3. AI/CV Human-Review & Governance Workflow

- **Description:** A structural (not just procedural) human-in-the-loop
  policy: AI/CV detections never become legal violations without
  operator review; critical event types require independent
  four-eyes supervisor approval; AI models go through a registered →
  tested → evaluated → approved lifecycle with mandatory maker/checker
  separation (`services/human_review_service.py`,
  `services/ai_model_service.py`, `services/ai_drift_service.py`).
- **Target customer:** Any organization deploying AI/computer-vision
  for consequential automated decisions in a regulated context —
  traffic enforcement, insurance-claim automation, benefits
  eligibility, content moderation with legal consequence — anywhere
  "AI suggests, human decides, and that decision is auditable" is
  becoming a compliance requirement rather than a design choice.
- **Market need:** Growing fast and regulator-driven: the EU AI Act's
  high-risk-system obligations (human oversight, logging, traceability)
  create direct, dated commercial pressure for exactly this kind of
  governance middleware, in traffic enforcement and adjacent regulated
  AI use cases.
- **Competitors:** General "AI governance platform" vendors (e.g.,
  model-risk-management tools) exist but typically govern *model
  deployment lifecycle*, not this workflow's specific
  detection-to-legal-outcome human-review structure; this module's
  value is in being purpose-built for the "AI detects, human decides,
  it becomes a legal/consequential record" pattern specifically.
- **Commercial value:** Moderate-High, and rising with regulatory
  timelines.
- **Estimated development remaining:** Moderate — generalizing beyond
  traffic-specific event types (seatbelt, lane discipline, etc.) into
  a domain-agnostic "human-review-before-consequential-action" library
  is real work, though the core pattern already generalizes cleanly.
- **Estimated standalone price:** $50K–$150K/year as a licensed
  compliance component.
- **OEM licensing potential:** Moderate-High.
- **SDK potential:** Moderate.
- **Enterprise licensing potential:** High, specifically to compliance
  and legal buyers, not just engineering.
- **Subscription potential:** Moderate.
- **Priority:** 3.
- **Revenue potential:** Moderate-High, with a genuine regulatory
  tailwind that the other modules lack.

---

## 4. Identity & Access Governance Module (RBAC + ABAC + JIT + Break-Glass + Access Certification)

- **Description:** A layered authorization model — declarative RBAC
  with an automated CI gate that fails the build if a privileged
  method lacks a permission check (`tests/security/test_authorization_coverage.py`),
  an ABAC policy-evaluation engine (`security/abac.py`), just-in-time
  temporary access grants, break-glass emergency access with mandatory
  post-hoc review, and periodic access-certification campaigns
  (`services/iag_service.py`).
- **Target customer:** Any regulated, multi-agency, or critical-
  infrastructure organization needing fine-grained, auditable access
  governance — not traffic-specific at all.
- **Market need:** Real, but this is the most crowded market of any
  module here — Okta, SailPoint, Saviynt, and others already own
  enterprise IAM/identity-governance mindshare, with far deeper
  feature sets (SSO federation, HR-system integration, lifecycle
  automation at scale).
- **Competitors:** The established IAM/IGA vendors above, plus every
  cloud provider's native IAM offering.
- **Commercial value:** Moderate — genuinely well-built (the automated
  RBAC-coverage CI gate is a specific, defensible differentiator most
  competitors don't have), but differentiation against entrenched IAM
  incumbents is hard without a narrower wedge (e.g., positioning
  specifically for public-safety/critical-infrastructure access
  governance rather than general enterprise IAM).
- **Estimated development remaining:** Moderate-High to be
  competitive as a standalone product (external IdP federation is
  currently a documented gap, not implemented — see
  `docs/product/06-identity-and-access-management.md`).
- **Estimated standalone price:** $30K–$100K/year, priced below
  incumbent IAM platforms to reflect a narrower, vertical-specific
  feature set.
- **OEM licensing potential:** Moderate.
- **SDK potential:** Moderate.
- **Enterprise licensing potential:** Moderate.
- **Subscription potential:** Moderate.
- **Priority:** 4.
- **Revenue potential:** Moderate, best pursued as a feature of the
  bundled platform or the Evidence Integrity module rather than sold
  standalone against IAM incumbents.

---

## 5. Traffic Violation Rules & Fine Calculation Engine

- **Description:** Instant- and multi-segment average-speed violation
  detection, road-closure-aware route recalculation, single-fine
  selection logic, and externally configurable, versioned law/fine
  data with full amendment audit history (`services/fine_service.py`,
  `services/law_service.py`, `services/route_service.py`).
- **Target customer:** ITS/tolling vendors that currently hard-code
  jurisdiction-specific fine logic per contract instead of
  externalizing it.
- **Market need:** Real but narrow — most established enforcement
  vendors (Jenoptik, Vitronic, Kapsch, etc.) already have their own
  fine-calculation logic embedded in mature back-office systems; this
  is the module least likely to displace an incumbent's existing,
  working (if less elegant) implementation, since fine calculation is
  revenue-critical and vendors are risk-averse about replacing it.
- **Competitors:** Each incumbent ITS vendor's own in-house logic;
  no dedicated third-party "fine calculation engine" product category
  exists to compete against directly, which is itself a signal the
  market has not organized around buying this as a standalone
  component.
- **Commercial value:** Moderate — high engineering quality, narrow
  buyer appetite to replace a working, revenue-critical system.
- **Estimated development remaining:** Low for the current
  jurisdiction model; moderate to add more country/jurisdiction
  profiles for broader applicability.
- **Estimated standalone price:** $30K–$90K/year.
- **OEM licensing potential:** Moderate.
- **SDK potential:** Low-Moderate.
- **Enterprise licensing potential:** Moderate.
- **Subscription potential:** Low.
- **Priority:** 5.
- **Revenue potential:** Low-Moderate — best positioned as a feature
  of the bundled platform for *new* deployments (where there is no
  incumbent fine-calculation system to displace) rather than sold as a
  replacement component to an existing vendor.

---

## 6. Full Bundled National Enforcement Platform

- **Description:** The complete, integrated product as delivered today
  — all modules above, plus the API layer, dual-database backend, and
  deployment tooling.
- **Target customer:** A national or regional traffic authority (or a
  systems integrator bidding on one) without an existing enforcement
  back-office, evaluating a build-vs-buy decision for a new program.
- **Market need:** Real for smaller/emerging programs; large
  established authorities already run incumbent systems and rarely
  do a full platform swap.
- **Competitors:** Every named company in the
  [Buyer Analysis](03-buyer-analysis.md) that has its own end-to-end
  platform (Jenoptik, Vitronic, Kapsch, Yunex, SWARCO, Q-Free,
  Conduent) is also a competitor here, not only a potential buyer —
  this is the module where "buyer" and "competitor" genuinely overlap,
  and it is the reason component/OEM licensing (products #1–#3 above)
  is a faster commercial path than whole-platform sales.
- **Commercial value:** High ceiling, low near-term probability — the
  full platform sale is the biggest single deal size but the slowest
  and least likely to close first.
- **Estimated development remaining:** Significant, specifically:
  compliance certifications, a completed CD pipeline, HSM/KMS
  integration, the Azerbaijani-string localization cleanup, and at
  least one reference deployment before this is credible as a
  turnkey national platform to a large buyer.
- **Estimated standalone price:** $250K–$1M+ per national/regional
  deployment (perpetual or annual enterprise license), highly
  dependent on population/device-fleet scale and support tier — see
  [Pricing and Licensing Guide](../commercial/pricing-and-licensing-guide.md).
- **OEM licensing potential:** Moderate (as a white-label base for a
  smaller integrator entering the market).
- **SDK potential:** Low (this is a platform, not a library).
- **Enterprise licensing potential:** High, once a reference
  deployment exists.
- **Subscription potential:** Moderate-High (SaaS/hosted delivery is
  architecturally supported today).
- **Priority:** 6 (lowest near-term priority, highest long-term ceiling).
- **Revenue potential:** High but slow — the right target for
  year-two-plus revenue, not first revenue.

---

## Ranked Summary

| Rank | Product | Time-to-First-Dollar | Addressable Market | Revenue Ceiling |
|---|---|---|---|---|
| 1 | Device Integration Hub | Fastest | Broadest | Moderate |
| 2 | Evidence Integrity Engine | Fast-Moderate | Broad (beyond traffic) | High |
| 3 | AI/CV Governance Workflow | Moderate | Broad, regulator-driven | Moderate-High |
| 4 | IAM/Access Governance Module | Slow | Broad but crowded | Moderate |
| 5 | Fine/Violation Rules Engine | Slow | Narrow | Low-Moderate |
| 6 | Full Bundled Platform | Slowest | Narrow (this vertical only) | Highest |

**Strategic implication:** sequence go-to-market around products #1–#3
first (fast, broad, differentiated), use them to fund and prove out the
sales motion, and treat the full-platform sale (#6) as the eventual,
larger deal that a proven component track record makes credible — not
as the first thing offered to a buyer. See
[Go-to-Market Strategy](../commercial/go-to-market-strategy.md).

# Intelligent National Traffic Enforcement Platform Licensing Documentation (Template)

**This document is not legal advice.** It is a structural template
describing the commercial and licensing dimensions typically relevant
to a software platform of this kind, so that a specific commercial
agreement can be negotiated and drafted by qualified legal counsel. It
does not state actual prices, does not specify a governing jurisdiction,
and creates no contractual obligation on its own. Every bracketed
`[...]` placeholder below must be completed by the actual contracting
parties and their counsel before this becomes a real agreement.

The base platform's copyright holder and default license posture are
established facts, not negotiated terms: copyright is held by **Abidin
Agaverdiyev** (2024–2026) under a **Proprietary / All Rights Reserved**
model — see the top-level [`LICENSE`](../../../LICENSE) file. The
remaining commercial structures below (pricing, deployment scope,
support tier, governing jurisdiction, etc.) are still to be negotiated.

`pyproject.toml` currently records this repository's license field as
"Proprietary — see docs/product/licensing/", pending the licensor's
selection of one or more of the commercial structures below for an
actual agreement.

## Possible Commercial Structures

These are not mutually exclusive; a real agreement may combine more than
one.

| Structure | Typical Shape |
|---|---|
| **Perpetual License** | A one-time fee grants the right to use a specific version (and typically its patches) indefinitely, without an ongoing subscription. |
| **Annual Enterprise License** | A recurring annual fee grants continued use, typically bundled with updates and a defined support tier. |
| **Subscription / SaaS** | The licensor (or an authorized operator) hosts the platform; the customer pays a recurring fee for access, without operating the infrastructure themselves. |
| **Source Code License** | Grants the customer a copy of the source code and defined rights to modify/maintain it themselves, distinct from a right to merely run the compiled/packaged software. |
| **Deployment License** | Scopes usage rights to a defined number of environments, instances, devices, or a defined deployment scale (e.g. "one production deployment, unlimited non-production environments"). |
| **Integration / Customization Services** | A separate services agreement (time-and-materials or fixed-fee) for adapting the platform to a customer's specific devices, government integrations, or country profile — distinct from the license to the base platform. |
| **Support / Maintenance Agreement** | A separate agreement defining response times, update delivery, and the scope of supported issues, typically tiered (e.g. Standard/Premium). |

## Rights and Terms to Be Defined in Any Real Agreement

Each of the following must be explicitly addressed — this template
intentionally does not pre-fill them, since they are negotiated terms,
not platform facts.

- **Ownership and copyright.** Who owns the base platform's copyright;
  whether customer-specific customizations are owned by the customer,
  the licensor, or jointly; treatment of any customer contributions
  merged back into the base platform.
- **License rights granted.** What the customer is permitted to do
  (run, access, integrate with) and any field-of-use restrictions (e.g.
  limited to traffic enforcement use, not resale as a competing
  product).
- **Deployment rights.** Number of permitted environments/instances/
  deployment sites, and whether deploying to a different cloud/
  datacenter counts as a new deployment.
- **Modification rights.** Whether and how the customer (or a
  third-party integrator on the customer's behalf) may modify the
  source code, and whether doing so affects support/warranty coverage.
- **Redistribution rights.** Whether the customer may sublicense,
  redistribute, or provide the platform (or access to it) to a third
  party (e.g. a sub-contracted enforcement agency).
- **Source code access.** Whether source access is included, escrowed
  (released only under defined trigger conditions, such as licensor
  insolvency), or not provided at all.
- **Customization ownership and rights.** Ownership and future-use
  rights over customer-specific work product (a new country profile, a
  device adapter, a government-integration connector) built under an
  Integration/Customization Services engagement.
- **Third-party dependencies.** The customer's obligations (if any)
  with respect to the platform's open-source dependencies (see
  `requirements.txt`/`requirements-dev.txt`) and their respective
  licenses, which are unaffected by and independent of the commercial
  terms above.
- **Support and maintenance scope.** Response-time commitments, defect-
  severity definitions, and what is/is not covered (e.g. customer-made
  modifications may be excluded from standard support).
- **Upgrade rights.** Whether the license includes future version
  upgrades, and under which structure (included in Annual Enterprise
  License; separately priced under a Perpetual License).
- **Termination.** Conditions under which either party may terminate,
  and the customer's rights (if any) to continue operating the software
  post-termination (relevant especially for a Perpetual or Source Code
  License).
- **Confidentiality.** Treatment of each party's confidential
  information exchanged during evaluation, customization, and support.
- **Warranty limitations.** What (if anything) is warranted about the
  software's fitness, and for how long — informed by the honest
  capability/limitation labeling in
  [`19-known-limitations.md`](../19-known-limitations.md), which any
  warranty language should be consistent with rather than contradict.
- **Liability limitations.** Caps and exclusions on each party's
  liability, particularly relevant given the platform's role in a
  legal-evidentiary process.

## Relationship to This Documentation Package

Any commercial agreement's technical representations (what the platform
does, what has been validated, what remains a customer responsibility)
should be drawn from and remain consistent with
[`docs/product/`](../README.md), particularly
[03-key-capabilities.md](../03-key-capabilities.md),
[15-testing-and-validation.md](../15-testing-and-validation.md), and
[19-known-limitations.md](../19-known-limitations.md) — this avoids a
contract making a technical claim that the engineering documentation
does not support.

## Next Step

The licensor is Abidin Agaverdiyev, under a Proprietary / All Rights
Reserved license model (see [`LICENSE`](../../../LICENSE)). The
remaining items — `[governing jurisdiction]`, `[pricing]`, and
`[specific structure selected]` — must still be filled in by the actual
contracting parties, in consultation with qualified legal counsel, before
this template is used as a real agreement.

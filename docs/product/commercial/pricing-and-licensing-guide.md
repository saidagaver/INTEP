# Pricing and Licensing Guide

This document provides indicative pricing to support sales
conversations and negotiation planning. **It is not a price list, a
quote, or a contractual offer.** Every figure is a recommended
starting range based on comparable component/technology-licensing
deals in the ITS and security-software space, informed by the
[due-diligence package](../due-diligence/README.md)'s assessment of
this platform's current commercial maturity. Actual pricing for any
specific deal depends on deployment scale, exclusivity, support tier,
and negotiated terms, and must be set by the platform's commercial
owner — see [`licensing/README.md`](../licensing/README.md) for the
legal-structure template these prices would be attached to.

## Why Component Pricing Leads This Guide

The [Product Portfolio](../due-diligence/04-product-portfolio.md)
analysis concluded that selling the full platform first is the
slowest path to revenue. This guide is structured the same way: **lead
with component/module pricing**, and treat the full-platform price as
the eventual larger deal a proven track record makes credible — not
the opening offer.

## Component / Module Licensing

| Product | One-Time License | Annual License | Notes |
|---|---|---|---|
| Device Integration Hub (Canonical Data Model + Adapters) | $50,000 – $150,000 | $40,000 – $120,000/yr | Priced by number of device types/integrations covered. |
| Evidence Integrity & Chain-of-Custody Engine | $100,000 – $300,000 | $60,000 – $200,000/yr | Higher end applies once HSM/KMS-integrated; see [Known Limitations](../19-known-limitations.md). |
| AI/CV Human-Review Governance Workflow | $60,000 – $180,000 | $50,000 – $150,000/yr | Positioned to compliance/legal buyers as much as engineering. |
| Identity & Access Governance Module | $30,000 – $80,000 | $30,000 – $100,000/yr | Priced below general-purpose IAM incumbents; positioned as a vertical complement, not a replacement. |
| Traffic Violation Rules / Fine Calculation Engine | $20,000 – $60,000 | $30,000 – $90,000/yr | Best suited to new deployments without an incumbent fine-calculation system. |

## Full-Platform Licensing

| Structure | Indicative Range | Typical Buyer |
|---|---|---|
| Perpetual License (single deployment) | $250,000 – $600,000 | A national/regional traffic authority or integrator standing up a new program. |
| Annual Enterprise License | $150,000 – $400,000/yr | Includes updates and a defined support tier (see below). |
| Deployment-Scoped License (per additional environment/region) | 30–50% of base license | For multi-region rollouts beyond the first deployment. |
| OEM License (single vertical, co-exclusive) | $200,000 – $600,000 one-time + royalty, or $150,000 – $400,000/yr | A hardware vendor licensing the platform (or a module) to differentiate their own product line. |
| SDK License (Device Integration Hub, per integrator org) | $10,000 – $40,000/yr | Lower-friction, broader-distribution motion for systems integrators. |

Figures assume the platform substantially as it stands today (see
[Final Due-Diligence Report](../due-diligence/05-final-due-diligence-report.md)
for the maturity basis). A completed HSM/KMS integration, an
independent penetration test, and/or a live reference deployment each
independently justify pricing toward the top of these ranges or above
them.

## Support and Maintenance

| Tier | Price | Response Time (indicative) | Scope |
|---|---|---|---|
| Standard | 18% of license fee/year | 2 business days | Bug fixes, security patches, minor version updates. |
| Premium | 22% of license fee/year | 4 business hours | Standard scope, plus named technical contact and quarterly review. |
| Custom / Government SLA | Negotiated | Negotiated | For deployments requiring specific incident-response or regulatory SLAs. |

## Professional Services / Consulting

| Engagement | Price |
|---|---|
| Time-and-materials consulting | $150 – $300/hour, scaled by seniority/specialization (security-integration work priced at the upper end) |
| Country-profile / jurisdiction addition (fixed scope) | $20,000 – $60,000 |
| Device-adapter development for a specific vendor's hardware (fixed scope) | $15,000 – $50,000 per device line |
| Full customer deployment engagement (fixed scope, includes infra setup + acceptance testing) | $50,000 – $200,000, scale-dependent |

## Recommended Licensing Structures by Buyer Type

| Buyer Profile | Recommended Structure |
|---|---|
| Hardware/camera/radar vendor (Jenoptik, Vitronic, Axis, etc.) | Module OEM license, co-exclusive within their product category |
| ITS systems integrator bidding on a government program (Kapsch, Yunex, SWARCO, Q-Free) | Module license as a bid sub-component, or a revenue-share tied to the prime contract |
| Violation-processing / BPO operator (Conduent-profile) | Evidence Integrity + AI Governance module license, or an IP-acquisition conversation for those modules specifically |
| National/regional traffic authority (direct) | Full-platform Annual Enterprise License, delivered through or alongside a systems-integrator partner |
| Smaller regional integrator entering the enforcement market | Full-platform OEM/white-label license |

## What Is Explicitly Not Priced Here

Jurisdiction-specific legal terms, liability caps, indemnification, and
governing law are negotiated contract terms, not pricing — see
[`licensing/README.md`](../licensing/README.md). This guide covers
commercial pricing structure only.

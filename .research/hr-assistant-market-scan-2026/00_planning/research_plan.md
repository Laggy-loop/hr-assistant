# Research Plan — HR Assistant Market Scan (Technical Comparison)

**Topic:** HR assistant / HR-software market for organizations with "invisible" workforce
(contract, field, flex staff) — features, pricing, positioning.
**Goal:** Technical comparison (criteria + side-by-side tables + trade-offs) to feed the
competition pitch for the Persian HR assistant (F1 cited policy Q&A + F2 own-baseline
early warning) and to locate the white space it targets.
**Depth:** Professional (Full mode: 5 research agents + synthesis + review + final report).
**Language:** English (Persian available on request).
**Focus:** capabilities adjacent to F1 (cited Q&A over versioned policy docs) and F2
(early warning vs own baseline, evidence-only alerts); fit for informal/contract workforce.
**Exclusions:** payroll/tax compliance minutiae, benefits-admin billing details, hardware /
access-control systems.

---

## 1. Research Architecture Overview

Five non-overlapping research agents survey, respectively, (1) global HR platforms built for
flexible/contract/field workforces, (2) conversational AI HR assistants (the F1-like space),
(3) people-analytics / early-warning products (the F2-like space), (4) pricing & go-to-market
models across those categories, and (5) the Iranian/regional software landscape plus the
transparency-and-monitoring regulatory context that shapes alert design. Each agent produces
a criteria-based comparison module with per-fact sources; the synthesis agent merges them
into a cross-category capability/pricing matrix and a white-space assessment; the review
agent audits source quality and balance; the final agent assembles the deliverable.

| No. | Agent | Responsible Domain | Output Directory |
|-----|-------|--------------------|------------------|
| 01 | GlobalHrisAgent | HRIS/staffing platforms for contract, field & flex workforce | 01_global_hris/ |
| 02 | AiAssistantAgent | Conversational AI HR assistants (policy Q&A, self-service) | 02_ai_assistants/ |
| 03 | PeopleAnalyticsAgent | Attrition/early-warning analytics & alerting products | 03_people_analytics/ |
| 04 | PricingGtmAgent | Pricing, packaging, business & go-to-market models | 04_pricing_gtm/ |
| 05 | IranMarketAgent | Iranian/regional HR software + employee-data transparency regulation | 05_iran_market_reg/ |
| S | SynthesisAgent | Cross-module comparison matrix, consensus/contradictions, white space | synthesis/ |
| R | ReviewAgent | Quality audit (sources, currency, balance) + score | review/ |

## 2. Directory Structure

```
.research/hr-assistant-market-scan-2026/
├── 00_planning/research_plan.md
├── 01_global_hris/research.md + sources.md
├── 02_ai_assistants/research.md + sources.md
├── 03_people_analytics/research.md + sources.md
├── 04_pricing_gtm/research.md + sources.md
├── 05_iran_market_reg/research.md + sources.md
├── synthesis/synthesis.md
├── review/review_report.md
└── final_report/full_report.md + executive_summary.md
```

## 3. Agent Definitions

### Agent 01: GlobalHrisAgent
| Field | Content |
|---|---|
| **Scope** | HR platforms explicitly serving contract, field, shift-based, or flex workers (EOR/contractor platforms like Deel/Remote/Oyster; scheduling & workforce mgmt like Quinyx/UKG/WorkForce Software; deskless-HR tools). Exclude pure payroll/tax compliance detail and AI-chat products (Agent 02's turf). |
| **Core Questions** | 1. Which vendors target deskless/informal workforce, and with what core features? 2. What do they do for policy/communication reach to non-desk staff (mobile, WhatsApp, kiosk)? 3. How do they handle contract-vs-permanent segmentation and permissions? 4. What integration surfaces do they expose (APIs, ERP/HRIS connectors)? 5. Where do they fall short for policy Q&A and wellbeing signals? |
| **Sources** | Vendor docs/pricing pages, G2/Gartner/Forrester analyses, HR-tech press (2023–2026), analyst reports. |
| **Output** | Markdown; 1,500–3,000 words; sections: Overview, Key Findings, Data & Evidence (comparison table), Summary. |
| **Path** | 01_global_hris/research.md (+ sources.md) |
| **Quality** | Every claim sourced with URL; data dated; opinions balanced (pro/con). |

### Agent 02: AiAssistantAgent
| Field | Content |
|---|---|
| **Scope** | Conversational AI HR assistants and employee-self-service chatbots (Leena AI, Espressive, Moveworks/ServiceNow, Workday AI, Ada, regional equivalents). Focus: policy Q&A, answer grounding/citations, document versioning, deflection metrics, guardrails. Exclude scheduling/HRIS suites and analytics (Agents 01/03). |
| **Core Questions** | 1. Which products do HR policy Q&A and how do they ground answers (RAG, citations, "I don't know" behavior)? 2. How do they manage policy-document versions/effective dates? 3. What integrations (HRIS, ERP) and languages (multilingual incl. RTL/Persian support) do they claim? 4. What measurable outcomes do they publish (deflection rate, MTTR) and how credible are they? 5. What guardrails/hallucination controls and pricing models do they use? |
| **Sources** | Vendor documentation & case studies, G2 reviews, analyst notes, conference talks, engineering blogs (2023–2026). |
| **Output** | Markdown; 1,500–3,000 words; same required sections + capability-comparison table. |
| **Path** | 02_ai_assistants/research.md (+ sources.md) |
| **Quality** | Distinguish vendor claims from verified/reviewed outcomes; cite both. |

### Agent 03: PeopleAnalyticsAgent
| Field | Content |
|---|---|
| **Scope** | People-analytics / workforce-risk products with attrition or burnout early warning (Visier, Charthop, Culture Amp, Lattice, Workday analytics, One Model, niche burnout tools). Focus: baseline methodology, explainability, alert transparency, manager UX. Exclude general HRIS features (Agent 01). |
| **Core Questions** | 1. How do products detect attrition/burnout risk — models, baselines (population vs person-level)? 2. How do they explain alerts to managers (drivers, evidence, confidence)? 3. What do they show employees vs managers (transparency models)? 4. What ethics/regulatory stances exist (EU AI Act, GDPR, EEOC concerns about monitoring)? 5. Which advertise person-level (self-baseline) comparison vs cohort comparison, and why? |
| **Sources** | Vendor method docs/whitepapers, academic & industry studies on attrition prediction, regulator guidance, critical press (2022–2026). |
| **Output** | Markdown; 1,500–3,000 words; same required sections + baseline/UX comparison table. |
| **Path** | 03_people_analytics/research.md (+ sources.md) |
| **Quality** | Present vendor claims alongside critical/academic perspectives. |

### Agent 04: PricingGtmAgent
| Field | Content |
|---|---|
| **Scope** | Pricing and go-to-market across the vendors surfaced by Agents 01–03: packaging, per-employee pricing bands, AI add-on pricing, free tiers, enterprise vs SMB motion. Does not re-research capabilities. |
| **Core Questions** | 1. What pricing units dominate (PEPM, per-active-user, flat) and typical ranges? 2. How is AI priced (included, add-on, usage)? 3. What free/startup tiers exist, and where is the SMB entry point? 4. How do vendors target deskless/informal-heavy orgs differently from knowledge-work orgs? 5. Which pricing gaps exist for small orgs with mixed formal/informal staff? |
| **Sources** | Public pricing pages, G2/Capterra pricing data, press coverage of funding/packaging changes (2024–2026). |
| **Output** | Markdown; 1,500–3,000 words; same required sections + pricing table. |
| **Path** | 04_pricing_gtm/research.md (+ sources.md) |
| **Quality** | Price points dated and sourced; note "custom pricing" where opaque. |

### Agent 05: IranMarketAgent
| Field | Content |
|---|---|
| **Scope** | Iranian/regional HR software (e.g., Hamkaran Systems/Rahkaran, Sepidar, local SaaS startups) and the regulatory/transparency context for employee-data monitoring (Iran labor context; GDPR/EU AI Act as reference standards). Honest handling of thinner sources. Excludes global vendors (Agents 01–03). |
| **Core Questions** | 1. What HR software dominates Iranian orgs, and what do their HR modules cover? 2. Do any offer conversational HR help or early-warning analytics? 3. How are contract/informal workers represented (or absent) in these systems? 4. What integration reality exists (web services, on-prem, ERP ties)? 5. What transparency/monitoring rules apply or are emerging (locally; GDPR/AI Act as benchmarks)? |
| **Sources** | Vendor sites & manuals, Iranian tech press, labor-law texts, EU AI Act/GDPR official texts. Note: search tooling is US-based — expect thinner coverage; mark confidence per source. |
| **Output** | Markdown; 1,500–3,000 words; same required sections + coverage-gap table. |
| **Path** | 05_iran_market_reg/research.md (+ sources.md) |
| **Quality** | Explicit confidence rating per source; flag unverifiable claims. |

## 4. Execution Order

```
Phase A (parallel): Agents 01–05 start simultaneously (background)
  → Phase B: SynthesisAgent (reads 5 research.md + sources.md)
  → Phase C: ReviewAgent (reads synthesis + modules, scores 1–10)
  → Phase D: FinalReportAgent (full_report.md + executive_summary.md)
```

## 5. Synthesis Agent Instructions

Top-level questions: (1) Which capabilities are table stakes vs differentiators for
invisible-workforce HR? (2) Does any product combine grounded policy Q&A with own-baseline
early warning — or is that combination white space? (3) What pricing models dominate and
where is the gap for small orgs with mixed formal/informal staff and Persian-language users?
(4) What transparency patterns exist in alerting (evidence vs verdict)? (5) What is the
competitive positioning case for the Persian HR assistant prototype? Deliver: merged
capability/pricing matrix, consensus vs contradictions per module pair, white-space verdict.

## 6. Review Agent Instructions

Checklist: claims sourced? · reasoning sound? · internal contradictions? · coverage gaps
(missing vendors/regulations)? · data currency (≥2023 where possible)? · single-viewpoint
bias (vendor marketing uncritically repeated)? · per-module source-confidence honesty?
Output: score (1–10) + itemized comments + improvement recommendations.

## 7. Execution Notes (environment-specific)

- All subagents run on this session's model — the skill's per-role model tiers
  (sonnet/opus) are not selectable here; the Review agent compensates with an elevated
  critical-checklist prompt. Honest deviation, no behavior change.
- Research workspace lives at `D:\indust\.research\` (outside the git tree; never committed).
- Web search is US-based; Agent 05 marks source confidence explicitly where Iranian
  sources are thin.

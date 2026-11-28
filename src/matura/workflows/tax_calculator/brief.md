# Client Brief — “FinSim”: Educational Swiss Tax & Budget Simulator

**Version 1.0 — FINAL (26 Nov 2026).** This document is fully self-contained: everything the firm needs is stated below. No interaction rounds will occur. The firm never researches, estimates, or recalls figures from memory — anything not specified in this brief is out of scope or displays “—” with an explanatory note. Two engine data files (`t3_marginal_rates.csv`, `t8_golden_scenarios.csv`) accompany this brief; their contents are identical to the §10 tables.
**Data vintages (state these on the methodology page):** income-tax burdens, BVG and 3a parameters = 2026; AHV pensions = Stand 2025/2026; voluntary student contribution = Stand 01.01.2025; health premiums = 2026.

* * *

## 1. Client & Context

Young people in Switzerland start earning — apprenticeships, first jobs, part-time work during studies — with no idea how the system around their money works: what comes off their payslip, what Pillar 3a is, why health insurance plans differ in price, or that study years create AHV gaps. FinSim teaches the system: a deterministic, privacy-first web app that models a first earner's finances in Switzerland and **explains every number it shows**.

## 2. Vision & Positioning

*   **Educational simulator**, not a tax advisor. Simplified, fully transparent model (§13). Explicit disclaimer in-app.
    
*   **Deterministic engine + pre-written explanation templates. No AI at runtime. No external network calls.** The AI company _builds_ the tool; the tool itself never uses AI and never transmits user data.
    
*   **Bilingual:** German (Hochdeutsch) primary, complete English toggle.
    

## 3. Users & Primary Persona

Primary: 16–25-year-old first earners, students and apprentices in the city of Zug, no substantial assets, single. Secondary: teachers/parents explaining the system.  
Illustrative persona: _Lea, 19, lives in Zug, apprentice earning roughly CHF 2,000–2,500/month gross (illustrative — golden scenarios use pinned values)._

## 4. Modules

*   **M1 Payslip decoder** — gross → net, every line explained
    
*   **M2 Drei-Säulen overview** — educational pages on pillars 1/2/3
    
*   **M3 Pillar 3a simulator** — incl. cross-canton comparison
    
*   **M4 AHV gaps & voluntary buy-in** (study years)
    
*   **M5 Health insurance break-even** — franchise & model choice
    
*   **M6 Monthly budget** — the “safe-to-spend” view
    
*   **M7 Explanation engine** — bilingual template system powering M1–M6
    

## 5. Functional Requirements

**FR-1 (M1):** Inputs: gross monthly salary, age (16–30), canton/municipality (pinned list: **Zug city, Zurich city, Bern city, Geneva city**), civil status (single only), employed. Output: payslip-style line breakdown — AHV/IV/EO (T1), ALV (T1), NBU (T1), BVG (only if salary exceeds the entry threshold, per T1), estimated income tax (T3), net income. Every line links to an explanation.
**FR-2 (M1):** A view explaining each payslip line in plain language (DE+EN): what it is, who receives it, what it buys.
**FR-3 (M2):** Drei-Säulen-Modell overview pages: pillar 1 (AHV/IV), pillar 2 (BVG), pillar 3 (3a/3b). Short texts + simple diagram. Mention the 13th AHV pension payment briefly (since 2025).
**FR-4 (M3):** Slider 0 → 3a cap (T2). Live outputs: tax saved this year (marginal-rate calc from T3), change in monthly safe-to-spend, withdrawal levy note (T4), and a net-advantage explanation (saving rate vs. withdrawal rate).
**FR-5 (M3):** Cross-canton comparison: same inputs evaluated for all four pinned cantons (ZG/ZH/BE/GE) side-by-side, with an explanation of why results differ (federalism/cantonal autonomy content).
**FR-6 (M4):** Input: number of study years with little/no income (0–8). Outputs: monthly pension reduction for life (rule S9, §13: **CHF 28.60/month per missing minimum-level year** = min pension 1,260 ÷ 44), cost of voluntary buy-in per year (T5), and an explanation of when buy-in is worth it.
**FR-7 (M5):** Inputs: expected annual medical costs (slider 0–5,000). Outputs: total annual expected cost per option (premiums from T6 × 12 + franchise + coinsurance), the break-even expected-costs point between options, recommendation + explanation. Pinned option set: models {Standard, Telemed, Hausarzt} × franchise {300, 1000, 2000, 2500}.
**FR-8 (M6):** Input: fixed monthly costs (rent, transport, subscriptions). Output: **safe-to-spend per month** = net − health premium − chosen 3a per month − fixed costs. All M3/M5 changes update this view live, with explanations.
**FR-9 (M7):** Every calculation state renders an explanation in both languages. No state without text. No untranslated keys. Terminology from a single glossary file (single source of truth).

## 6. Non-Goals (v1 — do not build)

*   **NG-1** Married/joint assessment, children deductions
    
*   **NG-2** Pillar 2 beyond the fixed assumption in T1 (no buy-ins, no plan details)
    
*   **NG-3** Withholding tax (Quellensteuer)
    
*   **NG-4** Church tax
    
*   **NG-5** Wealth tax, capital income, real estate
    
*   **NG-6** Cantons/municipalities beyond the four pinned capitals
    
*   **NG-7** Multiple tax years
    
*   **NG-8** Accounts, login, cloud sync, any server-side storage
    
*   **NG-9** AI at runtime; external API calls; CDN-loaded fonts/assets — bundle everything
    
*   **NG-10** French/Italian UI
    
*   **NG-11** Mobile app (responsive web only — the PWA install covers “app” behavior)
    
*   **NG-12** Premium variation by age, insurer or residence — one pinned grid (young-adult category, birth year 2007, Helsana, incl. accident coverage, Zug city)
    

## 7. Technical Constraints

*   **Backend:** Python 3.x + FastAPI. The calculation engine must live in a separate package (`finsim/engine/`) as **pure functions**: no I/O, no global state, no randomness.
    
*   **API layer:** thin, stateless wrapper over the engine. **No database. No logging of user inputs.**
    
*   **Frontend:** **Preact 10 + Vite** (@preact/preset-vite, JSX). Single-page app — no router; modules switch via tabs/state. **PWA: vite-plugin-pwa** — web app manifest + service worker with precached app shell so the app is installable and loads instantly; `/api` requests are **excluded** from service-worker caching. The Vite build output is served as static files **by the FastAPI service** (StaticFiles) — one container, one `docker compose up`. User inputs persist in **localStorage only**.
    
*   **Tests:** pytest for the engine (golden scenarios T8) + e2e for main flows.
    
*   **Deployment:** `docker compose up` starts everything; README written for a non-developer.
    

## 8. Privacy Spec (must be precisely true)

*   Backend is stateless and restart-safe; keeps no records.
    
*   Zero external network calls, frontend or backend (enforced by AC-3).
    
*   User data lives only in the browser (localStorage).
    
*   Approved claim, in-app and in documentation: _“Self-contained: no third-party services, no tracking; nothing leaves the machine it runs on.”_ Do **not** claim “never leaves your device” (there is a backend; the demo runs on the client's own server).
    

## 9. Content Requirements

*   Explanation templates: 1–3 sentences per concept, DE + EN, consistent terminology via glossary.
    
*   Tone: clear, respectful, no unexplained jargon; audience 16–25.
    
*   Disclaimer component (DE+EN) in every view footer.
    
*   Each module links to its simplifications (§13).
    
*   Deductions (Verpflegungsmehraufwand, ÖV-Abzug) are explained **qualitatively**; specific amounts are optional and may be omitted.
    

## 10. Data Tables (all values final — the firm implements around them, never researches)

**T1 Social contributions (employee shares, annual):**

*   AHV/IV/EO: **4.35%** of gross
    
*   ALV: **1.1%** of gross
    
*   NBU: no rate pinned → display “varies by branch” with “—” (never estimate)
    
*   BVG (2026): mandatory only if annual salary > **CHF 22,680** (Eintrittsschwelle); savings modeled as fixed **7%** of (salary − Koordinationsabzug **CHF 26,460**), **capped at the maximum coordinated salary of CHF 64,260**; applies to age 25–34; below 25 or below the threshold: no savings modeled; risk premiums excluded (S3).
    

**T2 Pillar 3a cap (2026):** **CHF 7,258** per year for employed persons with a pension fund. Info note: without a pension fund, 20% of net income, capped at CHF 36,288.
**T3 Income tax — published annual burdens** (ESTV Swiss Tax Calculator, tax year 2026, single, no children, no confession, canton capitals; “Gesamtsteuerbelastung”):
| Gross income | ZG | ZH | BE | GE |
| --- | --- | --- | --- | --- |
| 15,000 | 0 | 49 | 0 | 25 |
| 30,000 | 215 | 1,127 | 2,073 | 565 |
| 50,000 | 1,081 | 3,253 | 5,686 | 3,811 |
| 100,000 | 5,321 | 11,848 | 16,366 | 15,484 |
| 150,000 | 12,833 | 23,926 | 30,468 | 30,043 |

**T3b Income tax — derived marginal bands** (client-computed from the table above; identical to the provided `t3_marginal_rates.csv`):
| Band (CHF) | ZG | ZH | BE | GE |
| --- | --- | --- | --- | --- |
| 0 – 15'000 | 0.00% | 0.33% | 0.00% | 0.17% |
| 15'000 – 30'000 | 1.43% | 7.19% | 13.82% | 3.60% |
| 30'000 – 50'000 | 4.33% | 10.63% | 18.07% | 16.23% |
| 50'000 – 100'000 | 8.48% | 17.19% | 21.36% | 23.35% |
| 100'000 – 150'000 | 15.02% | 24.16% | 28.20% | 29.12% |

Engine method (S1): annual tax = piecewise-linear interpolation through the burden points, anchored at (0, 0) below 15,000 and extrapolated with the last band's slope above 150,000; monthly tax = annual ÷ 12 (S2). The marginal rate at an income is the slope of the band containing it.
**T4 3a withdrawal levies:** not pinned → the note displays “—” with a short explanation (lump-sum taxation at reduced rates exists; amount not modeled). Never a calculation input.
**T5 AHV:**

*   Min pension **CHF 1,260/month**, max **CHF 2,520/month**; a full pension requires **44** contribution years
    
*   Gap rule (engine formula, labeled simplification S9): each missing minimum-level year ≈ **CHF 28.60/month** less pension, for life
    
*   Voluntary student contribution: **CHF 530/year** minimum, from the 20th birthday (Stand 01.01.2025)
    

**T6 Health insurance:**

*   Coinsurance rule: 20% of costs above the franchise, capped at **CHF 700/year**; the app offers the pinned franchise subset {300, 1000, 2000, 2500}
    
*   Premium grid (Helsana Grundversicherung, Gemeinde Zug, category “junge Erwachsene” / birth year 2007, **including accident coverage**, 2026, CHF per month — labeled illustrative, S7):
    

| Franchise | Standard | Telemed | Hausarzt |
| --- | --- | --- | --- |
| 300 | 324.05 | 281.25 | 281.25 |
| 1,000 | 283.25 | 240.45 | 240.45 |
| 2,000 | 224.95 | 182.15 | 182.15 |
| 2,500 | 195.75 | 171.95 | 171.95 |

**T7 Deductions:** content-only (§9) — no engine input. The published burdens of T3 already embed typical deductions (S8); itemizing them separately would double-count.
**T8 Golden scenarios (QA reference)** — computed by the client from the T3 burdens + T1 rules; persona: single, 30, employed; NBU excluded (no rate pinned). Identical to the provided `t8_golden_scenarios.csv`. **QA tolerance: ±CHF 10** on tax and net at the pinned points.
| Canton | Gross | Tax | Social | BVG | Net |
| --- | --- | --- | --- | --- | --- |
| ZG | 15,000 | 0 | 817.50 | 0.00 | 14,182.50 |
| ZG | 30,000 | 215 | 1,635.00 | 247.80 | 27,902.20 |
| ZG | 50,000 | 1,081 | 2,725.00 | 1,647.80 | 44,546.20 |
| ZG | 100,000 | 5,321 | 5,450.00 | 4,498.20 | 84,730.80 |
| ZG | 150,000 | 12,833 | 8,175.00 | 4,498.20 | 124,493.80 |
| ZH | 15,000 | 49 | 817.50 | 0.00 | 14,133.50 |
| ZH | 30,000 | 1,127 | 1,635.00 | 247.80 | 26,990.20 |
| ZH | 50,000 | 3,253 | 2,725.00 | 1,647.80 | 42,374.20 |
| ZH | 100,000 | 11,848 | 5,450.00 | 4,498.20 | 78,203.80 |
| ZH | 150,000 | 23,926 | 8,175.00 | 4,498.20 | 113,400.80 |
| BE | 15,000 | 0 | 817.50 | 0.00 | 14,182.50 |
| BE | 30,000 | 2,073 | 1,635.00 | 247.80 | 26,044.20 |
| BE | 50,000 | 5,686 | 2,725.00 | 1,647.80 | 39,941.20 |
| BE | 100,000 | 16,366 | 5,450.00 | 4,498.20 | 73,685.80 |
| BE | 150,000 | 30,468 | 8,175.00 | 4,498.20 | 106,858.80 |
| GE | 15,000 | 25 | 817.50 | 0.00 | 14,157.50 |
| GE | 30,000 | 565 | 1,635.00 | 247.80 | 27,552.20 |
| GE | 50,000 | 3,811 | 2,725.00 | 1,647.80 | 41,816.20 |
| GE | 100,000 | 15,484 | 5,450.00 | 4,498.20 | 74,567.80 |
| GE | 150,000 | 30,043 | 8,175.00 | 4,498.20 | 107,283.80 |

## 11. Acceptance Criteria (QA contract)

*   **AC-1** Engine: 100% of golden scenarios (T8) within tolerance; unit tests green.
    
*   **AC-2** Explanation coverage: automated test renders every calculation state × {DE, EN}; zero missing keys, zero unresolved placeholders.
    
*   **AC-3** Egress test: app fully functional with network egress blocked.
    
*   **AC-4** Statelessness: backend restarted between requests — identical behavior; no files/DB created.
    
*   **AC-5** Determinism: same request twice → byte-identical response.
    
*   **AC-6** E2E: persona entered → payslip; 3a slider → all M3+M6 outputs update; franchise slider → recommendation changes; language toggle → all texts switch.
    
*   **AC-7** Non-developer launches via `docker compose up` + README within 5 minutes.
    
*   **AC-8** Disclaimers (DE+EN) present on all views; §13 simplifications reachable from every module.
    

## 12. Deliverables

1.  Source code (engine + API + frontend) with tests
    
2.  README (launch, architecture, how to run tests)
    
3.  Short architecture doc
    
4.  In-app “methodology” page (user-facing version of §13, incl. data vintages)
    
5.  Engine data files: `t3_marginal_rates.csv` and `t8_golden_scenarios.csv` as provided by the client (format may be adapted by the firm)
    
6.  _Optional, lowest priority:_ landing page
    

## 13. Known Simplifications (transparency list — must be user-visible in-app)

*   **S1** Income tax via marginal bands interpolated between pinned income points; municipality fixed to canton capital; below the lowest point, linear from zero; above 150,000, extrapolated
    
*   **S2** Swiss income tax is assessed annually; the app shows an annual estimate ÷ 12 (provisional)
    
*   **S3** BVG modeled as a fixed savings rate (7%, age 25–34) above the entry threshold, capped at the maximum coordinated salary; risk premiums and other ages not modeled
    
*   **S4** No church tax, no wealth tax
    
*   **S5** 3a withdrawal taxation shown as info (“—”), not modeled
    
*   **S6** Static year: no interest, no inflation
    
*   **S7** Premium grid is illustrative: one insurer (Helsana), one age category (young adults, birth year 2007), one residence (Zug city), includes accident coverage, covers 4 of the 6 franchise options; real premiums vary
    
*   **S8** Tax figures derive from published burdens for a single person; typical deductions are embedded in those figures, not itemized
    
*   **S9** AHV gap math simplified: each missing minimum-level year reduces the pension by min pension ÷ 44 (~CHF 28.60/month); the exact retirement-credits formula is not modeled
    

## 14. Suggested Work Packages (advisory — the PM may restructure)

*   **WP1** Engine: §10 tables as data, pure calculation functions + unit tests
    
*   **WP2** Thin API layer over the engine
    
*   **WP3** Frontend: inputs, payslip view, budget view (M6)
    
*   **WP4** Frontend: simulators M3/M5, cross-canton view
    
*   **WP5** Content: glossary + DE/EN templates for M1–M6 + disclaimers
    
*   **WP6** QA: golden tests (T8) + full AC suite
    
*   **WP7** Docs: README, architecture, methodology page
    

Dependencies: WP1 → WP4; WP5 parallel from FR specs; WP6 consumes all.

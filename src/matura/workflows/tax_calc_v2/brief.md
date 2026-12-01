# Product Specification — “FinSim”: Educational Swiss Tax, Social Security & Budget Simulator

## 1. Mission & Product Vision

Young adults in Switzerland entering the workforce—apprentices, university students working part-time, and recent graduates—frequently encounter their first payslips, tax bills, and insurance choices without understanding how the underlying systems work.

**FinSim** is an interactive, fully self-contained educational web application that models personal finances in Switzerland and **explains the exact mechanics behind every single figure it outputs**.

### Core Principles
* **Glass-Box Transparency:** Never output a "black box" number. Every deduction, tax bracket, pension projection, and break-even threshold must trace back to an inspectable formula, legal threshold, and plain-language explanation.
* **Authentic Swiss Modeling:** Model real Swiss tax, social insurance, pension, and health insurance mechanics accurately for the **2026 tax/insurance year** rather than relying on toy approximations.
* **Privacy by Architecture:** Zero user data leaves the host machine. No accounts, no tracking, no runtime third-party API calls, and no runtime generative AI.
* **Bilingual Parity:** Full, idiomatic support for **German (Hochdeutsch)** and **English**, driven by a single unified terminology glossary so domain terms remain consistent across UI, formulas, and explanations.

---

## 2. Target Audience & User Experience

* **Primary Users:** 16–30-year-olds in Switzerland (apprentices, students, entry-level employees) managing their first salaries and independent budgets.
* **Secondary Users:** Vocational school teachers (*Berufsschullehrer*), parents, and youth financial counselors demonstrating how Swiss social security and taxes interact.
* **UX Standard:**
  * Responsive, mobile-first progressive web app (PWA) capable of offline use once loaded.
  * Immediate feedback: adjusting any input (salary, canton, age, 3a contribution, health franchise, fixed expenses) updates all dependent modules and dynamic explanations in real time.
  * Progressive disclosure: show clean, approachable summaries up front, allowing users to drill down into exact marginal brackets, contribution splits, and legal formulas on demand.

---

## 3. Core Functional Capabilities (Product Scope)

The system must deliver a cohesive, interconnected suite of six functional domains unified by a dynamic explanation engine:

### 3.1 Payslip & Net Income Simulator (Gross → Net)
* **Inputs:** Gross income (toggleable between monthly and annual, plus 13th-month salary option), age, canton and municipality of residence, civil status (single / married), religious confession (none / Catholic / Protestant / Christian Catholic), and employment status (employed vs. self-employed).
* **Capabilities:**
  * Calculate exact employee and employer social security contributions (**AHV/IV/EO**, **ALV** including solidarity/ceiling rules, **NBU** with realistic branch defaults and custom override, and **KTG** toggle).
  * Calculate **BVG (Pillar 2)** deductions dynamically based on 2026 entry thresholds, coordination deduction, upper salary ceiling, and statutory age-graded savings rates (*Altersgutschriften*: 7%, 10%, 15%, 18%), plus an option to toggle custom pension fund plans (e.g., no coordination deduction for part-time workers).
  * Calculate **Direct Federal Tax** (*Direkte Bundessteuer*) plus **Cantonal, Municipal, and Church Taxes** using authentic 2026 progressive tax tariffs, standard statutory deductions (professional expenses, insurance premium deductions, social security deductions), and municipal tax multipliers (*Steuerfüsse*).
  * Render an interactive, line-by-line digital payslip where selecting any line reveals what it is, who receives it, employer vs. employee split, and what coverage/benefit it buys.

### 3.2 The Swiss Three-Pillar System (*Drei-Säulen-Modell*)
* **Capabilities:**
  * Interactive visual architecture explaining Pillar 1 (State — AHV/IV/EO), Pillar 2 (Occupational — BVG), and Pillar 3 (Private — 3a/3b).
  * Illustrate how each pillar is funded (pay-as-you-go vs. funded capital), its target replacement ratio, and how current rules (including the **13th AHV monthly pension payment**) affect long-term retirement income.

### 3.3 Pillar 3a Simulator & Cross-Canton Tax Arbitrage
* **Inputs:** Annual Pillar 3a contribution (from CHF 0 up to the statutory 2026 maximum for earners with or without a Pillar 2 fund), expected investment horizon, assumed annual return rate, and target withdrawal canton.
* **Capabilities:**
  * Calculate exact annual income tax savings by computing the delta between full tax liability with and without the 3a deduction (capturing true marginal bracket shifts rather than flat approximations).
  * Model long-term compound growth and estimate **capital withdrawal tax** (*Kapitalauszahlungssteuer*) at retirement across cantons so users see net lifetime tax arbitrage (tax saved at marginal rate vs. tax paid upon withdrawal).
  * Provide a **Cross-Canton Comparison** view evaluating the user's exact profile side-by-side across major Swiss economic centers (at minimum: **Zug, Zurich, Bern, Basel-Stadt, Lausanne, and Geneva**, expandable to all 26 cantons) to demonstrate Swiss tax federalism in action.

### 3.4 AHV Contribution Gaps & Student Buy-In Analyzer
* **Inputs:** Age, years of contribution gaps (e.g., unpaid study years after age 20, travel years), and average expected lifetime income.
* **Capabilities:**
  * Model how the 44-year full contribution requirement and average indexed annual income (*massgebendes durchschnittliches Jahreseinkommen*) determine AHV pension entitlement.
  * Quantify the permanent monthly and lifetime pension reduction caused by contribution gaps.
  * Calculate the cost and ROI of paying the statutory minimum student contribution (*Mindestbeitrag*) or back-paying missed years within the 5-year statutory grace period.

### 3.5 Health Insurance (KVG) Optimizer & Break-Even Calculator
* **Inputs:** Canton/municipality (premium region), age group (youth 19–25 vs. adult 26+), accident coverage toggle (included vs. excluded via employer NBU), and expected annual healthcare costs (interactive slider from CHF 0 to CHF 10,000+).
* **Capabilities:**
  * Compare all statutory **Franchise** tiers (**CHF 300, 500, 1,000, 1,500, 2,000, 2,500**) alongside insurance models (**Standard, Hausarzt, Telemed, HMO**) using real 2026 Swiss premium data (e.g., BAG Priminfo dataset).
  * Accurately compute total annual out-of-pocket cost: `(12 × Monthly Premium) + Deductible (Franchise) + 10% Coinsurance (Selbstbehalt, capped at CHF 700/year for adults / CHF 350 for children)`.
  * Visualize cost curves across all franchise options, highlight the exact mathematical **break-even healthcare spending thresholds**, and recommend the optimal financial choice based on the user's expected medical usage and risk tolerance.

### 3.6 Integrated Monthly Budget ("Safe-to-Spend")
* **Inputs:** Fixed monthly living expenses (rent, utilities, public transit/GA/Halbtax, mobile/internet, food, subscriptions, debt/leasing) and savings goals.
* **Capabilities:**
  * Dynamically aggregate net monthly salary (from 3.1), chosen Pillar 3a monthly allocation (from 3.3), and chosen health insurance premium + amortized expected out-of-pocket medical reserve (from 3.5).
  * Compute **True Monthly Safe-to-Spend** income and annual savings rate, accompanied by cash-flow visualizations (e.g., Sankey or waterfall breakdown from Gross Salary down to Discretionary Cash).

### 3.7 Contextual Explanation & Methodology Engine
* **Capabilities:**
  * Every calculation state, edge case (e.g., earning below the BVG threshold, hitting the ALV ceiling, or triggering a tax bracket jump), and chart must dynamically generate tailored, jargon-free explanations in both **German** and **English**.
  * Include an integrated **Methodology & Data Sources** view documenting all 2026 statutory parameters, tax formulas, data vintages, and legal disclaimers (clarifying educational status vs. binding tax assessment).

---

## 4. Technical & Architectural Invariants

The multi-agent engineering team has full autonomy over language, framework, and architecture choices, provided the final system satisfies these non-negotiable invariants:

1. **Pure, Deterministic Calculation Core:**
   * All financial, tax, and insurance logic must be isolated in a pure, deterministic domain engine with zero I/O, zero side effects, and zero randomness.
   * Identical inputs must always produce byte-identical outputs.
2. **Offline-First & Zero Runtime Egress:**
   * All datasets (2026 tax tariffs, municipal multipliers, BSV social insurance rates, BAG Priminfo health premiums), fonts, icons, and assets must be bundled into the build.
   * The application must function 100% identically when all external network access (egress) is blocked.
3. **Stateless Execution & Local-Only Persistence:**
   * Any backend service must be strictly stateless—no database, no session storage, and zero logging of user financial inputs.
   * User scenarios and preferences persist solely in browser storage (`localStorage` / `IndexedDB`) with JSON export/import so users can save or share scenarios locally.
4. **Automated Verification & Golden Test Suite:**
   * The codebase must include comprehensive unit and property-based tests validating the calculation engine against official 2026 ESTV tax calculator outputs, BSV social insurance tables, and BAG premium figures.
   * End-to-end automated tests must verify every module, language toggle, offline PWA behavior, and network-egress isolation.
5. **Single-Command Deployment:**
   * The entire application must build and run locally via a single standard command (e.g., `docker compose up`) with clear setup and verification documentation for non-developers.

---

## 5. Quality & Acceptance Criteria

The product is complete only when all of the following conditions pass automated and manual verification:

* **AC-1 (Calculation Accuracy):** Tax, social security, BVG, and health insurance calculations match official 2026 Swiss statutory rules and benchmark scenarios within rounding tolerance (±CHF 1).
* **AC-2 (Zero Dead Ends / Complete Localization):** Automated state-space testing confirms that every module, edge case, and UI state renders complete, grammatically sound explanations in both German and English with zero missing translation keys or raw template tokens.
* **AC-3 (Air-Gapped Operation):** Running the application in a container with external network egress disabled passes the full end-to-end user test suite without console errors or missing assets.
* **AC-4 (Statelessness & Privacy):** Restarting the server mid-session leaves user state unaffected (stored client-side), and server logs contain zero user financial parameters.
* **AC-5 (Cross-Module Reactivity):** Modifying salary, canton, Pillar 3a contribution, or health insurance franchise immediately updates all downstream figures, charts, break-even markers, and monthly safe-to-spend numbers.
* **AC-6 (Turnkey Launch):** A non-technical user can clone the repository, execute the documented launch command, and access the running application in under 5 minutes.
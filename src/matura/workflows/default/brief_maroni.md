# Client Brief — "Maroni-Preisindex" (working title)

**How to read this brief:** it states *what* the product must do and what
"good" looks like — not *how* to build it. Stack, data model, algorithms,
visual design, and wording are the team's call. One-shot engagement; no
interaction rounds.

## 1. The goal, in one sentence
A deadpan-serious, playful price index for Swiss roasted-chestnut (Maroni)
stands: anyone can log where they bought Maroni and what they paid, and the
site shows where Maroni are cheapest right now — plus a wry, official-
sounding "report" of the market.

## 2. Tone
The joke is gravity: report on a trivial thing with the seriousness of a
federal statistics office. Deadpan, precise, faintly bureaucratic, gently
self-aware — never mean, never cringe. A Swiss adult should crack a smile on
first visit. UI language: German (Hochdeutsch).

## 3. Requirements (what the product must do)
- **Log a sighting.** Anyone can submit: price (per portion *or* per 100 g —
  the submitter chooses), location (with an "autocomplete my location" action
  that fills in the browser's geolocation, only with the user's consent), and
  an optional comment up to 2,000 characters.
- **Store & merge.** Every sighting is saved with its location, date, and
  price. Sightings within ~50 m of each other count as the same location/stand.
- **Leaderboard.** Shows the currently cheapest locations; filterable by
  "closest to me."
- **Report.** A humorous written summary of the data, exportable, and not
  re-generated on every page view — it refreshes only when the data changes.
- **Honesty about units.** Prices per portion and per 100 g aren't directly
  comparable; wherever the site ranks or compares prices, it makes the unit
  explicit.
- **"Current" means recent.** Leaderboard and report reflect what a buyer
  pays today — driven by recent sightings, not lifetime averages.

## 4. What "good" looks like
- Works smoothly on a phone (sightings are logged on the street).
- Looks polished and intentional, not like a template.
- The humor lands — funny, not cringe.
- Fast and snappy.
- Self-contained: runs on a single machine we control; no third-party
  tracking, analytics, or paid external services.

## 5. Privacy & responsibility
Sightings contain location and free text — treat them as personal data: store
only what's needed, state transparently in-app what's kept, and never share
it with third parties.

## 6. Out of scope (do not build)
No accounts or login. No moderation or admin dashboard. No payments, ads, or
commercial features. No mobile app (a responsive website is enough). No other
products (Maroni only). No social features, profiles, or followers. No
historical analytics beyond what the report needs.

## 7. Acceptance — what the client will try
- Log a sighting with autofilled location → it appears; a second sighting
  ~50 m away merges into the same pin.
- Leaderboard lists cheapest locations first; "closest to me" works.
- The report is funny, exportable, and reloading the page does not regenerate
  it (until a new sighting arrives).
- Everything is usable on a phone, no horizontal scrolling or zooming.
- It launches with one command, and a README explains how to run it.

## 8. Deliverables
- The working website (self-contained).
- A short README (what it is, how to run it).
- Anything further that serves the goals is welcome but not required.

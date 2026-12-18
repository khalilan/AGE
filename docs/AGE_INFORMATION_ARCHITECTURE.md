# AGE — Information Architecture & UX Blueprint

## Product goals
- Preserve the 35-symbol Iranian portfolio and all ownership/cost-basis values.
- Keep market quotes, portfolio records, analysis notes, and data-quality evidence visibly distinct.
- Treat gold and inflation hedging as a monitoring objective; alerts are not automatic trade instructions.
- Support Persian RTL, Vazirmatn, English numerals, OpenMono for financial figures, and responsive desktop/mobile layouts.
- Keep ROSHA and TSETMC evidence separate. A comparison does not declare either provider ground truth.

## Primary navigation
1. Overview — portfolio value, gold weight, concentration, performance, recent alerts.
2. Iran market — 35-symbol table, filters, symbol detail.
3. Global markets — crypto, tokenized assets, international equities, holdings and transaction history.
4. Gold center — Ayar, NAV, market price, premium/discount, gold and FX context.
5. Data quality — provider status, per-symbol quality, source comparison, missing values, audit history.
6. Reports — weekly/monthly/quarterly snapshots and period comparisons.
7. Alerts — market, portfolio, and data-quality alerts with separate severity labels.
8. Settings — source selection, display, assets, backup/restore, security.

## Symbol detail page
- Header: symbol, issuer/name, market, active/suspended state.
- Quote strip: source, timestamp, freshness, official close and last trade as distinct fields.
- Portfolio position: units, average cost, cost basis, current value, unrealized P/L.
- Charts: price/volume and selectable time range.
- Analysis: fundamental, technical, event notes, analyst notes.
- Data quality: ROSHA status, TSETMC comparison status, last audit, issue count, exact dates/fields.
- Actions: edit analysis only; no automatic portfolio trade or source correction.

## Data quality page
- Coverage summary and last audit time.
- Provider availability shown independently.
- Statuses: pass, warning, review_required, and not_tested/suspended as separate coverage states.
- Per-symbol table with numeric mismatches, ROSHA missing values, TSETMC anomalies, no-trade candidates, and possible history truncation.
- Drill-down by date and field with both raw values side by side.
- No silent normalization, automatic source preference, or suppression of unresolved findings.

## Overview wireframe
1. Top bar: AGE identity, current session/date, provider freshness, account menu.
2. Portfolio hero: total value, daily/period movement if supported, gold weight, number of holdings.
3. Risk/structure row: top-three concentration, asset allocation, largest positions.
4. Main visualization: portfolio allocation and value trend.
5. Monitoring panel: Ayar/NAV, market status, stale/missing quote count.
6. Alerts preview: separate market and data-quality categories.
7. Recent reports and audit summary.

## Responsive behavior
- Desktop: persistent side navigation; two/three-column cards; full data table.
- Tablet: collapsible navigation; two-column summary; table horizontal scroll only as fallback.
- Mobile: compact top bar and drawer navigation; stacked cards; symbol list becomes searchable cards; detail sections use accordions; critical values remain visible without horizontal scrolling.

## Visual system
- Dark theme: deep forest/charcoal surfaces, muted green accents, restrained gold for gold-related assets.
- Light theme: warm neutral background, white surfaces, deep green text/accent.
- Positive/negative colors are reserved for financial direction; data-quality severity uses a distinct semantic palette.
- Never use color alone: every state has text/icon and accessible contrast.
- Persian text uses Vazirmatn; numeric tables use OpenMono and Latin digits with three-digit grouping.

## Audit rules and user trust
- pass means no detected issue in the tested overlap window, not guaranteed accuracy.
- warning covers informational anomalies, possible row limits, or source date coverage differences.
- review_required covers numeric mismatches, unresolved missing values, no overlap, or unavailable comparisons.
- No-trade candidates are informational and are not counted as missing-price errors.
- Suspended symbols remain in the portfolio and are displayed as not currently in active quote coverage.
- Never merge provider datasets or overwrite one provider with another.


## Detailed page specifications (design stage)

### Shared shell
- Persistent identity and environment disclaimer in the top bar.
- Nine destinations: overview, Iran market, symbol detail, gold center, global markets, data quality, reports, alerts, and settings.
- Every page uses a consistent heading, short explanatory subtitle, data-state label, and source/freshness metadata where applicable.
- Loading, empty, stale, partial, and error states must be distinct; never render an absent value as zero.
- Keyboard skip link, visible focus, live search feedback, and reduced-motion support are part of the common shell.

### Overview
- Hero metrics: total portfolio value, gold weight, holding count, and open alerts.
- Allocation and concentration cards are computed only from a complete, identified portfolio snapshot.
- Separate market freshness from data-quality health.
- Alert preview separates market, portfolio, and provider-quality events.
- A missing valuation or stale quote must be labelled and excluded from misleading performance totals.

### Iran market and symbol detail
- Search spans the complete row and composes with active/suspended/review filters.
- Table values distinguish official closing price from last trade; each quote carries provider and timestamp.
- Detail view separates portfolio position, official quote, last trade, price/volume history, fundamentals, technical review, corporate events, and source-quality evidence.
- ROSHA and TSETMC values remain side by side in audit drill-down; no provider wins automatically.
- Current prototype detail destination is representative (Ayar); per-symbol routing and the full 35-symbol data table remain future implementation work.

### Gold center
- Dedicated Ayar cards: market price, NAV redemption value per unit, premium/discount, holding weight, and independent timestamps.
- Premium/discount is defined as (market price / NAV - 1) × 100.
- If price and NAV timestamps exceed the allowed freshness window, suppress the premium calculation and show a stale/asynchronous warning.
- Gold, FX, and tokenized-gold context must identify units, currency, source, and update time.

### Global markets
- Group crypto, tokenized assets, and international equities.
- Each holding records user-entered quantity independently of market price.
- USD price, FX conversion rate, and toman value are separate fields with source and timestamps.
- Asset identity must be resolved against provider identifiers; unconfirmed ticker candidates (including ANT) remain unverified and are excluded from valuation.
- Network/contract identity is required for tokenized assets where applicable.

### Data quality and reports
- Data-quality summary includes overlap coverage, missing fields, numeric mismatches, no-trade candidates, zero-price anomalies, and possible truncation as separate categories.
- Drill-down records date, field, both raw provider values, and classification rationale.
- Reports identify the exact valuation snapshot, period, generation time, missing-data exclusions, and source set.

### Alerts and settings
- Alert severity has a text label and explanation; no alert executes or submits a trade.
- Source settings distinguish manual selection from optional auto-priority/fallback, and state the complete-snapshot rule.
- Theme, language, number formatting, and asset quantities are presentation/account settings, not market data.
- Backup/restore requires preview, validation, and explicit confirmation before applying any portfolio change.
- Security controls are concepts only until a separate threat model and implementation review.

### Data-state vocabulary
- **Loading:** request is in progress; retain prior timestamp if showing cached data.
- **Fresh:** successful response within the configured freshness window.
- **Stale:** last successful value is older than the configured window.
- **Partial:** one or more required symbols/fields are absent; never label the snapshot complete.
- **Unavailable:** provider or request failed; do not substitute another provider's fields.
- **Not tested / suspended:** not part of active quote coverage; not counted as a failed price comparison.
- **Review required:** material unresolved mismatch or missing value requires human review.


## Visual design system implementation
- The canonical token and component specification is documented in `docs/AGE_VISUAL_DESIGN_SYSTEM.md`.
- The wireframe applies shared spacing, radius, surface, typography, numeric alignment, hover/focus, status-marker, table, and reduced-motion rules.
- Dark and light themes share semantic roles; green/gold are not overloaded to represent provider quality.
- The HTML prototype uses CSS navigation/status markers; a production icon family remains a separately reviewable choice.

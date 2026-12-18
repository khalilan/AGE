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

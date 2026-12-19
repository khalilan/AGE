# AGE — Manual UX and Accessibility QA Checklist

This checklist is for the standalone wireframe at `docs/age-ui-wireframe.html`.
It is not evidence that a browser test has already been performed.

## Scope and safety
- [ ] Confirm the page identifies itself as a conceptual prototype with illustrative values.
- [ ] Confirm no live API, Supabase, portfolio write, or market-source switch is active.
- [ ] Confirm the 35-symbol count is described as portfolio scope, not as a complete live table in this wireframe.
- [ ] Confirm no sample chart, bar, percentage, or quote is mistaken for live data.

## Desktop (minimum 1280 px wide)
- [ ] Sidebar navigation remains visible and does not overlap the page content.
- [ ] Each of the nine navigation destinations opens the matching section.
- [ ] Active navigation state and `aria-current="page"` follow the selected section.
- [ ] Tables remain readable; horizontal scrolling is confined to table containers.
- [ ] Long Persian labels, English tickers, and numeric values do not collide.

## Tablet (651–1050 px)
- [ ] Summary cards use a two-column layout without clipping.
- [ ] Navigation and content remain usable at both ends of the breakpoint.
- [ ] Tables scroll within their own containers rather than widening the whole page.

## Mobile (≤650 px)
- [ ] Sidebar is replaced by the horizontal mobile navigation.
- [ ] All nine destinations can be reached by touch and keyboard.
- [ ] Cards stack cleanly; no page-level horizontal overflow occurs.
- [ ] Table scrolling is local to the table region.
- [ ] Header controls remain visible and do not overlap the prototype disclaimer.

## Interactions
- [ ] Search matches Persian names and ticker text across the row, not only the first cell.
- [ ] No-result feedback appears and is announced when no row matches.
- [ ] Skip-to-content link is reachable on keyboard focus and moves to the main content.
- [ ] Search matches Persian symbols and does not throw console errors.
- [ ] All / Active / Suspended / Review filters produce the expected rows.
- [ ] Search and filters compose correctly (test each filter with a non-empty query).
- [ ] Selecting a symbol detail and returning to the market section works.
- [ ] Symbol detail separates fundamental, technical, portfolio, quote, and event information.
- [ ] Gold premium formula is explicit and warns about asynchronous NAV/market timestamps.
- [ ] Global assets are grouped by crypto, tokenized assets, and international equities.
- [ ] Rial/toman conversion identifies the FX rate source and timestamp.
- [ ] Audit drill-down shows raw provider values side by side without auto-correction.
- [ ] Reports identify the valuation snapshot and missing-data coverage.
- [ ] Alert severity has text labels and never triggers trades.
- [ ] Light/dark theme toggles repeatedly without losing readable contrast.
- [ ] Reduced-motion preference suppresses smooth scrolling and transitions.

## Keyboard and accessibility
- [ ] Tab order follows the visual reading order.
- [ ] Every interactive control has a visible focus indicator.
- [ ] Buttons have meaningful accessible names.
- [ ] Navigation landmarks and the main content landmark are announced correctly.
- [ ] Filter buttons expose the correct `aria-pressed` state.
- [ ] Current page exposes `aria-current="page"`.
- [ ] Text and status labels remain understandable without color alone.
- [ ] At 200% zoom, primary controls remain reachable.


## Data-state and page-specific acceptance
- [ ] Loading, fresh, stale, partial, unavailable, and not-tested states are visually distinct.
- [ ] Missing values are not rendered as zero.
- [ ] Portfolio metrics are calculated only from a complete, identified snapshot.
- [ ] Official close and last trade remain separate fields with source and timestamp.
- [ ] Ayar premium/discount is suppressed when market price and NAV are not time-aligned.
- [ ] Tokenized asset identity and network/contract are resolved before valuation.
- [ ] Unverified asset candidates are excluded from totals.
- [ ] Backup/restore preview and explicit confirmation are required before data changes.
- [ ] No alert or page control submits a buy/sell instruction.

## Browser and visual regression
- [ ] Test current Chrome/Edge and Firefox.
- [ ] Check browser console for errors and failed asset requests.
- [ ] Check font fallback if Google Fonts is unavailable.
- [ ] Verify layout at 390 px, 650 px, 768 px, 1024 px, and 1440 px.
- [ ] Capture desktop and mobile screenshots for review.

## Known limitations before production design sign-off
- The prototype contains representative rows, not the complete 35-symbol dataset.
- Sample bars and charts are decorative, not calculated from portfolio history.
- Detail navigation currently opens a representative Ayar detail view; dynamic per-symbol routing remains future implementation work.
- Settings, backup/restore, security, alerts, and reports are visual concepts only.
- Browser/device checks require a real browser session and must be recorded separately from CI static checks.

## Sign-off
- Static CI: record the GitHub Actions run URL and result.
- Browser QA: record browser/version, viewport, tester, date, and any defects.
- Production readiness: requires a separate data-integrity, security, and integration review.


## Visual design system acceptance
- [ ] Dark and light themes preserve semantic contrast for surfaces, text, borders, and status labels.
- [ ] KPI cards share consistent spacing, hierarchy, numeric typography, and sample-data disclosure.
- [ ] Persian labels and English financial figures remain aligned and legible at all supported widths.
- [ ] Table header, row hover, numeric alignment, and contained horizontal overflow are consistent.
- [ ] Navigation active state includes a non-color cue and `aria-current="page"`.
- [ ] Status markers are paired with text; color is never the only status signal.
- [ ] Focus rings remain visible on buttons, inputs, links, and navigation in both themes.
- [ ] Hover styling does not hide content or provide the only way to discover an action.
- [ ] Reduced-motion mode disables nonessential transitions and smooth scrolling.
- [ ] The selected production icon family, if introduced, is consistent and never replaces accessible text labels.

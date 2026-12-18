# AGE — Visual Design System

## Purpose and scope
This specification defines the visual language shared by the AGE portfolio and market-monitoring interface. It is a presentation layer only: it does not authorize changes to holdings, average cost, provider selection, production feeds, or Supabase records.

## Design principles
- **Decision clarity:** portfolio value, quote freshness, and data quality are separate visual concepts.
- **Calm financial UI:** forest/charcoal surfaces and restrained green accents; gold is reserved for gold-related assets and selected emphasis.
- **Semantic, not decorative color:** positive/negative financial direction must not be confused with provider-quality severity.
- **Readable density:** compact but breathable tables, aligned numeric columns, and clear hierarchy.
- **Accessible by default:** visible focus, text labels for statuses, sufficient contrast, reduced-motion support, and no color-only meaning.

## Color tokens

| Role | Dark theme | Light theme | Usage |
|---|---|---|---|
| App background | `#0b1411` | `#f3f5f1` | Page canvas |
| Primary surface | `#13221c` | `#ffffff` | Cards and panels |
| Elevated surface | `#1b3027` | `#edf3ee` | Nested cards, active navigation |
| Border | `#2a463a` | `#d5e0d7` | Dividers and outlines |
| Main text | `#e8f1ec` | `#1b2a22` | Headings and values |
| Muted text | `#9bb1a6` | `#627368` | Metadata and helper copy |
| Green accent | `#61c69d` | `#187b54` | Primary actions and positive direction |
| Gold accent | `#d8b96d` | `#9b7425` | Gold assets and limited emphasis |
| Warning | `#e6bd68` | `#8a6419` | Caution / stale data |
| Critical | `#e58b82` | `#a43e37` | Errors and material review |
| Informational | `#8db9d6` | `#356b8b` | Neutral system information |

Status colors are always paired with visible Persian text and a shape marker. Financial movement colors must never be reused as the only indicator of data-quality status.

## Typography and numbers
- Persian UI: **Vazirmatn**, with Tahoma/sans-serif fallback.
- Financial figures: **OpenMono** first, then IBM Plex Mono and system monospace fallback.
- Use Latin digits for prices, quantities, percentages, and IDs; apply three-digit grouping.
- Enable tabular numerals for tables and KPI values.
- Keep Persian labels right-aligned; numeric values use LTR direction and right alignment within their cells.
- Use weight rather than excessive font-size variation to establish hierarchy.

## Layout and spacing
- 4 px base spacing scale: 4, 8, 12, 16, 20, 24, 32 px.
- Radius: 8 px small controls, 12 px tiles, 16 px panels, 20 px large containers.
- Desktop: persistent navigation and multi-column KPI layout.
- Tablet: two-column metrics and contained table scrolling.
- Mobile: stacked cards, horizontal compact navigation, and table scrolling confined to the table container.
- Maintain a consistent page header: title, concise subtitle, and explicit data-state label.

## Component rules
- **KPI cards:** one dominant value, one clear label, one unit/context line; never display a sample value without a sample marker.
- **Panels:** consistent padding, subtle border, restrained shadow, and a small heading marker.
- **Tables:** stable column alignment, tabular numerals, readable header contrast, row hover, and local overflow.
- **Buttons:** clear primary/secondary hierarchy, minimum 36 px target height in this prototype, visible focus, and no button-like styling for ordinary links.
- **Statuses:** dot/shape plus text; neutral, fresh, stale, partial, unavailable, suspended/not-tested, warning, and review-required remain distinguishable.
- **Alerts:** text severity, explanation, timestamp, and affected symbol; alerts never trigger a trade.
- **Charts:** use green for portfolio/market series and gold only for gold-specific series; include labels and source/time context in the production implementation.
- **Navigation:** active destination is visually distinct and exposed with `aria-current="page"`.

## Iconography
- Prefer a consistent 1.5–2 px stroke, rounded line icons from one icon family.
- Use icons to reinforce familiar concepts (overview, market, gold, audit, reports, alerts, settings); never replace a text label with an icon alone.
- Use semantic status markers (dot, warning triangle, information circle) alongside text.
- Avoid emoji as production icons and avoid mixing filled and outlined icon families in one navigation set.

## Motion and interaction
- Short transitions (approximately 150–180 ms) for hover/focus only.
- No animated value changes that could imply a live feed when the prototype is disconnected.
- Honor `prefers-reduced-motion`; focus must remain visible and stable.
- Hover is supplemental; all essential actions must work by keyboard and touch.

## Prototype implementation notes
- The standalone wireframe implements the shared palette, spacing/radius tokens, component elevation, table and navigation states, numeric font stack, and reduced-motion behavior.
- The current HTML uses lightweight CSS markers rather than an external icon dependency. A production icon set should be selected and bundled as a separate implementation decision.
- Sample data and decorative charts remain explicitly non-live.
- Browser/device visual regression still requires a real browser session and is not implied by static CI success.

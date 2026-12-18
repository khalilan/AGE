# ROSHA Daily Data Acceptance Policy

Status: provisional acceptance criteria for the AGE dashboard; this document does not authorize a production feed switch.

## Evidence baseline

Audit run: `50186554645`  
Audit version: `2.4`  
Branch: `feature/dual-market-api-selection`  
Audit commit: `a948535d0682a6913ccd458761c72eb71fdf8564`

Observed results:

- 35/35 instruments returned HTTP 200 and usable daily payloads.
- 33 active instruments returned payloads and had both requested ticker and instrument code verified.
- `mapping_review_symbols` is empty.
- `فپردیس` and `شتبریز` are marked temporarily suspended; they remain in the portfolio but are excluded from active quote coverage.
- 15 missing intraday-price fields were found across 10 historical traded dates: عیار 10 fields/7 dates, فجهان 4 fields/2 dates, تکاردان 1 field/1 date.
- For each of those three instruments, the latest returned daily row had non-null open, high, low, close, last, volume, value and trades.
- No critical missing values, invalid numeric values, invalid high/low pairs, invalid dates or duplicate dates were reported.
- خساپا and کماسه returned exactly 5,000 rows. This is a history-depth notice only; extended history is not a requirement for daily quote readiness.
- TSETMC cross-check was unavailable for عیار، فجهان and تکاردان in this run. Cross-provider verification is therefore unconfirmed, not passed.

## Acceptance gates

### Hard blockers for a daily snapshot

Reject the snapshot and retain the last known good snapshot if any of these occur:

1. Any active portfolio instrument is absent from the snapshot.
2. An active instrument's returned ticker or instrument code does not match the requested mapping.
3. A required active instrument request fails, returns an unusable payload, or has no valid latest trading row.
4. The latest trading row for an active instrument has missing or non-numeric required quote fields: close, last, volume or trades. For a traded day, missing open/high/low is also a warning requiring review; it must never be replaced with zero.
5. Numeric values are negative/invalid, high is below low, or dates are invalid/duplicated.
6. Snapshot metadata is missing its source, as-of date, update timestamp, active-symbol count or suspended-symbol list.

### Warnings that do not by themselves block current daily quotes

- Historical missing open/high/low fields on earlier traded days, provided the latest row is complete. Keep the affected symbol/date/field list visible in diagnostics.
- Exactly 5,000 history rows. Do not fetch deeper history unless historical analysis specifically needs it.
- Close/last outside high-low when the case is diagnostic-only; do not silently rewrite source values.
- TSETMC unavailable. Mark cross-provider verification as unavailable; do not describe it as verified.
- Temporarily suspended instruments. Keep them in the 35-instrument portfolio and historical records, but suppress current quotes and exclude them from active quote coverage until reopening.

## Readiness states

- `BLOCKED`: a hard blocker exists; do not publish the candidate snapshot.
- `CONDITIONAL`: all active mappings and payloads are valid, latest rows are complete, but historical quality warnings or unavailable cross-provider checks remain. A candidate snapshot may be staged and inspected; this is not authorization to switch production.
- `READY_FOR_APPROVAL`: hard blockers and unresolved quality warnings are absent, snapshot freshness is validated against the latest expected Tehran trading session, and required independent verification policy is satisfied.
- Production activation always requires a separate explicit approval.

## Dashboard integration requirements

Each provider snapshot must remain separate. The dashboard should:

- display source name, as-of trading date and update timestamp;
- display active coverage (33/33 in this baseline) and suspended symbols separately;
- expose a warning state and a diagnostic detail list without modifying prices;
- reject incomplete candidate snapshots and retain the last known good snapshot;
- never merge ROSHA and BrsApi values into one snapshot;
- never alter portfolio quantities, cost basis, ownership or Supabase records during market-data updates.

## Current disposition

This audit supports **CONDITIONAL** data acceptance for a staged ROSHA snapshot: all 33 active symbols passed mapping and payload checks, and the latest rows of the three warning symbols are complete. The 15 historical missing-price fields remain documented warnings. TSETMC verification remains unavailable. No production feed switch is authorized by this assessment.

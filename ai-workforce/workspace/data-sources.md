# Approved Data Sources Register

This is a register template, not evidence that a source is currently available or healthy.

| Data domain | Preferred source | Status | Required metadata |
|---|---|---|---|
| Tehran/IFB market data | ROSHA, subject to validation | Validation required | symbol, exchange, timestamp, unit |
| Fund NAV | Official fund/manager publication | Per-fund validation required | NAV type, date/time, unit |
| Company financials | Codal / official issuer disclosures | Verify per document | period, publication date, document |
| Global assets | Approved exchange/provider API | Not configured in prototype | pair, quote currency, timestamp |
| Macro and gold | Official or clearly attributed provider | Not configured in prototype | geography, currency, observation time |

## Rules
- No API key, token, password, or secret belongs in this repository.
- Do not assume a source is operational based on historical tests.
- Record HTTP status and data validation separately.
- Preserve source failures and rate limits in the audit trail.
- A source can be listed as preferred while remaining unavailable or unvalidated.

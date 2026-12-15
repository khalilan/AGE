#!/usr/bin/env python3
"""Safely probe ROSHA instrument search for AGE's public symbol watchlist.

The API key is read only from the ROSHA_KEY environment variable. Raw search
responses are saved as a workflow artifact for schema inspection; no portfolio
quantities, costs, or Supabase data are read or modified.
"""
import json
import os
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS_FILE = ROOT / "data" / "portfolio_symbols.json"
OUT = ROOT / "artifacts" / "rosha_instrument_search.json"
SUMMARY_OUT = ROOT / "artifacts" / "rosha_instrument_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()

if not API_KEY:
    raise SystemExit("Missing ROSHA_KEY repository secret")

symbols = json.loads(SYMBOLS_FILE.read_text(encoding="utf-8"))
if not isinstance(symbols, list) or not symbols:
    raise SystemExit("data/portfolio_symbols.json is empty or invalid")

def normalize(value):
    value = unicodedata.normalize("NFKC", str(value or "")).strip()
    return (value.replace("ي", "ی").replace("ك", "ک")
            .replace("\u200c", "").replace(" ", "").upper())

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
    "User-Agent": "AGE-ROSHA-Integration-Test/1.0",
})

results = []
success_count = 0
total_candidates = 0
fatal_status = None

for index, symbol in enumerate(symbols, start=1):
    item = {"requestedSymbol": symbol}
    try:
        # Respect provider throttling. Retry 429 responses using Retry-After
        # when supplied; otherwise use increasing waits. Never retry auth/plan
        # errors, and keep the test read-only.
        for attempt in range(4):
            response = session.get(
                f"{BASE_URL}/instruments",
                params={"q": symbol, "limit": 20},
                timeout=30,
            )
            item["httpStatus"] = response.status_code
            if response.status_code != 429 or attempt == 3:
                break
            retry_after = response.headers.get("Retry-After", "").strip()
            try:
                wait_seconds = max(1, min(int(retry_after), 300))
            except ValueError:
                wait_seconds = 60 * (attempt + 1)
            print(f"HTTP 429 for {symbol}; waiting {wait_seconds}s before retry {attempt + 1}/3")
            time.sleep(wait_seconds)
        response.raise_for_status()
        payload = response.json()
        item["response"] = payload
        success_count += 1

        if isinstance(payload, list):
            candidates = payload
        elif isinstance(payload, dict):
            candidates = None
            for key in ("data", "items", "results", "instruments", "result"):
                value = payload.get(key)
                if isinstance(value, list):
                    candidates = value
                    break
            if candidates is None:
                candidates = [payload]
        else:
            candidates = []

        item["candidateCount"] = len(candidates)
        total_candidates += len(candidates)

        # Mark only exact ticker-field matches; do not infer a match from
        # fuzzy names. The full response is retained for manual schema review.
        ticker_keys = (
            "symbol", "ticker", "l18", "short_name", "shortName",
            "persian_symbol", "persianSymbol", "trading_symbol",
        )
        exact = []
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            values = [
                value for key, value in candidate.items()
                if str(key) in ticker_keys
            ]
            if any(normalize(value) == normalize(symbol) for value in values):
                exact.append(candidate)
        item["exactTickerMatchCount"] = len(exact)
        item["exactTickerMatches"] = exact
        print(
            f"[{index}/{len(symbols)}] {symbol}: "
            f"HTTP {response.status_code}, candidates={len(candidates)}, "
            f"exact={len(exact)}"
        )
    except requests.HTTPError as exc:
        item["error"] = f"HTTP error: {exc}"
        print(f"[{index}/{len(symbols)}] {symbol}: {item.get('httpStatus')} HTTP error")
        if item.get("httpStatus") in (401, 403, 402, 429):
            fatal_status = item["httpStatus"]
            results.append(item)
            break
    except Exception as exc:
        item["error"] = f"{type(exc).__name__}: {exc}"
        print(f"[{index}/{len(symbols)}] {symbol}: request/response error: {type(exc).__name__}")
    results.append(item)
    time.sleep(2.5)

report = {
    "source": "ROSHA Market Data API",
    "baseUrl": BASE_URL,
    "testedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "requestedCount": len(symbols),
    "completedCount": len(results),
    "successfulRequests": success_count,
    "totalCandidates": total_candidates,
    "fatalHttpStatus": fatal_status,
    "results": results,
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

# Produce a compact, human-readable mapping report. Keep every exact match;
# never select one automatically when a ticker has multiple candidates.
summary_fields = (
    "ins_code", "ticker", "name", "instrument_id", "isin",
    "ticker_latin", "name_latin", "company_name", "active",
    "market_code", "flow",
)
summary_results = []
for item in results:
    matches = item.get("exactTickerMatches", [])
    compact_matches = [
        {key: candidate.get(key) for key in summary_fields if candidate.get(key) is not None}
        for candidate in matches
    ]
    count = len(compact_matches)
    summary_results.append({
        "requestedSymbol": item.get("requestedSymbol"),
        "httpStatus": item.get("httpStatus"),
        "candidateCount": item.get("candidateCount", 0),
        "exactTickerMatchCount": count,
        "matchStatus": (
            "unique_exact_match" if count == 1 else
            "ambiguous_multiple_exact_matches" if count > 1 else
            "no_exact_match"
        ),
        "exactTickerMatches": compact_matches,
        "error": item.get("error"),
    })

summary = {
    "source": report["source"],
    "testedAt": report["testedAt"],
    "requestedCount": report["requestedCount"],
    "completedCount": report["completedCount"],
    "successfulRequests": report["successfulRequests"],
    "totalCandidates": report["totalCandidates"],
    "fatalHttpStatus": report["fatalHttpStatus"],
    "uniqueExactMatches": sum(x["matchStatus"] == "unique_exact_match" for x in summary_results),
    "ambiguousSymbols": [x["requestedSymbol"] for x in summary_results if x["matchStatus"] == "ambiguous_multiple_exact_matches"],
    "unmatchedSymbols": [x["requestedSymbol"] for x in summary_results if x["matchStatus"] == "no_exact_match"],
    "results": summary_results,
}
SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print("Compact mapping summary:")
print(json.dumps(summary, ensure_ascii=False, indent=2))
print(
    f"ROSHA search test complete: {success_count}/{len(symbols)} successful; "
    f"{total_candidates} candidate records; report saved."
)

if fatal_status is not None:
    raise SystemExit(f"ROSHA stopped after HTTP {fatal_status}; see uploaded report.")
if success_count != len(symbols):
    raise SystemExit("Some symbol searches failed; see uploaded report.")

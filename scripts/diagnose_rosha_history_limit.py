#!/usr/bin/env python3
"""Read-only ROSHA history limit diagnostic for selected AGE instruments."""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
ROOT = Path(__file__).resolve().parents[1]
MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT_FILE = ROOT / "artifacts" / "rosha_history_limit_diagnostic.json"
SYMBOLS = ("عیار", "فجهان", "تکاردان")
LIMITS = (1000, 5000)
MIN_INTERVAL = 12.0


def main():
    if not API_KEY:
        raise SystemExit("Missing ROSHA_KEY")
    mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))["instruments"]
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json",
        "User-Agent": "AGE-ROSHA-History-Limit-Diagnostic/1.0",
    })

    results = []
    last_request = 0.0
    for symbol in SYMBOLS:
        instrument = mapping.get(symbol)
        if not instrument or not instrument.get("ins_code"):
            results.append({"symbol": symbol, "status": "missing_mapping"})
            continue

        code = str(instrument["ins_code"])
        symbol_result = {
            "symbol": symbol,
            "ins_code": code,
            "endpoint": f"/instruments/{code}/daily",
            "requests": [],
        }
        payloads = {}
        for limit in LIMITS:
            elapsed = time.monotonic() - last_request
            if last_request and elapsed < MIN_INTERVAL:
                time.sleep(MIN_INTERVAL - elapsed)
            try:
                response = session.get(
                    f"{BASE_URL}/instruments/{code}/daily",
                    params={"limit": limit, "adjusted": "false"},
                    timeout=45,
                )
                last_request = time.monotonic()
                record = {
                    "requested_limit": limit,
                    "http_status": response.status_code,
                }
                if response.status_code == 200:
                    payload = response.json()
                    rows = payload.get("rows") if isinstance(payload, dict) else payload
                    if not isinstance(rows, list):
                        record["status"] = "unrecognized_payload"
                    else:
                        payloads[limit] = rows
                        dates = [
                            str(row.get("d"))
                            for row in rows
                            if isinstance(row, dict) and row.get("d")
                        ]
                        record.update({
                            "status": "completed",
                            "row_count": len(rows),
                            "first_date": min(dates) if dates else None,
                            "last_date": max(dates) if dates else None,
                            "returned_adjusted": payload.get("adjusted") if isinstance(payload, dict) else None,
                        })
                else:
                    record["status"] = "http_error"
                    record["response_excerpt"] = response.text[:300]
                symbol_result["requests"].append(record)
            except (requests.RequestException, ValueError) as exc:
                last_request = time.monotonic()
                symbol_result["requests"].append({
                    "requested_limit": limit,
                    "status": "request_or_json_error",
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:300],
                })

        rows_1000 = payloads.get(1000)
        rows_5000 = payloads.get(5000)
        if rows_1000 is not None and rows_5000 is not None:
            dates_1000 = {
                str(row.get("d")) for row in rows_1000
                if isinstance(row, dict) and row.get("d")
            }
            dates_5000 = {
                str(row.get("d")) for row in rows_5000
                if isinstance(row, dict) and row.get("d")
            }
            symbol_result["comparison"] = {
                "rows_1000": len(rows_1000),
                "rows_5000": len(rows_5000),
                "additional_rows_returned": max(0, len(rows_5000) - len(rows_1000)),
                "dates_1000_subset_of_5000": dates_1000.issubset(dates_5000),
                "earliest_date_1000": min(dates_1000) if dates_1000 else None,
                "earliest_date_5000": min(dates_5000) if dates_5000 else None,
                "latest_date_1000": max(dates_1000) if dates_1000 else None,
                "latest_date_5000": max(dates_5000) if dates_5000 else None,
                "limit_1000_reached": len(rows_1000) == 1000,
                "limit_5000_reached": len(rows_5000) == 5000,
                "interpretation": (
                    "A larger 5000-row response demonstrates that the 1000-row request "
                    "was limiting the returned history. A 5000-row response does not "
                    "prove the instrument's complete lifetime history; date pagination "
                    "may still be required."
                ),
            }
        else:
            symbol_result["comparison"] = {
                "status": "incomplete_comparison",
                "note": "Both limit requests must succeed for a direct comparison.",
            }

        results.append(symbol_result)
        print(json.dumps(symbol_result, ensure_ascii=False))

    output = {
        "source": "ROSHA Market Data API",
        "diagnostic": "Compare explicit daily-history limits 1000 and 5000",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "symbols": list(SYMBOLS),
        "request_count_expected": len(SYMBOLS) * len(LIMITS),
        "minimum_interval_seconds": MIN_INTERVAL,
        "read_only": True,
        "portfolio_data_modified": False,
        "supabase_modified": False,
        "production_price_feed_switched": False,
        "results": results,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(OUT_FILE), "symbols_completed": sum(
        x.get("comparison", {}).get("status") != "incomplete_comparison"
        and "rows_1000" in x.get("comparison", {}) for x in results
    )}, ensure_ascii=False))


if __name__ == "__main__":
    main()

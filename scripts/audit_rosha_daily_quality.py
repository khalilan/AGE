#!/usr/bin/env python3
"""Read-only quality audit of ROSHA daily history for AGE's mapped instruments."""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT_DIR = ROOT / "artifacts"
RAW_OUT = OUT_DIR / "rosha_daily_quality_raw.json"
SUMMARY_OUT = OUT_DIR / "rosha_daily_quality_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
DELAY_SECONDS = 7
REQUIRED_FIELDS = {
    "d", "open", "high", "low", "close", "last",
    "prev_close", "volume", "value", "trades", "jdate"
}

if not API_KEY:
    raise SystemExit("Missing ROSHA_KEY repository secret")
if not MAP_FILE.exists():
    raise SystemExit("ROSHA instrument mapping file is missing")

mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
instruments = mapping.get("instruments", {})
if not instruments:
    raise SystemExit("No mapped instruments found")

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
    "User-Agent": "AGE-ROSHA-Daily-Quality-Audit/1.0",
})

raw_results = []
summary_results = []
started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

for index, (symbol, instrument) in enumerate(instruments.items()):
    if index:
        time.sleep(DELAY_SECONDS)

    ins_code = str(instrument.get("ins_code", "")).strip()
    item = {
        "symbol": symbol,
        "ins_code": ins_code,
        "mapping_active": instrument.get("active"),
        "mapping_status": instrument.get("status"),
        "endpoint": f"/instruments/{quote(ins_code, safe='')}/daily" if ins_code else None,
        "tested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "http_status": None,
        "status": "not_tested",
        "row_count": 0,
        "missing_fields": [],
        "invalid_price_rows": 0,
        "latest_date": None,
        "latest_jdate": None,
        "history_note": "row_count_is_informational; no minimum history threshold is applied",
    }

    if not ins_code:
        item["status"] = "missing_instrument_code"
        raw_results.append({"audit": item, "payload": None})
        summary_results.append(item)
        continue

    try:
        response = session.get(BASE_URL + item["endpoint"], timeout=30)
        item["http_status"] = response.status_code
        if response.status_code != 200:
            item["status"] = "http_error"
            item["response_excerpt"] = response.text[:500]
            payload = None
        else:
            try:
                payload = response.json()
            except ValueError:
                payload = None
                item["status"] = "invalid_json"

            if isinstance(payload, dict):
                rows = payload.get("rows")
                item["adjusted"] = payload.get("adjusted")
            elif isinstance(payload, list):
                rows = payload
                item["adjusted"] = None
            else:
                rows = None

            if item["status"] != "invalid_json":
                if not isinstance(rows, list) or not rows:
                    item["status"] = "empty_or_unrecognized_payload"
                    rows = []
                else:
                    item["row_count"] = len(rows)
                    first_row = next((r for r in rows if isinstance(r, dict)), {})
                    fields = set(first_row)
                    item["missing_fields"] = sorted(REQUIRED_FIELDS - fields)
                    valid_dates = []
                    for row in rows:
                        if not isinstance(row, dict):
                            item["invalid_price_rows"] += 1
                            continue
                        try:
                            day = str(row.get("d", ""))
                            datetime.strptime(day, "%Y-%m-%d")
                            valid_dates.append((day, row.get("jdate")))
                        except (TypeError, ValueError):
                            pass
                        try:
                            low = float(row["low"])
                            high = float(row["high"])
                            values = [float(row[k]) for k in ("open", "high", "low", "close", "last")]
                            if any(v < 0 for v in values) or high < low:
                                item["invalid_price_rows"] += 1
                        except (KeyError, TypeError, ValueError):
                            item["invalid_price_rows"] += 1

                    if valid_dates:
                        latest = max(valid_dates, key=lambda x: x[0])
                        item["latest_date"], item["latest_jdate"] = latest
                    if item["missing_fields"] or item["invalid_price_rows"]:
                        item["status"] = "payload_received_with_quality_warnings"
                    else:
                        item["status"] = "daily_payload_received"

        raw_results.append({"audit": item, "payload": payload})
    except requests.RequestException as exc:
        item["status"] = "request_error"
        item["error"] = type(exc).__name__
        raw_results.append({"audit": item, "payload": None})

    summary_results.append(item)
    print(json.dumps(item, ensure_ascii=False))

finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
success_count = sum(x["http_status"] == 200 and x["status"] in {
    "daily_payload_received", "payload_received_with_quality_warnings"
} for x in summary_results)
clean_count = sum(x["status"] == "daily_payload_received" for x in summary_results)
mapping_review = [x["symbol"] for x in summary_results if x.get("mapping_active") is False]
summary = {
    "source": "ROSHA Market Data API",
    "started_at": started_at,
    "finished_at": finished_at,
    "requested_symbols": len(instruments),
    "http_200_symbols": sum(x["http_status"] == 200 for x in summary_results),
    "payload_received_symbols": success_count,
    "clean_schema_symbols": clean_count,
    "failed_symbols": len(instruments) - success_count,
    "mapping_review_symbols": mapping_review,
    "history_policy": "No minimum row-count threshold; short histories are informational and may reflect recent IPO/listing dates.",
    "price_policy": "Daily unadjusted data remains in source units (rial); close is official closing price and last is last traded price.",
    "portfolio_data_modified": False,
    "production_price_feed_switched": False,
    "supabase_modified": False,
    "results": summary_results,
}

OUT_DIR.mkdir(parents=True, exist_ok=True)
RAW_OUT.write_text(json.dumps({
    "summary": summary,
    "results": raw_results,
}, ensure_ascii=False, indent=2), encoding="utf-8")
SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))

if success_count != len(instruments):
    raise SystemExit("One or more daily-history requests did not return a usable payload")

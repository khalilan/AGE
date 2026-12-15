#!/usr/bin/env python3
"""Read-only ROSHA daily-history validation for all 35 AGE instruments."""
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
OUT_FILE = OUT_DIR / "rosha_daily_35_test_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
DELAY_SECONDS = 7.0
TIMEOUT_SECONDS = 30

if not API_KEY:
    raise SystemExit("Missing ROSHA_KEY repository secret")

mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
instruments = mapping.get("instruments", {})
if len(instruments) != 35:
    raise SystemExit(f"Expected exactly 35 mapped instruments; found {len(instruments)}")

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
    "User-Agent": "AGE-ROSHA-Daily-35-Probe/1.0",
})

report = {
    "source": "ROSHA Market Data API",
    "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "planned_symbols": 35,
    "request_count": 0,
    "delay_seconds_between_requests": DELAY_SECONDS,
    "portfolio_data_modified": False,
    "production_price_feed_switched": False,
    "results": [],
}
stop_reason = None

for index, (symbol, instrument) in enumerate(instruments.items()):
    if index:
        time.sleep(DELAY_SECONDS)

    ins_code = str(instrument.get("ins_code", "")).strip()
    result = {
        "symbol": symbol,
        "ins_code": ins_code,
        "mapping_active": instrument.get("active"),
        "mapping_status": instrument.get("status"),
    }
    if not ins_code:
        result.update({"status": "missing_ins_code"})
        report["results"].append(result)
        continue

    endpoint = f"/instruments/{quote(ins_code, safe='')}/daily"
    result["endpoint"] = endpoint
    try:
        response = session.get(BASE_URL + endpoint, timeout=TIMEOUT_SECONDS)
        report["request_count"] += 1
        result["http_status"] = response.status_code
        try:
            payload = response.json()
        except ValueError:
            payload = None
            result["status"] = "invalid_json"
            result["response_excerpt"] = response.text[:500]

        if response.status_code == 200 and isinstance(payload, dict):
            rows = payload.get("rows")
            result["ticker"] = payload.get("ticker")
            result["adjusted"] = payload.get("adjusted")
            if isinstance(rows, list):
                result["status"] = "daily_payload_received"
                result["row_count"] = len(rows)
                result["row_fields"] = list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
                result["latest_rows"] = rows[-3:]
                result["latest_date"] = rows[-1].get("d") if rows and isinstance(rows[-1], dict) else None
                result["latest_jdate"] = rows[-1].get("jdate") if rows and isinstance(rows[-1], dict) else None
            else:
                result["status"] = "unexpected_rows_structure"
                result["payload_fields"] = list(payload.keys())[:60]
        elif response.status_code == 200:
            result["status"] = "unexpected_payload_structure"
            result["payload_type"] = type(payload).__name__
        else:
            result["status"] = "http_error"
            result["response_excerpt"] = json.dumps(payload, ensure_ascii=False)[:500] if payload is not None else response.text[:500]
            if response.status_code == 429:
                stop_reason = "rate_limited_http_429"
            elif response.status_code in (401, 403):
                stop_reason = f"authorization_http_{response.status_code}"
        if stop_reason:
            report["results"].append(result)
            break
    except requests.RequestException as exc:
        report["request_count"] += 1
        result["status"] = "request_error"
        result["error"] = f"{type(exc).__name__}: {exc}"

    report["results"].append(result)

report["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
report["completed_symbols"] = len(report["results"])
report["successful_symbols"] = sum(1 for item in report["results"] if item.get("status") == "daily_payload_received")
report["failed_symbols"] = report["completed_symbols"] - report["successful_symbols"]
report["stop_reason"] = stop_reason
report["all_symbols_succeeded"] = report["successful_symbols"] == 35
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))

if stop_reason or report["successful_symbols"] != 35:
    raise SystemExit("ROSHA 35-symbol daily validation was incomplete; inspect the uploaded report.")

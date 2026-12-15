#!/usr/bin/env python3
"""Single-request, read-only ROSHA daily-history probe for AGE's Ayar fund."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT_DIR = ROOT / "artifacts"
RAW_OUT = OUT_DIR / "rosha_ayar_daily_test.json"
SUMMARY_OUT = OUT_DIR / "rosha_ayar_daily_test_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()

if not API_KEY:
    raise SystemExit("Missing ROSHA_KEY repository secret")

mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
instrument = mapping.get("instruments", {}).get("عیار")
if not instrument or not instrument.get("ins_code"):
    raise SystemExit("Ayar mapping or ins_code is missing")

# The free plan includes daily history, not intraday quotes.
# Exactly one HTTP request is made; there are no retries or loops.
endpoint = f"/instruments/{quote(str(instrument['ins_code']), safe='')}/daily"
url = BASE_URL + endpoint
session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
    "User-Agent": "AGE-ROSHA-Daily-Probe/1.0",
})

result = {
    "source": "ROSHA Market Data API",
    "tested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "symbol": "عیار",
    "ins_code": instrument["ins_code"],
    "endpoint": endpoint,
    "method": "GET",
    "request_count": 1,
    "portfolio_data_modified": False,
    "production_price_feed_switched": False,
}
try:
    response = session.get(url, timeout=30)
    result["http_status"] = response.status_code
    result["response_headers"] = {
        key: response.headers.get(key)
        for key in ("Content-Type", "Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining")
        if response.headers.get(key) is not None
    }
    try:
        payload = response.json()
        result["response"] = payload
        if response.status_code == 200:
            result["status"] = "daily_payload_received" if payload not in (None, {}, []) else "empty_payload"
            if isinstance(payload, dict):
                result["top_level_fields"] = list(payload.keys())[:60]
                rows = payload.get("rows")
                result["adjusted"] = payload.get("adjusted")
                if isinstance(rows, list):
                    result["row_count"] = len(rows)
                    if rows and isinstance(rows[0], dict):
                        result["row_fields"] = list(rows[0].keys())[:80]
                        result["sample_rows"] = rows[-3:]
            elif isinstance(payload, list) and payload and isinstance(payload[0], dict):
                result["row_fields"] = list(payload[0].keys())[:80]
                result["row_count"] = len(payload)
                result["sample_rows"] = payload[-3:]
        else:
            result["status"] = "http_error"
            result["response_excerpt"] = json.dumps(payload, ensure_ascii=False)[:1000]
    except ValueError:
        result["status"] = "invalid_json"
        result["response_excerpt"] = response.text[:1000]
except requests.RequestException as exc:
    result["status"] = "request_error"
    result["error"] = f"{type(exc).__name__}: {exc}"

OUT_DIR.mkdir(parents=True, exist_ok=True)
RAW_OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
SUMMARY_OUT.write_text(json.dumps({k: v for k, v in result.items() if k != "response"}, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in result.items() if k != "response"}, ensure_ascii=False, indent=2))

if result.get("status") != "daily_payload_received":
    raise SystemExit(f"ROSHA Ayar daily probe did not return usable data: {result.get('status', 'unknown')}")

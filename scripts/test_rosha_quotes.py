#!/usr/bin/env python3
"""Read-only ROSHA quote probe for the 35 mapped AGE instruments.

The endpoint and parameter names are discovered from the provider's OpenAPI
document at runtime. No holdings, costs, Supabase rows, or production feeds
are read or modified.
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT = ROOT / "artifacts" / "rosha_quote_test.json"
SUMMARY_OUT = ROOT / "artifacts" / "rosha_quote_test_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
IDENTIFIER_FIELDS = {
    "ins_code": "ins_code",
    "instrument_id": "instrument_id",
    "instrumentid": "instrument_id",
    "isin": "isin",
    "ref": "ins_code",
    "id": "instrument_id",
    "code": "ins_code",
}

if not API_KEY:
    raise SystemExit("Missing ROSHA_KEY repository secret")

mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
instruments = mapping.get("instruments", {})
if len(instruments) != 35:
    raise SystemExit(f"Expected 35 mapped instruments; found {len(instruments)}")

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
    "User-Agent": "AGE-ROSHA-Quote-Test/1.0",
})

def resolve_ref(obj, root):
    if not isinstance(obj, dict) or "$ref" not in obj:
        return obj
    ref = obj["$ref"].split("/")
    node = root
    for part in ref[1:]:
        node = node[part]
    return node

def discover_quote_operation(_spec=None):
    # Fixed from the provider's documented OpenAPI contract. The live
    # OpenAPI document itself returns 401 to this account, while the
    # instruments endpoint was verified successfully. The quote route is:
    # GET /v1/instruments/{ref}/quote, where ref accepts TSETMC insCode.
    return (
        "/instruments/{ref}/quote",
        {},
        [],
        [("path", "ref", "ins_code")],
    )

def discover_quote_operation(spec):
    paths = spec.get("paths", {})
    candidates = []
    for path, path_item in paths.items():
        if "quote" not in path.lower():
            continue
        operation = path_item.get("get")
        if not isinstance(operation, dict):
            continue
        params = []
        for raw in path_item.get("parameters", []) + operation.get("parameters", []):
            params.append(resolve_ref(raw, spec))
        path_names = re.findall(r"{([^}]+)}", path)
        identifiers = []
        for name in path_names:
            key = name.lower().replace("-", "_")
            if key in IDENTIFIER_FIELDS:
                identifiers.append(("path", name, IDENTIFIER_FIELDS[key]))
        for param in params:
            name = str(param.get("name", ""))
            key = name.lower().replace("-", "_")
            if key in IDENTIFIER_FIELDS:
                identifiers.append((param.get("in", "query"), name, IDENTIFIER_FIELDS[key]))
        if not identifiers:
            continue
        # Prefer explicit instrument paths and explicit ins_code/instrument_id.
        score = (100 if "instrument" in path.lower() else 0)
        score += 20 if any(x[2] == "ins_code" for x in identifiers) else 0
        score += 10 if any(x[2] == "instrument_id" for x in identifiers) else 0
        candidates.append((score, path, operation, params, identifiers))
    if not candidates:
        raise RuntimeError("OpenAPI did not expose a GET quote route with a recognized instrument identifier")
    candidates.sort(key=lambda item: item[0], reverse=True)
    best = candidates[0]
    if len(candidates) > 1 and candidates[0][0] == candidates[1][0] and candidates[0][1] != candidates[1][1]:
        raise RuntimeError("OpenAPI exposes multiple equally ranked quote routes; refusing to guess")
    return best[1], best[2], best[3], best[4]

def build_request(path, operation, params, identifiers, instrument):
    url_path = path
    query = {}
    used = set()
    for location, name, field in identifiers:
        value = instrument.get(field)
        if not value:
            continue
        if location == "path":
            url_path = url_path.replace("{" + name + "}", quote(str(value), safe=""))
        else:
            query[name] = value
        used.add((location, name))
        break
    if not used:
        raise RuntimeError("No usable mapped identifier for selected quote operation")

    # Supply documented required non-identifier query parameters only when a
    # default is absent and a safe schema enum/default exists.
    for param in params:
        if param.get("in") != "query" or not param.get("required"):
            continue
        name = str(param.get("name", ""))
        if name in query:
            continue
        schema = param.get("schema", {})
        if "default" in schema:
            query[name] = schema["default"]
        elif isinstance(schema.get("enum"), list) and schema["enum"]:
            query[name] = schema["enum"][0]
        else:
            raise RuntimeError(f"Required quote parameter '{name}' has no safe default or enum")
    return f"{BASE_URL}{url_path}", query

def retry_get(url, params):
    for attempt in range(4):
        response = session.get(url, params=params, timeout=30)
        if response.status_code != 429 or attempt == 3:
            return response
        retry_after = response.headers.get("Retry-After", "").strip()
        try:
            wait = max(1, min(int(retry_after), 300))
        except ValueError:
            wait = 30 * (attempt + 1)
        print(f"HTTP 429; waiting {wait}s before retry {attempt + 1}/3")
        time.sleep(wait)

def find_price_fields(value, prefix=""):
    found = []
    price_words = ("price", "last", "close", "trade", "nav", "value", "best")
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            key_lower = str(key).lower()
            if any(word in key_lower for word in price_words) and isinstance(child, (int, float, str)):
                found.append({"field": path, "value": child})
            elif isinstance(child, (dict, list)):
                found.extend(find_price_fields(child, path))
    elif isinstance(value, list):
        for index, child in enumerate(value[:10]):
            if isinstance(child, (dict, list)):
                found.extend(find_price_fields(child, f"{prefix}[{index}]"))
    return found[:30]

try:
    route, operation, params, identifiers = discover_quote_operation()
except Exception as exc:
    raise SystemExit(f"Could not configure documented ROSHA quote endpoint: {type(exc).__name__}: {exc}")

print(f"Discovered quote route: GET {route}")
results = []
for index, (symbol, instrument) in enumerate(instruments.items(), start=1):
    item = {
        "symbol": symbol,
        "ins_code": instrument.get("ins_code"),
        "instrument_id": instrument.get("instrument_id"),
        "active": instrument.get("active"),
        "mapping_status": instrument.get("status"),
    }
    try:
        url, query = build_request(route, operation, params, identifiers, instrument)
        response = retry_get(url, query)
        item["http_status"] = response.status_code
        if response.status_code == 200:
            try:
                payload = response.json()
            except ValueError:
                item["result"] = "invalid_json"
                item["response_excerpt"] = response.text[:500]
            else:
                item["result"] = "quote_payload_received" if payload not in (None, {}, []) else "empty_payload"
                item["response"] = payload
                item["detected_price_fields"] = find_price_fields(payload)
                item["top_level_fields"] = list(payload.keys())[:60] if isinstance(payload, dict) else None
        else:
            item["result"] = "http_error"
            item["response_excerpt"] = response.text[:500]
    except Exception as exc:
        item["result"] = "request_error"
        item["error"] = f"{type(exc).__name__}: {exc}"
    results.append(item)
    print(f"[{index}/35] {symbol}: {item.get('http_status', 'ERR')} / {item['result']}")
    time.sleep(1.5)

counts = {}
for item in results:
    key = item["result"]
    counts[key] = counts.get(key, 0) + 1

report = {
    "source": "ROSHA Market Data API",
    "tested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "endpoint": route,
    "method": "GET",
    "requested_count": len(instruments),
    "completed_count": len(results),
    "result_counts": counts,
    "symbols_with_quote_payload": [x["symbol"] for x in results if x["result"] == "quote_payload_received"],
    "symbols_with_detected_price_fields": [x["symbol"] for x in results if x.get("detected_price_fields")],
    "symbols_needing_price_verification": [x["symbol"] for x in results if x["mapping_status"] == "needs_price_verification"],
    "portfolio_data_modified": False,
    "production_price_feed_switched": False,
    "results": results,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
summary = {k: v for k, v in report.items() if k != "results"}
summary["results"] = [
    {
        "symbol": x["symbol"],
        "http_status": x.get("http_status"),
        "result": x["result"],
        "mapping_status": x["mapping_status"],
        "detected_price_fields": x.get("detected_price_fields", []),
        "error": x.get("error"),
        "response_excerpt": x.get("response_excerpt"),
    }
    for x in results
]
SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))
if len(results) != len(instruments):
    raise SystemExit("Quote test incomplete; inspect uploaded artifact.")

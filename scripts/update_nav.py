#!/usr/bin/env python3
"""Fetch BrsApi ETF issue/redemption NAV values for AGE watchlist symbols."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = json.loads((ROOT / "data/portfolio_symbols.json").read_text(encoding="utf-8"))
OUT = ROOT / "data/nav.json"
API_KEY = os.getenv("BRSAPI_KEY", "").strip()
URL = "https://Api.BrsApi.ir/Tsetmc/Nav.php"
HEADERS = {"User-Agent": "AGE-Portfolio-Monitor/2.0", "Accept": "application/json"}

if not API_KEY:
    raise SystemExit("Missing BRSAPI_KEY repository secret")

previous = {}
if OUT.exists():
    try:
        previous = json.loads(OUT.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            raise ValueError("Previous NAV snapshot is not a JSON object")
    except Exception as exc:
        raise SystemExit(f"Previous NAV snapshot is invalid; refusing to overwrite it: {exc}")

def extract_record(payload):
    """Accept either a single NAV object or common API list/object wrappers."""
    if isinstance(payload, list):
        for row in payload:
            if isinstance(row, dict) and any(k.lower() in ("psubtran", "predtran") for k in row):
                return row
        return None
    if not isinstance(payload, dict):
        return None
    lowered = {str(k).lower(): v for k, v in payload.items()}
    if "psubtran" in lowered or "predtran" in lowered:
        return payload
    for key in ("data", "nav", "result", "items", "rows", "records"):
        if key in lowered:
            found = extract_record(lowered[key])
            if found is not None:
                return found
    return None

def get_value(row, key):
    for k, value in row.items():
        if str(k).lower() == key.lower():
            return value
    return None

def as_number(value):
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "").replace("٬", "").strip())
    except (TypeError, ValueError):
        return None

old_symbols = previous.get("symbols", {}) if isinstance(previous.get("symbols"), dict) else {}
now = datetime.now(timezone.utc).isoformat(timespec="seconds")
results = {}
success = 0
failed = []
failed_status_codes = []

for symbol in SYMBOLS:
    try:
        response = requests.get(
            URL, params={"key": API_KEY, "l18": symbol},
            headers=HEADERS, timeout=30
        )
        response.raise_for_status()
        payload = response.json()
        row = extract_record(payload)
        if row is None:
            # An empty/non-NAV response is expected for ordinary shares and is not a NAV value.
            results[symbol] = {
                "status": "not_available",
                "message": "برای این نماد داده NAV در پاسخ API وجود ندارد.",
                "checkedAt": now,
                "history": old_symbols.get(symbol, {}).get("history", [])
                    if isinstance(old_symbols.get(symbol), dict) else [],
            }
            success += 1
            print(f"NAV {symbol}: no NAV record (possibly not an ETF)")
            continue

        date = get_value(row, "date")
        time = get_value(row, "time")
        issue = as_number(get_value(row, "psubtran"))
        redemption = as_number(get_value(row, "predtran"))
        if issue is None and redemption is None:
            raise RuntimeError("NAV record did not contain numeric psubtran/predtran")

        snapshot = {
            "date": date,
            "time": time,
            "navIssue": issue,
            "navRedemption": redemption,
            "source": "BrsApi TSETMC Nav API",
        }
        old_entry = old_symbols.get(symbol, {})
        history = old_entry.get("history", []) if isinstance(old_entry, dict) else []
        history = [x for x in history if isinstance(x, dict)]
        identity = (str(date), str(time))
        if not any((str(x.get("date")), str(x.get("time"))) == identity for x in history):
            history.append(snapshot)
        history = history[-60:]

        results[symbol] = {
            "status": "updated",
            **snapshot,
            "checkedAt": now,
            "history": history,
        }
        success += 1
        print(f"NAV {symbol}: issue={issue}, redemption={redemption}, date={date} {time}")
    except Exception as exc:
        failed.append(symbol)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        failed_status_codes.append(status_code)
        old = old_symbols.get(symbol)
        if isinstance(old, dict):
            results[symbol] = {
                **old,
                "stale": True,
                "lastFetchError": str(exc),
                "status": "دریافت جدید ناموفق؛ آخرین NAV معتبر حفظ شد.",
            }
        else:
            results[symbol] = {
                "status": "error",
                "checkedAt": now,
                "history": [],
                "lastFetchError": str(exc),
            }
        print(f"NAV warning for {symbol}: {exc}")

if success == 0:
    if failed_status_codes and all(code == 402 for code in failed_status_codes):
        print("NAV API returned HTTP 402 for every symbol (subscription/payment required). Previous nav.json was preserved; continuing workflow without fresh NAV data.")
        raise SystemExit(0)
    raise SystemExit("NAV API failed for every symbol; previous nav.json was preserved")

result = {
    "source": "BrsApi TSETMC Nav API",
    "sourceUrl": URL,
    "updatedAt": now,
    "requestedCount": len(SYMBOLS),
    "checkedCount": success,
    "failedSymbols": failed,
    "symbols": results,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
tmp = OUT.with_suffix(".tmp")
tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
tmp.replace(OUT)
print(f"Updated NAV data: checked {success}/{len(SYMBOLS)} symbols; failures={len(failed)}")

#!/usr/bin/env python3
"""Fetch current major-shareholder snapshots for AGE watchlist symbols."""
import json
import os
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = json.loads((ROOT / "data/portfolio_symbols.json").read_text(encoding="utf-8"))
OUT = ROOT / "data/shareholders.json"
API_KEY = os.getenv("BRSAPI_KEY", "").strip()
URL = "https://Api.BrsApi.ir/Tsetmc/Shareholder.php"
HEADERS = {"User-Agent": "AGE-Portfolio-Monitor/2.0", "Accept": "application/json"}

if not API_KEY:
    raise SystemExit("Missing BRSAPI_KEY repository secret")

previous = {}
if OUT.exists():
    try:
        previous = json.loads(OUT.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            raise ValueError("Previous snapshot is not a JSON object")
    except Exception as exc:
        raise SystemExit(f"Previous shareholder snapshot is invalid; refusing to overwrite: {exc}")

def norm(value):
    value = unicodedata.normalize("NFKC", str(value or "")).strip()
    return value.replace("ي", "ی").replace("ك", "ک").replace("\u200c", "").replace(" ", "")

def records_from(payload):
    if isinstance(payload, list):
        return payload if all(isinstance(x, dict) for x in payload) else None
    if isinstance(payload, dict):
        for key in ("data", "shareholders", "shareholder", "result", "items", "rows", "records"):
            if key in payload:
                found = records_from(payload[key])
                if found is not None:
                    return found
        # Some APIs return a single record object or a keyed collection.
        if any(k in payload for k in ("name", "volume", "percent")):
            return [payload]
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
failed = []
failed_status_codes = []

for symbol in SYMBOLS:
    try:
        response = requests.get(
            URL, params={"key": API_KEY, "l18": symbol},
            headers=HEADERS, timeout=35
        )
        response.raise_for_status()
        payload = response.json()
        rows = records_from(payload)
        if rows is None:
            raise RuntimeError("Unrecognized Shareholder API response structure")

        old_entry = old_symbols.get(symbol, {})
        old_rows = old_entry.get("items", []) if isinstance(old_entry, dict) else []
        old_by_name = {norm(x.get("name")): x for x in old_rows if isinstance(x, dict) and norm(x.get("name"))}
        current_names = set()
        items = []

        for row in rows:
            name = str(row.get("name") or "").strip()
            key = norm(name)
            if key:
                current_names.add(key)
            volume = as_number(row.get("volume"))
            prior = old_by_name.get(key, {})
            prior_volume = as_number(prior.get("volume"))
            delta = (volume - prior_volume) if volume is not None and prior_volume is not None else None
            item = {
                "name": name or None,
                "volume": volume,
                "percent": as_number(row.get("percent")),
                "change": row.get("change"),
                "previousVolume": prior_volume,
                "volumeDelta": delta,
                "isNew": bool(key and key not in old_by_name),
            }
            items.append(item)

        removed = [
            {"name": old_by_name[k].get("name"), "previousVolume": as_number(old_by_name[k].get("volume"))}
            for k in old_by_name if k not in current_names
        ]
        items.sort(key=lambda x: (x["percent"] is not None, x["percent"] or -1), reverse=True)
        results[symbol] = {
            "status": "updated",
            "snapshotAt": now,
            "count": len(items),
            "items": items,
            "removedShareholders": removed,
        }
        print(f"Shareholders {symbol}: {len(items)} record(s), {len(removed)} removed")
    except Exception as exc:
        failed.append(symbol)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        failed_status_codes.append(status_code)
        old = old_symbols.get(symbol)
        if isinstance(old, dict):
            results[symbol] = {
                **old, "stale": True,
                "lastFetchError": str(exc),
                "status": "دریافت جدید ناموفق؛ آخرین snapshot معتبر حفظ شد.",
            }
        else:
            results[symbol] = {
                "status": "error", "snapshotAt": now,
                "count": 0, "items": [], "removedShareholders": [],
                "lastFetchError": str(exc),
            }
        print(f"Shareholder warning for {symbol}: {exc}")

successful = len(SYMBOLS) - len(failed)
if successful == 0:
    if failed_status_codes and all(code == 402 for code in failed_status_codes):
        print("Shareholder API returned HTTP 402 for every symbol (subscription/payment required). Previous shareholders.json was preserved; continuing workflow without fresh shareholder data.")
        raise SystemExit(0)
    raise SystemExit("Shareholder API failed for every symbol; previous file preserved")

result = {
    "source": "BrsApi TSETMC Shareholder API",
    "sourceUrl": URL,
    "updatedAt": now,
    "requestedCount": len(SYMBOLS),
    "successfulCount": successful,
    "failedSymbols": failed,
    "symbols": results,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
tmp = OUT.with_suffix(".tmp")
tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
tmp.replace(OUT)
print(f"Updated shareholder snapshot: {successful}/{len(SYMBOLS)} symbols")

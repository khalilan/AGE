#!/usr/bin/env python3
"""Fetch recent Codal announcements for AGE's held symbols via BrsApi."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = json.loads((ROOT / "data/portfolio_symbols.json").read_text(encoding="utf-8"))
OUT = ROOT / "data/codal.json"
API_KEY = os.getenv("BRSAPI_KEY", "").strip()
URL = "https://api.brsapi.ir/Codal/v2/Announcement.php"
HEADERS = {
    "User-Agent": "AGE-Portfolio-Monitor/2.0 (+https://khalilan.github.io/AGE/)",
    "Accept": "application/json",
}

if not API_KEY:
    raise SystemExit("Missing BRSAPI_KEY repository secret")

previous = {}
if OUT.exists():
    try:
        previous = json.loads(OUT.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            raise ValueError("Previous Codal snapshot is not an object")
    except Exception as exc:
        raise SystemExit(f"Previous Codal snapshot is invalid; refusing to overwrite it: {exc}")

def find_records(payload):
    """Find the announcement array without assuming undocumented response wrappers."""
    if isinstance(payload, list):
        if all(isinstance(x, dict) for x in payload):
            return True, payload
        return False, []
    if not isinstance(payload, dict):
        return False, []
    preferred = ("data", "announcements", "announcement", "result", "items", "rows", "records")
    for key in preferred:
        if key in payload:
            found, rows = find_records(payload[key])
            if found:
                return True, rows
    for value in payload.values():
        if isinstance(value, list):
            found, rows = find_records(value)
            if found:
                return True, rows
    return False, []

def text_value(row, *keys):
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None

now = datetime.now(timezone.utc).isoformat(timespec="seconds")
announcements = {}
failed_symbols = []
failed_status_codes = []
total = 0

for symbol in SYMBOLS:
    try:
        response = requests.get(
            URL,
            params={"key": API_KEY, "l18": symbol, "page": 1},
            headers=HEADERS,
            timeout=35,
        )
        response.raise_for_status()
        payload = response.json()
        found, rows = find_records(payload)
        if not found:
            raise RuntimeError("Response did not contain a recognizable announcement list")

        normalized = []
        for row in rows:
            item = dict(row)
            item["symbol"] = symbol
            item["title"] = text_value(row, "title", "announcement_title", "subject")
            item["dateSend"] = text_value(row, "date_send", "dateSend")
            item["datePublish"] = text_value(row, "date_publish", "datePublish")
            item["dateTitle"] = text_value(row, "date_title", "dateTitle")
            item["companyName"] = text_value(row, "l30", "company_name", "companyName")
            normalized.append(item)

        announcements[symbol] = {
            "status": "updated",
            "fetchedAt": now,
            "page": 1,
            "count": len(normalized),
            "items": normalized,
        }
        total += len(normalized)
        print(f"Codal {symbol}: {len(normalized)} announcement(s)")
    except Exception as exc:
        failed_symbols.append(symbol)
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        failed_status_codes.append(status_code)
        old = previous.get("symbols", {}).get(symbol)
        if isinstance(old, dict):
            announcements[symbol] = {
                **old,
                "stale": True,
                "status": "دریافت جدید ناموفق؛ آخرین داده معتبر حفظ شده است.",
                "lastFetchError": str(exc),
            }
        else:
            announcements[symbol] = {
                "status": "error",
                "fetchedAt": now,
                "count": 0,
                "items": [],
                "lastFetchError": str(exc),
            }
        print(f"Codal warning for {symbol}: {exc}")

successful = len(SYMBOLS) - len(failed_symbols)
if successful == 0:
    if failed_status_codes and all(code == 402 for code in failed_status_codes):
        print("Codal API returned HTTP 402 for every symbol (subscription/payment required). Previous codal.json was preserved; continuing workflow without fresh Codal data.")
        raise SystemExit(0)
    raise SystemExit("Codal API failed for every symbol; previous codal.json was preserved")

result = {
    "source": "BrsApi Codal Announcement API",
    "sourceUrl": "https://api.brsapi.ir/Codal/v2/Announcement.php",
    "updatedAt": now,
    "requestedCount": len(SYMBOLS),
    "successfulCount": successful,
    "failedSymbols": failed_symbols,
    "totalAnnouncements": total,
    "pageSize": 20,
    "symbols": announcements,
}

OUT.parent.mkdir(parents=True, exist_ok=True)
tmp = OUT.with_suffix(".tmp")
tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
tmp.replace(OUT)
print(f"Updated Codal snapshot: {successful}/{len(SYMBOLS)} symbols; {total} announcement(s)")

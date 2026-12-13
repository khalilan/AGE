#!/usr/bin/env python3
"""Fetch TSETMC symbols from BrsApi and publish only the AGE portfolio watchlist."""
import json, os, sys, unicodedata
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = json.loads((ROOT / "data/portfolio_symbols.json").read_text(encoding="utf-8"))
API_KEY = os.environ.get("BRSAPI_KEY", "").strip()
if not API_KEY:
    raise SystemExit("Missing BRSAPI_KEY repository secret")

URL = "https://Api.BrsApi.ir/Tsetmc/AllSymbols.php"

def norm(value):
    value = unicodedata.normalize("NFKC", str(value or "")).strip()
    return value.replace("ي", "ی").replace("ك", "ک").replace("\u200c", "").replace(" ", "").upper()

def number(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        value = value.replace(",", "").replace("٬", "").replace("٫", ".").strip()
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}
response = requests.get(URL, params={"key": API_KEY, "type": 1}, headers=headers, timeout=40)
response.raise_for_status()
payload = response.json()
if isinstance(payload, dict):
    rows = payload.get("data") or payload.get("symbols") or payload.get("result") or []
else:
    rows = payload
if not isinstance(rows, list):
    raise RuntimeError("Unexpected API response: expected a list of symbols")

wanted = {norm(s): s for s in SYMBOLS}
matched = {}
for row in rows:
    if not isinstance(row, dict):
        continue
    ticker = norm(row.get("l30") or row.get("symbol") or row.get("ticker"))
    if ticker not in wanted:
        continue
    symbol = wanted[ticker]
    matched[symbol] = {
        "symbol": symbol,
        "marketPrice": number(row.get("pc")),
        "dailyPct": number(row.get("pcp")),
        "tvol": number(row.get("tvol")),
        "buyIVolume": number(row.get("Buy_I_Volume")),
        "sellNVolume": number(row.get("Sell_N_Volume")),
    }

if not matched:
    raise RuntimeError("API returned zero matching AGE symbols; existing market.json was not changed")

missing = [s for s in SYMBOLS if s not in matched]
result = {
    "source": "BrsApi / TSETMC AllSymbols",
    "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "requestedCount": len(SYMBOLS),
    "matchedCount": len(matched),
    "missingSymbols": missing,
    "symbols": matched,
}
out = ROOT / "data/market.json"
out.parent.mkdir(parents=True, exist_ok=True)
tmp = out.with_suffix(".tmp")
tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
tmp.replace(out)
print(f"Updated {len(matched)}/{len(SYMBOLS)} symbols; missing: {', '.join(missing) if missing else 'none'}")

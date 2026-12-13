#!/usr/bin/env python3
"""Update digital assets and US-listed ANT for AGE dashboard."""
import json, os
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/digital_assets.json"
HEADERS = {"User-Agent": "AGE-Portfolio-Monitor/2.0 (+https://khalilan.github.io/AGE/)", "Accept": "application/json"}
assets = {
    "USDT": {"name": "تتر", "kind": "crypto", "provider": "CoinGecko", "id": "tether"},
    "XAUT": {"name": "تترگلد", "kind": "crypto", "provider": "CoinGecko", "id": "tether-gold"},
    "PAXG": {"name": "پکس گلد", "kind": "crypto", "provider": "CoinGecko", "id": "pax-gold"},
    "BTC": {"name": "بیت‌کوین", "kind": "crypto", "provider": "CoinGecko", "id": "bitcoin"},
    "LINK": {"name": "چین‌لینک", "kind": "crypto", "provider": "CoinGecko", "id": "chainlink"},
    "SOL": {"name": "سولانا", "kind": "crypto", "provider": "CoinGecko", "id": "solana"},
    "ETH": {"name": "اتریوم", "kind": "crypto", "provider": "CoinGecko", "id": "ethereum"},
    "USOon": {"name": "صندوق نفت USO (توکنیزه‌شده)", "kind": "tokenized-etf", "provider": "CoinMarketCap public endpoint", "id": "39250"},
    "ANT": {"name": "Anthropic", "kind": "us-stock", "provider": "Yahoo Finance chart", "id": "ANT"},
}
result = {"source": "CoinGecko / CoinMarketCap / Yahoo Finance", "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "assets": {}, "fx": {"usdToIrr": None, "source": "open.er-api.com", "updatedAt": None}}
try:
    fx_response = requests.get("https://open.er-api.com/v6/latest/USD", headers=HEADERS, timeout=25)
    fx_response.raise_for_status()
    fx_data = fx_response.json()
    irr = (fx_data.get("rates") or {}).get("IRR")
    if irr:
        result["fx"] = {"usdToIrr": float(irr), "source": "ExchangeRate-API (open.er-api.com)",
                        "updatedAt": fx_data.get("time_last_update_utc"), "nextUpdate": fx_data.get("time_next_update_utc")}
except Exception as exc:
    print("USD/IRR FX update warning:", exc)
# ArzDigital: one batched request for USD and local gold benchmarks.
# Configure ARZDIGITAL_API_KEY as a GitHub Actions repository secret.
arz_key = os.getenv("ARZDIGITAL_API_KEY", "").strip()
if arz_key:
    try:
        response = requests.get(
            "https://api.arzdigital.com/v1/prices",
            headers={"X-API-Key": arz_key, **HEADERS},
            params={"slugs": "united-states-dollar,gold-gerami-18,emami-gold"},
            timeout=20,
        )
        response.raise_for_status()
        print("ArzDigital credits charged:", response.headers.get("X-Credits-Charged", "not supplied"))
        print("ArzDigital credits remaining:", response.headers.get("X-Credits-Remaining", "not supplied"))
        arz_payload = response.json()

        def walk_records(node):
            if isinstance(node, dict):
                yield node
                for value in node.values():
                    yield from walk_records(value)
            elif isinstance(node, list):
                for value in node:
                    yield from walk_records(value)

        records = list(walk_records(arz_payload))
        def record_for(slug):
            for item in records:
                text = " ".join(str(item.get(k, "")) for k in ("slug", "symbol", "id", "name", "title")).lower()
                if slug in text:
                    return item
            return None

        def price_value(item):
            if not item:
                return None, None
            for key in ("price_irr", "priceIRR", "irr", "price_toman", "priceToman",
                        "toman", "price", "value", "rate", "lastPrice"):
                value = item.get(key)
                if isinstance(value, (int, float)):
                    unit = "IRR" if "irr" in key.lower() else "IRT" if "toman" in key.lower() else None
                    return float(value), unit
            return None, None

        usd_row = record_for("united-states-dollar")
        usd_price, usd_unit = price_value(usd_row)
        if usd_price is not None:
            if usd_unit == "IRT":
                usd_price *= 10
            result["fx"] = {
                "usdToIrr": usd_price,
                "source": "ArzDigital API",
                "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "unitDetected": usd_unit or "API native price field; verify account documentation",
                "creditsCharged": response.headers.get("X-Credits-Charged"),
                "creditsRemaining": response.headers.get("X-Credits-Remaining"),
            }

        gold_rows = {}
        for slug, key, label in (
            ("gold-gerami-18", "gold18k", "طلای ۱۸ عیار (گرمی)"),
            ("emami-gold", "goldEmami", "سکه امامی"),
        ):
            row = record_for(slug)
            value, unit = price_value(row)
            if value is not None:
                gold_rows[key] = {
                    "name": label, "price": value, "unit": unit or "API native unit",
                    "slug": slug, "source": "ArzDigital API",
                    "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
        if gold_rows:
            result["localBenchmarks"] = gold_rows
        result["arzdigital"] = {
            "status": "updated",
            "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "creditsCharged": response.headers.get("X-Credits-Charged"),
            "creditsRemaining": response.headers.get("X-Credits-Remaining"),
            "requestedSlugs": ["united-states-dollar", "gold-gerami-18", "emami-gold"],
        }
    except Exception as exc:
        print("ArzDigital batch update warning:", exc)
        result["arzdigital"] = {"status": "error", "message": str(exc)}
else:
    print("ArzDigital skipped: ARZDIGITAL_API_KEY secret is not configured.")
    result["arzdigital"] = {"status": "not_configured",
        "message": "Add ARZDIGITAL_API_KEY to GitHub Actions repository secrets."}

ids = ",".join(v["id"] for k,v in assets.items() if v["provider"] == "CoinGecko")
try:
    headers = dict(HEADERS)
    if os.getenv("COINGECKO_API_KEY"):
        headers["x-cg-demo-api-key"] = os.environ["COINGECKO_API_KEY"].strip()
    r = requests.get("https://api.coingecko.com/api/v3/simple/price",
        params={"ids": ids, "vs_currencies": "usd", "include_market_cap": "true",
                "include_24hr_vol": "true", "include_24hr_change": "true", "include_last_updated_at": "true"},
        headers=headers, timeout=30)
    r.raise_for_status()
    cg = r.json()
    for symbol, meta in assets.items():
        if meta["provider"] != "CoinGecko": continue
        q = cg.get(meta["id"], {})
        if "usd" in q:
            result["assets"][symbol] = {"symbol":symbol,"name":meta["name"],"kind":meta["kind"],
                "price":q.get("usd"),"currency":"USD","change24h":q.get("usd_24h_change"),
                "marketCap":q.get("usd_market_cap"),"volume24h":q.get("usd_24h_vol"),
                "updatedAt":datetime.fromtimestamp(q["last_updated_at"],timezone.utc).isoformat() if q.get("last_updated_at") else None,
                "source":"CoinGecko","sourceUrl":"https://www.coingecko.com/"}
except Exception as exc:
    print("CoinGecko update warning:", exc)

# If CoinGecko is rate-limited or requires a key, use Binance public spot tickers.
if not any(result["assets"].get(s, {}).get("price") is not None for s in ("USDT","XAUT","PAXG","BTC","LINK","SOL","ETH")):
    pairs = {"USDT":"USDTUSDC","XAUT":"XAUTUSDT","PAXG":"PAXGUSDT","BTC":"BTCUSDT",
             "LINK":"LINKUSDT","SOL":"SOLUSDT","ETH":"ETHUSDT"}
    try:
        r = requests.get("https://api.binance.com/api/v3/ticker/24hr",
            params={"symbols": json.dumps(list(pairs.values()), separators=(",",":"))},
            headers=HEADERS, timeout=25)
        r.raise_for_status()
        rows = {x.get("symbol"):x for x in r.json()}
        for symbol, pair in pairs.items():
            q = rows.get(pair)
            if q and q.get("lastPrice") is not None:
                result["assets"][symbol] = {"symbol":symbol,"name":assets[symbol]["name"],
                    "kind":"crypto","price":float(q["lastPrice"]),"currency":"USD",
                    "change24h":float(q["priceChangePercent"]),"marketCap":None,
                    "volume24h":float(q["quoteVolume"]) if q.get("quoteVolume") else None,
                    "updatedAt":result["updatedAt"],"source":"Binance Spot API",
                    "sourceUrl":"https://www.binance.com/en/markets/overview"}
    except Exception as exc:
        print("Binance fallback warning:", exc)

# USOon: CoinMarketCap's public/keyless simple-price endpoint (asset ID 39250).
try:
    r = requests.get("https://pro-api.coinmarketcap.com/public-api/v2/simple/price",
        params={"id":"39250","convert":"USD"}, headers=HEADERS, timeout=25)
    r.raise_for_status()
    root = r.json().get("data", {})
    item = root.get("39250") or root.get(39250) or {}
    quote = (item.get("quote") or {}).get("USD", {})
    if quote.get("price") is not None:
        result["assets"]["USOon"] = {"symbol":"USOon","name":assets["USOon"]["name"],"kind":"tokenized-etf",
            "price":quote.get("price"),"currency":"USD","change24h":quote.get("percent_change_24h"),
            "marketCap":quote.get("market_cap"),"volume24h":quote.get("volume_24h"),
            "updatedAt":quote.get("last_updated"),"source":"CoinMarketCap","sourceUrl":"https://app.ondo.finance/assets/usoon"}
except Exception as exc:
    print("USOon update warning:", exc)

# Anthropic is a Nasdaq-listed share under ANT, not a cryptocurrency.
try:
    r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/ANT",
        params={"range":"5d","interval":"1d"}, headers=HEADERS, timeout=25)
    r.raise_for_status()
    chart = r.json()["chart"]["result"][0]
    meta = chart.get("meta", {})
    price = meta.get("regularMarketPrice")
    if price is not None:
        result["assets"]["ANT"] = {"symbol":"ANT","name":"Anthropic","kind":"us-stock","price":price,
            "currency":meta.get("currency","USD"),"change24h":None,"marketCap":None,"volume24h":None,
            "updatedAt":datetime.fromtimestamp(meta["regularMarketTime"],timezone.utc).isoformat() if meta.get("regularMarketTime") else None,
            "source":"Yahoo Finance","sourceUrl":"https://finance.yahoo.com/quote/ANT/"}
except Exception as exc:
    print("ANT update warning:", exc)

for symbol, meta in assets.items():
    result["assets"].setdefault(symbol, {"symbol":symbol,"name":meta["name"],"kind":meta["kind"],
        "price":None,"currency":"USD","change24h":None,"marketCap":None,"volume24h":None,
        "updatedAt":None,"source":meta["provider"],"sourceUrl":None,"status":"داده در دسترس نیست"})

if not any(v.get("price") is not None for v in result["assets"].values()):
    raise SystemExit("No digital asset prices were retrieved; previous file was preserved.")
tmp = OUT.with_suffix(".tmp")
tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
tmp.replace(OUT)
print("Updated digital assets:", ", ".join(k for k,v in result["assets"].items() if v.get("price") is not None))

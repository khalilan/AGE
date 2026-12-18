#!/usr/bin/env python3
"""Update digital assets and US-listed ANT for AGE dashboard."""
import json, os
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/digital_assets.json"
HEADERS = {"User-Agent": "AGE-Portfolio-Monitor/2.0 (+https://khalilan.github.io/AGE/)", "Accept": "application/json"}
previous = {}
if OUT.exists():
    previous = json.loads(OUT.read_text(encoding="utf-8"))
    if not isinstance(previous, dict):
        raise SystemExit("Previous digital asset snapshot has an invalid structure; refusing to overwrite it.")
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
result = {"source": "CoinGecko / CoinMarketCap / Yahoo Finance", "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "assets": {}, "fx": {"usdToIrr": None, "source": "ArzDigital API", "updatedAt": None}}
# ArzDigital: one batched request for USD, 18K gold and Emami coin.
# The API key is kept in GitHub Actions Secrets; never place it in client-side HTML.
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
        payload = response.json()
        print("ArzDigital credits charged:", response.headers.get("X-Credits-Charged", "not supplied"))
        print("ArzDigital credits remaining:", response.headers.get("X-Credits-Remaining", "not supplied"))

        def walk_records(node, path=()):
            if isinstance(node, dict):
                yield path, node
                for key, value in node.items():
                    yield from walk_records(value, path + (str(key).lower(),))
            elif isinstance(node, list):
                for index, value in enumerate(node):
                    yield from walk_records(value, path + (str(index),))

        records = list(walk_records(payload))
        def find_record(slug):
            for path, item in records:
                keys = " ".join(path + tuple(str(item.get(k, "")).lower() for k in
                    ("slug", "symbol", "id", "name", "title", "key")))
                if slug.lower() in keys:
                    return item
            return None

        def find_numeric_price(item):
            if not isinstance(item, dict):
                return None, None
            for key in ("price_irr", "priceIRR", "price_irt", "priceIRT",
                        "price_toman", "priceToman", "price", "value", "rate",
                        "last_price", "lastPrice", "current_price", "currentPrice"):
                value = item.get(key)
                if isinstance(value, (int, float)):
                    low = key.lower()
                    raw_unit = str(item.get("unit") or item.get("currency") or item.get("quote_currency") or "").upper()
                    unit = "IRR" if ("irr" in low or raw_unit in ("IRR", "RIAL", "ریال")) else (
                        "IRT" if ("toman" in low or "irt" in low or raw_unit in ("IRT", "TOMAN", "TOMANS", "تومان")) else None)
                    return float(value), unit
                if isinstance(value, dict):
                    for subkey in ("irr", "irt", "toman", "value", "amount"):
                        subvalue = value.get(subkey)
                        if isinstance(subvalue, (int, float)):
                            unit = "IRR" if subkey == "irr" else "IRT" if subkey in ("irt","toman") else None
                            return float(subvalue), unit
            return None, None

        def save_benchmark(slug, label):
            item = find_record(slug)
            value, unit = find_numeric_price(item)
            if value is None:
                print(f"ArzDigital: no numeric price parsed for {slug}; keys:",
                      list(item.keys()) if isinstance(item, dict) else "record not found")
                return None
            updated = (item.get("updatedAt") or item.get("updated_at") or item.get("timestamp")
                       or datetime.now(timezone.utc).isoformat(timespec="seconds"))
            return {
                "name": label, "price": value, "unit": unit or item.get("unit") or item.get("currency") or "API native unit",
                "slug": slug, "source": "ArzDigital API", "updatedAt": str(updated)
            }

        usd = save_benchmark("united-states-dollar", "دلار آمریکا")
        if usd and usd["unit"] in ("IRR", "IRT"):
            usd_value = usd["price"] * (10 if usd["unit"] == "IRT" else 1)
            result["fx"] = {
                "usdToIrr": usd_value, "source": "ArzDigital API",
                "updatedAt": usd["updatedAt"], "unitDetected": usd["unit"],
                "creditsCharged": response.headers.get("X-Credits-Charged"),
                "creditsRemaining": response.headers.get("X-Credits-Remaining"),
            }
        elif usd:
            print("ArzDigital USD unit is ambiguous; FX conversion is withheld rather than guessed.")
        benchmarks = {}
        for slug, key, label in (
            ("gold-gerami-18", "gold18k", "طلای ۱۸ عیار (هر گرم)"),
            ("emami-gold", "goldEmami", "سکه امامی"),
        ):
            item = save_benchmark(slug, label)
            if item:
                benchmarks[key] = item
        if benchmarks:
            result["localBenchmarks"] = benchmarks
        result["arzdigital"] = {
            "status": "updated" if usd or benchmarks else "unparsed",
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
    # CoinMarketCap may return data as either an ID-keyed object or a list.
    if isinstance(root, list):
        item = next(
            (row for row in root if isinstance(row, dict)
             and (str(row.get("id")) == "39250" or row.get("symbol") == "USOon")),
            root[0] if len(root) == 1 and isinstance(root[0], dict) else {},
        )
    elif isinstance(root, dict):
        item = root.get("39250") or root.get(39250) or {}
    else:
        item = {}
    raw_quote = item.get("quote") or {}
    if isinstance(raw_quote, list):
        quote = next(
            (row for row in raw_quote if isinstance(row, dict)
             and str(row.get("currency") or row.get("symbol") or "").upper() == "USD"),
            raw_quote[0] if len(raw_quote) == 1 and isinstance(raw_quote[0], dict) else {},
        )
    elif isinstance(raw_quote, dict):
        quote = raw_quote.get("USD") or raw_quote
    else:
        quote = {}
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

for symbol, current in result["assets"].items():
    old = previous.get("assets", {}).get(symbol, {})
    if current.get("price") is None and old.get("price") is not None:
        result["assets"][symbol] = {
            **old,
            "stale": True,
            "status": "قیمت تازه دریافت نشد؛ آخرین داده معتبر نمایش داده می‌شود.",
        }

old_fx = previous.get("fx", {})
if result["fx"].get("usdToIrr") is None and old_fx.get("usdToIrr") is not None:
    result["fx"] = {
        **old_fx,
        "stale": True,
        "status": "نرخ تازه دریافت نشد؛ آخرین نرخ معتبر نمایش داده می‌شود.",
    }

benchmarks = result.setdefault("localBenchmarks", {})
for key, old in previous.get("localBenchmarks", {}).items():
    if key not in benchmarks and old.get("price") is not None:
        benchmarks[key] = {
            **old,
            "stale": True,
            "status": "قیمت تازه دریافت نشد؛ آخرین داده معتبر نمایش داده می‌شود.",
        }

if not any(v.get("price") is not None for v in result["assets"].values()):
    raise SystemExit("No digital asset prices were retrieved; previous file was preserved.")
tmp = OUT.with_suffix(".tmp")
tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
tmp.replace(OUT)
print("Updated digital assets:", ", ".join(k for k,v in result["assets"].items() if v.get("price") is not None))

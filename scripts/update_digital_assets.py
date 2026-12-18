#!/usr/bin/env python3
"""Update digital assets and US-listed ANT for AGE dashboard."""
import json, os
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/digital_assets.json"
HEADERS = {"User-Agent": "AGE-Portfolio-Monitor/2.0 (+https://khalilan.github.io/AGE/)", "Accept": "application/json"}

def request_with_retry(url, *, params=None, headers=None, timeout=25, attempts=4):
    """Retry rate limits and transient provider failures without hiding final errors."""
    import time
    last_error = None
    for attempt in range(attempts):
        try:
            response = requests.get(url, params=params, headers=headers or HEADERS, timeout=timeout)
            if response.status_code == 429 or 500 <= response.status_code <= 599:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(60, max(1, int(float(retry_after)))) if retry_after else min(30, 2 ** attempt * 5)
                except (TypeError, ValueError):
                    delay = min(30, 2 ** attempt * 5)
                if attempt + 1 < attempts:
                    print(f"HTTP {response.status_code} from {url}; retrying in {delay}s (attempt {attempt + 1}/{attempts}).")
                    time.sleep(delay)
                    continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status == 429 or (isinstance(status, int) and 500 <= status <= 599):
                if attempt + 1 < attempts:
                    time.sleep(min(30, 2 ** attempt * 5))
                    continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError(f"Request failed after {attempts} attempts: {url}")


def binance_get(params, timeout=20):
    """Use Binance's public market-data mirror if the primary API is geo-blocked."""
    urls = (
        "https://api.binance.com/api/v3/ticker/24hr",
        "https://data-api.binance.vision/api/v3/ticker/24hr",
    )
    errors = []
    for url in urls:
        try:
            response = request_with_retry(url, params=params, headers=HEADERS, timeout=timeout)
            if url != urls[0]:
                print("Binance public market-data mirror succeeded.")
            return response
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            errors.append(f"{url}: HTTP {status or 'request error'}")
            if status not in (403, 451, 429, 500, 502, 503, 504):
                raise
    raise RuntimeError("Binance endpoints unavailable: " + "; ".join(errors))
previous = {}
if OUT.exists():
    previous = json.loads(OUT.read_text(encoding="utf-8"))
    if not isinstance(previous, dict):
        raise SystemExit("Previous digital asset snapshot has an invalid structure; refusing to overwrite it.")
assets = {
    "USDT": {"name": "تتر", "kind": "crypto", "provider": "Binance", "pair": "USDCUSDT", "fallbackId": "tether"},
    "XAUT": {"name": "تترگلد", "kind": "crypto", "provider": "Binance", "pair": "XAUTUSDT", "fallbackId": "tether-gold"},
    "PAXG": {"name": "پکس گلد", "kind": "crypto", "provider": "Binance", "pair": "PAXGUSDT", "fallbackId": "pax-gold"},
    "BTC": {"name": "بیت‌کوین", "kind": "crypto", "provider": "Binance", "pair": "BTCUSDT", "fallbackId": "bitcoin"},
    "LINK": {"name": "چین‌لینک", "kind": "crypto", "provider": "Binance", "pair": "LINKUSDT", "fallbackId": "chainlink"},
    "SOL": {"name": "سولانا", "kind": "crypto", "provider": "Binance", "pair": "SOLUSDT", "fallbackId": "solana"},
    "ETH": {"name": "اتریوم", "kind": "crypto", "provider": "Binance", "pair": "ETHUSDT", "fallbackId": "ethereum"},
    "USOon": {"name": "صندوق نفت USO (توکنیزه‌شده)", "kind": "tokenized-etf", "provider": "CoinMarketCap", "id": "39250"},
    "ANT": {"name": "Anthropic (Robinhood)", "kind": "tokenized-stock", "provider": "CoinMarketCap", "id": "42896", "robinhoodSymbol": "ANT"},
}
result = {"source": "Binance (primary) / CoinGecko (fallback) / CoinMarketCap (tokenized assets)", "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "assets": {}, "fx": {"usdToIrr": None, "source": "ArzDigital API", "updatedAt": None}}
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

# Binance is the sole primary market source for crypto spot quotes.
# Request each pair independently so one unlisted pair cannot invalidate the whole batch.
# Quotes are denominated in USDT; preserve the quote currency in the snapshot.
for symbol, meta in assets.items():
    if meta.get("kind") != "crypto" or not meta.get("pair") or symbol == "USDT":
        continue
    try:
        r = binance_get({"symbol": meta["pair"]}, timeout=20)
        r.raise_for_status()
        q = r.json()
        if q.get("lastPrice") is not None:
            result["assets"][symbol] = {
                "symbol": symbol, "name": meta["name"], "kind": "crypto",
                "price": float(q["lastPrice"]), "currency": "USDT", "quoteCurrency": "USDT",
                "change24h": float(q["priceChangePercent"]) if q.get("priceChangePercent") is not None else None,
                "marketCap": None, "volume24h": float(q["quoteVolume"]) if q.get("quoteVolume") else None,
                "updatedAt": result["updatedAt"], "source": "Binance Spot API",
                "sourceUrl": "https://www.binance.com/en/markets/overview"
            }
    except Exception as exc:
        print(f"Binance {symbol} ({meta['pair']}) warning:", exc)

# USDT/USD proxy from Binance's USDCUSDT market, with explicit quote provenance.
try:
    r = binance_get({"symbol": "USDCUSDT"}, timeout=20)
    r.raise_for_status()
    q = r.json()
    if q.get("lastPrice"):
        result["assets"]["USDT"] = {
            "symbol": "USDT", "name": assets["USDT"]["name"], "kind": "crypto",
            "price": 1 / float(q["lastPrice"]), "currency": "USD",
            "quoteCurrency": "USDC (inverse USDCUSDT)", "change24h": None,
            "marketCap": None, "volume24h": None, "updatedAt": result["updatedAt"],
            "source": "Binance Spot API", "sourceUrl": "https://www.binance.com/en/markets/overview"
        }
except Exception as exc:
    print("Binance USDT/USD proxy warning:", exc)

# CoinGecko is a fallback only for crypto assets missing from Binance.
missing_crypto = [symbol for symbol, meta in assets.items()
                  if meta.get("kind") == "crypto"
                  and result["assets"].get(symbol, {}).get("price") is None
                  and meta.get("fallbackId")]
if missing_crypto:
    ids = ",".join(assets[s]["fallbackId"] for s in missing_crypto)
    try:
        headers = dict(HEADERS)
        if os.getenv("COINGECKO_API_KEY"):
            headers["x-cg-demo-api-key"] = os.environ["COINGECKO_API_KEY"].strip()
        r = requests.get("https://api.coingecko.com/api/v3/simple/price",
            params={"ids": ids, "vs_currencies": "usd", "include_market_cap": "true",
                    "include_24hr_vol": "true", "include_24hr_change": "true",
                    "include_last_updated_at": "true"}, headers=headers, timeout=30)
        r.raise_for_status()
        cg = r.json()
        for symbol in missing_crypto:
            q = cg.get(assets[symbol]["fallbackId"], {})
            if q.get("usd") is not None:
                result["assets"][symbol] = {
                    "symbol": symbol, "name": assets[symbol]["name"], "kind": "crypto",
                    "price": q.get("usd"), "currency": "USD", "quoteCurrency": "USD",
                    "change24h": q.get("usd_24h_change"), "marketCap": q.get("usd_market_cap"),
                    "volume24h": q.get("usd_24h_vol"),
                    "updatedAt": datetime.fromtimestamp(q["last_updated_at"], timezone.utc).isoformat()
                        if q.get("last_updated_at") else None,
                    "source": "CoinGecko (Binance fallback)", "sourceUrl": "https://www.coingecko.com/"
                }
    except Exception as exc:
        print("CoinGecko fallback warning:", exc)

def fetch_cmc_asset(asset_id):
    """Read one CoinMarketCap keyless simple-price record without assuming object/list shape."""
    response = request_with_retry(
        "https://pro-api.coinmarketcap.com/public-api/v2/simple/price",
        params={"id": str(asset_id), "convert": "USD"}, headers=HEADERS, timeout=25, attempts=4)
    response.raise_for_status()
    payload = response.json()
    root = payload.get("data", {}) if isinstance(payload, dict) else {}
    if isinstance(root, list):
        item = next((x for x in root if isinstance(x, dict)
                     and str(x.get("id")) == str(asset_id)), root[0] if len(root) == 1 else {})
    elif isinstance(root, dict):
        item = root.get(str(asset_id)) or root.get(asset_id) or {}
        if not item and root.get("id") is not None:
            item = root
    else:
        item = {}
    quote = item.get("quote") or {}
    if isinstance(quote, list):
        quote = next((x for x in quote if isinstance(x, dict)
                      and str(x.get("currency") or x.get("symbol") or "").upper() == "USD"),
                     quote[0] if len(quote) == 1 else {})
    elif isinstance(quote, dict):
        quote = quote.get("USD") or quote
    else:
        quote = {}
    if not quote.get("price"):
        # Some CMC responses wrap records under an additional data/result key.
        # Search nested records by ID before treating the response as a valid empty quote.
        def walk(node):
            if isinstance(node, dict):
                yield node
                for value in node.values():
                    yield from walk(value)
            elif isinstance(node, list):
                for value in node:
                    yield from walk(value)
        candidates = list(walk(payload))
        matched = next((x for x in candidates
                        if str(x.get("id", "")) == str(asset_id) and isinstance(x.get("quote"), (dict, list))), None)
        if matched:
            item = matched
            quote = item.get("quote") or {}
            if isinstance(quote, list):
                quote = next((x for x in quote if isinstance(x, dict)
                              and str(x.get("currency") or x.get("symbol") or "").upper() == "USD"),
                             quote[0] if len(quote) == 1 else {})
            elif isinstance(quote, dict):
                quote = quote.get("USD") or quote
    return item, quote

# CoinMarketCap supplies tokenized ETF / tokenized stock quotes, including ANT.
for symbol in ("USOon", "ANT"):
    meta = assets[symbol]
    try:
        item, quote = fetch_cmc_asset(meta["id"])
        if quote.get("price") is not None:
            result["assets"][symbol] = {
                "symbol": symbol, "name": meta["name"], "kind": meta["kind"],
                "price": float(quote["price"]), "currency": "USD", "quoteCurrency": "USD",
                "change24h": quote.get("percent_change_24h"),
                "marketCap": quote.get("market_cap"), "volume24h": quote.get("volume_24h"),
                "updatedAt": quote.get("last_updated") or item.get("last_updated"),
                "source": "CoinMarketCap", "sourceUrl": (
                    "https://coinmarketcap.com/currencies/anthropic-robinhood/" if symbol == "ANT"
                    else "https://app.ondo.finance/assets/usoon")
            }
        else:
            print(f"CoinMarketCap {symbol}: response had no numeric USD quote; record keys={list(item.keys()) if isinstance(item, dict) else type(item).__name__}, quote keys={list(quote.keys()) if isinstance(quote, dict) else type(quote).__name__}.")
    except Exception as exc:
        print(f"CoinMarketCap {symbol} update warning:", exc)

# Robinhood official metadata validation for tokenized stock symbols.
try:
    r = requests.get("https://api.robinhood.com/rhj/assets", headers=HEADERS, timeout=25)
    r.raise_for_status()
    payload = r.json()
    rows = payload if isinstance(payload, list) else (
        payload.get("assets") or payload.get("results") or payload.get("data") or [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    rh_asset = next((x for x in rows if isinstance(x, dict)
                     and str(x.get("tokenSymbol") or x.get("symbol") or "").upper() == "ANT"), None)
    ant = result["assets"].setdefault("ANT", {
        "symbol": "ANT", "name": assets["ANT"]["name"], "kind": "tokenized-stock",
        "price": None, "currency": "USD", "change24h": None, "marketCap": None,
        "volume24h": None, "updatedAt": None, "source": "CoinMarketCap",
        "sourceUrl": "https://coinmarketcap.com/currencies/anthropic-robinhood/"
    })
    if rh_asset:
        ant["officialValidation"] = {
            "provider": "Robinhood Chain API", "status": "matched",
            "tokenSymbol": rh_asset.get("tokenSymbol") or rh_asset.get("symbol"),
            "tokenName": rh_asset.get("tokenName") or rh_asset.get("name"),
            "assetId": rh_asset.get("id"),
            "currentMultiplier": rh_asset.get("currentMultiplier"),
            "deployments": rh_asset.get("deployments"),
            "tradingCapabilities": rh_asset.get("tradingCapabilities")
        }
    else:
        ant["officialValidation"] = {
            "provider": "Robinhood Chain API", "status": "not_found",
            "message": "ANT was not present in the official Robinhood assets response."
        }
except Exception as exc:
    print("Robinhood official metadata validation warning:", exc)
    ant = result["assets"].setdefault("ANT", {
        "symbol": "ANT", "name": assets["ANT"]["name"], "kind": "tokenized-stock",
        "price": None, "currency": "USD", "change24h": None, "marketCap": None,
        "volume24h": None, "updatedAt": None, "source": "CoinMarketCap",
        "sourceUrl": "https://coinmarketcap.com/currencies/anthropic-robinhood/"
    })
    ant["officialValidation"] = {"provider": "Robinhood Chain API", "status": "unavailable"}

for symbol, meta in assets.items():
    result["assets"].setdefault(symbol, {"symbol":symbol,"name":meta["name"],"kind":meta["kind"],
        "price":None,"currency":"USD","change24h":None,"marketCap":None,"volume24h":None,
        "updatedAt":None,"source":meta["provider"],"sourceUrl":None,"status":"داده در دسترس نیست"})

for symbol, current in list(result["assets"].items()):
    old = previous.get("assets", {}).get(symbol, {})
    if current.get("price") is None and old.get("price") is not None:
        # Never carry a quote across asset classes or providers. In particular,
        # legacy ANT Yahoo Finance data is not a valid quote for Robinhood's tokenized ANT.
        same_kind = old.get("kind") == current.get("kind")
        old_source = str(old.get("source") or "")
        if current.get("kind") == "crypto":
            source_compatible = old_source in ("Binance Spot API", "CoinGecko (Binance fallback)")
        else:
            source_compatible = old_source == "CoinMarketCap"
        if same_kind and source_compatible:
            result["assets"][symbol] = {
                **old,
                "symbol": symbol,
                "name": current.get("name") or old.get("name"),
                "kind": current.get("kind"),
                "stale": True,
                "status": "قیمت تازه دریافت نشد؛ آخرین داده معتبر همان منبع نمایش داده می‌شود.",
            }
        else:
            current["stale"] = False
            current["status"] = "قیمت تازه دریافت نشد؛ داده منبع قبلی به دلیل تفاوت نوع دارایی یا منبع نمایش داده نمی‌شود."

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

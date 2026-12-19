#!/usr/bin/env python3
"""Fetch BrsApi/TSETMC data and publish only AGE's portfolio watchlist."""
import difflib
import json
import os
import unicodedata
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
    return (value.replace("ي", "ی").replace("ك", "ک")
            .replace("\u200c", "").replace(" ", "").upper())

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
# Type 1: listed shares, ETFs and rights; type 2: TSETMC commodity-exchange symbols.
# Query both so commodity certificates in the portfolio are not silently omitted.
market_rows = []
for symbol_type in (1, 2):
    response = requests.get(
        URL, params={"key": API_KEY, "type": symbol_type},
        headers=headers, timeout=40, allow_redirects=False
    )
    # Do not follow provider redirects automatically: the observed redirect
    # downgraded HTTPS to HTTP and landed on the provider's WAF warning page.
    # Keep diagnostics metadata-only and never expose the API key/query string.
    from urllib.parse import urlsplit
    request_url = urlsplit(response.url)
    location = urlsplit(response.headers.get("Location", ""))
    if 300 <= response.status_code < 400:
        print(
            "BrsApi redirect blocked:",
            {
                "status": response.status_code,
                "requestHost": request_url.hostname,
                "requestPath": request_url.path,
                "locationScheme": location.scheme or None,
                "locationHost": location.hostname,
                "locationPath": location.path,
                "contentType": response.headers.get("Content-Type"),
                "server": response.headers.get("Server"),
            },
        )
        raise RuntimeError(
            f"BrsApi returned HTTP {response.status_code} redirect; "
            "redirect was not followed"
        )
    try:
        response.raise_for_status()
    except requests.HTTPError:
        print(
            "BrsApi HTTP diagnostic:",
            {
                "status": response.status_code,
                "requestHost": request_url.hostname,
                "requestPath": request_url.path,
                "contentType": response.headers.get("Content-Type"),
                "server": response.headers.get("Server"),
            },
        )
        raise
    payload = response.json()
    rows = (payload.get("data") or payload.get("symbols") or payload.get("result") or []
            if isinstance(payload, dict) else payload)
    if not isinstance(rows, list):
        raise RuntimeError(f"Unexpected API response for type={symbol_type}")
    market_rows.extend((row, symbol_type) for row in rows if isinstance(row, dict))

# Match by normalized trading ticker first; use a verified ISIN only as fallback.
# Keep this registry limited to identifiers explicitly confirmed for AGE holdings.
wanted = {norm(symbol): symbol for symbol in SYMBOLS}
VERIFIED_ISINS = {
    "شتبریز": "IRO1TBRZ0001",
    "فپردیس": "IRO3PRDT0001",
}
wanted_by_isin = {
    norm(isin): symbol for symbol, isin in VERIFIED_ISINS.items()
}
matched = {}

for row, symbol_type in market_rows:
    ticker = norm(row.get("l18"))
    if not ticker:
        ticker = norm(row.get("symbol") or row.get("ticker"))
    isin = norm(row.get("isin"))

    if ticker in wanted:
        symbol = wanted[ticker]
        match_method = "ticker"
    elif isin in wanted_by_isin:
        symbol = wanted_by_isin[isin]
        match_method = "isin"
    else:
        continue

    matched[symbol] = {
        "symbol": symbol,
        "matchMethod": match_method,
        "marketType": symbol_type,
        "companyName": row.get("l30"),
        "isin": row.get("isin"),
        "instrumentId": row.get("id"),
        "industry": row.get("cs"),
        "industryId": row.get("cs_id"),
        "dateUpdate": row.get("date_update"),
        "date": row.get("date"),
        "time": row.get("time"),
        "state": row.get("state"),
        "companyNameEn": row.get("l30_en"),
        "code12": row.get("code_12"),
        "code5": row.get("code_5"),
        "code4": row.get("code_4"),
        "market": row.get("m"),
        "marketBoard": row.get("m_board"),
        "marketBoardId": number(row.get("m_board_id")),
        "marketBoardCode": row.get("m_board_code"),
        "industrySubgroup": row.get("cs_sub"),
        "industrySubgroupId": number(row.get("cs_sub_id")),
        "issuedUnits": number(row.get("z_issued")),
        "freeFloatPct": number(row.get("ff")),
        "groupPe": number(row.get("g_pe")),
        "priceToSales": number(row.get("ps")),
        "weekLow": number(row.get("pmin_1w")),
        "weekHigh": number(row.get("pmax_1w")),
        "yearLow": number(row.get("pmin_1y")),
        "yearHigh": number(row.get("pmax_1y")),
        "monthlyAverageVolume": number(row.get("tvol_avg_1m")),
        "assemblies": row.get("assembly") if isinstance(row.get("assembly"), list) else [],
        "marketPrice": number(row.get("pc")),
        "priceChange": number(row.get("pcc")),
        "dailyPct": number(row.get("pcp")),
        "lastPrice": number(row.get("pl")),
        "lastPriceChange": number(row.get("plc")),
        "lastPricePct": number(row.get("plp")),
        "firstPrice": number(row.get("pf")),
        "yesterdayPrice": number(row.get("py")),
        "lowPrice": number(row.get("pmin")),
        "highPrice": number(row.get("pmax")),
        "allowedLow": number(row.get("tmin")),
        "allowedHigh": number(row.get("tmax")),
        "volume": number(row.get("tvol")),
        "tradeCount": number(row.get("tno")),
        "tradeValue": number(row.get("tval")),
        "marketValue": number(row.get("mv")),
        "sharesCount": number(row.get("z")),
        "baseVolume": number(row.get("bvol")),
        "eps": number(row.get("eps")),
        "pe": number(row.get("pe")),
        "buyICount": number(row.get("Buy_CountI")),
        "buyNCount": number(row.get("Buy_CountN")),
        "sellICount": number(row.get("Sell_CountI")),
        "sellNCount": number(row.get("Sell_CountN")),
        "buyIVolume": number(row.get("Buy_I_Volume")),
        "buyNVolume": number(row.get("Buy_N_Volume")),
        "sellIVolume": number(row.get("Sell_I_Volume")),
        "sellNVolume": number(row.get("Sell_N_Volume")),
        "orderBook": {
            "buy": [
                {"count": number(row.get(f"zd{i}")),
                 "volume": number(row.get(f"qd{i}")),
                 "price": number(row.get(f"pd{i}"))}
                for i in range(1, 6)
            ],
            "sell": [
                {"count": number(row.get(f"zo{i}")),
                 "volume": number(row.get(f"qo{i}")),
                 "price": number(row.get(f"po{i}"))}
                for i in range(1, 6)
            ],
        },
    }

if not matched:
    raise RuntimeError(
        "API returned zero matching AGE tickers using l18; market.json was not changed"
    )

ayar_nav = None
try:
    ayar_id = (matched.get("عیار") or {}).get("instrumentId")
    if ayar_id:
        nav_response = requests.get(
            f"https://cdn.tsetmc.com/api/Fund/GetETFByInsCode/{ayar_id}",
            headers=headers, timeout=20
        )
        nav_response.raise_for_status()
        nav_payload = nav_response.json()
        nav_row = nav_payload.get("etf") or nav_payload.get("fund") or nav_payload
        if isinstance(nav_row, list) and nav_row:
            nav_row = nav_row[0]
        if isinstance(nav_row, dict):
            redemption = number(nav_row.get("pRedTran"))
            subscription = number(nav_row.get("pSubTran"))
            if redemption is not None or subscription is not None:
                ayar_nav = {
                    "navRedemption": redemption,
                    "navSubscription": subscription,
                    "date": nav_row.get("deven"),
                    "time": nav_row.get("hEven"),
                    "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "source": "TSETMC Fund API",
                    "sourceUrl": "https://cdn.tsetmc.com/api/Fund/GetETFByInsCode/" + str(ayar_id),
                }
except Exception as exc:
    print("AYAR NAV update warning:", exc)

# Daily price history for the six-month range and performance strip.
for symbol, item in matched.items():
    ins_code = item.get("instrumentId")
    if not ins_code:
        continue
    try:
        hist_response = requests.get(
            f"https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceDailyList/{ins_code}/130",
            headers={**headers, "Origin": "https://www.tsetmc.com", "Referer": "https://www.tsetmc.com/"},
            timeout=30,
        )
        hist_response.raise_for_status()
        history = hist_response.json().get("closingPriceDaily") or []
        history = sorted(
            [row for row in history if number(row.get("pClosing")) and number(row.get("dEven"))],
            key=lambda row: int(row["dEven"])
        )
        if len(history) < 2:
            print(f"History unavailable for {symbol}: insufficient daily records")
            continue
        closes = [number(row.get("pClosing")) for row in history]
        recent = history[-126:]
        lows = [number(row.get("priceMin")) for row in recent if number(row.get("priceMin"))]
        highs = [number(row.get("priceMax")) for row in recent if number(row.get("priceMax"))]
        low = min(lows) if lows else min(closes[-126:])
        high = max(highs) if highs else max(closes[-126:])
        current = number(item.get("marketPrice")) or closes[-1]
        position = ((current - low) / (high - low) * 100) if high > low else 50
        def period_return(session_count):
            if len(closes) <= session_count:
                return None
            base = closes[-(session_count + 1)]
            return ((closes[-1] / base) - 1) * 100 if base else None
        item["performance"] = {
            "rangeLow": low, "rangeHigh": high, "currentPrice": current,
            "rangePositionPct": max(0, min(100, position)),
            "weekPct": period_return(5), "monthPct": period_return(21),
            "sixMonthsPct": period_return(126), "historyCount": len(history),
            "asOf": str(history[-1].get("dEven")),
            "source": "TSETMC ClosingPriceDailyList",
            "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    except Exception as exc:
        print(f"Historical performance warning for {symbol}:", exc)

missing = [symbol for symbol in SYMBOLS if symbol not in matched]

# Diagnostic only: suggest possible API records for unmatched tickers.
# These candidates are never auto-matched; a stable identifier must be verified first.
unmatched_diagnostics = {}
for missing_symbol in missing:
    target = norm(missing_symbol)
    candidates = []
    for row, symbol_type in market_rows:
        api_ticker = norm(row.get("l18") or row.get("symbol") or row.get("ticker"))
        company_name = norm(row.get("l30"))
        ticker_score = difflib.SequenceMatcher(None, target, api_ticker).ratio() if api_ticker else 0
        name_score = difflib.SequenceMatcher(None, target, company_name).ratio() if company_name else 0
        if target and company_name and target in company_name:
            name_score = 1.0
        score = max(ticker_score, name_score * 0.85)
        if score >= 0.45:
            candidates.append({
                "ticker": row.get("l18") or row.get("symbol") or row.get("ticker"),
                "companyName": row.get("l30"),
                "isin": row.get("isin"),
                "instrumentId": row.get("id"),
                "marketType": symbol_type,
                "tickerSimilarity": round(ticker_score, 3),
                "nameSimilarity": round(name_score, 3),
            })
    candidates.sort(
        key=lambda item: max(item["tickerSimilarity"], item["nameSimilarity"] * 0.85),
        reverse=True
    )
    unmatched_diagnostics[missing_symbol] = candidates[:5]


# The user confirmed these two holdings are temporarily suspended.
# Keep them in the 35-symbol snapshot, but never present stale exchange values as live quotes.
TEMPORARILY_SUSPENDED = {"فپردیس", "شتبریز"}
for suspended_symbol in TEMPORARILY_SUSPENDED:
    if suspended_symbol in matched:
        quote_record = matched[suspended_symbol]
        for field in (
            "marketPrice", "priceChange", "dailyPct", "lastPrice",
            "lastPriceChange", "lastPricePct", "firstPrice",
            "lowPrice", "highPrice", "volume", "tradeCount", "tradeValue",
        ):
            quote_record[field] = None
        quote_record["tradingStatus"] = "temporarily_suspended"
        quote_record["tradingStatusLabel"] = "بسته / متوقف از معامله"
    else:
        # Keep the portfolio symbol represented even if the provider omits it while suspended.
        matched[suspended_symbol] = {
            "symbol": suspended_symbol,
            "marketPrice": None,
            "lastPrice": None,
            "dailyPct": None,
            "tradingStatus": "temporarily_suspended",
            "tradingStatusLabel": "بسته / متوقف از معامله",
        }


result = {
    "source": "BrsApi / TSETMC AllSymbols",
    "typesQueried": [1, 2],
    "updatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "requestedCount": len(SYMBOLS),
    "matchedCount": len(matched),
    "missingSymbols": [symbol for symbol in missing if symbol not in TEMPORARILY_SUSPENDED],
    "temporarilyClosedSymbols": sorted(TEMPORARILY_SUSPENDED),
    "activeSymbolsCount": len(SYMBOLS) - len(TEMPORARILY_SUSPENDED),
    "unmatchedDiagnostics": unmatched_diagnostics,
    "ayarNAV": ayar_nav,
    "symbols": matched,
}

out = ROOT / "data/market.json"
out.parent.mkdir(parents=True, exist_ok=True)
for target in (out, ROOT / "data/market_brsapi.json"):
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)
print(
    f"Updated {len(matched)}/{len(SYMBOLS)} symbols; "
    f"missing: {', '.join(missing) if missing else 'none'}"
)

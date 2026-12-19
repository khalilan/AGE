#!/usr/bin/env python3
"""Fetch and normalize ROSHA daily history into an isolated AGE market snapshot."""
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from audit_rosha_daily_quality import audit_rows  # noqa: E402

MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT_FILE = ROOT / "data" / "market_rosha.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
DELAY_SECONDS = max(5, int(os.getenv("ROSHA_REQUEST_INTERVAL_SECONDS", "7")))
TOTAL_TIMEOUT_SECONDS = max(60, int(os.getenv("ROSHA_TOTAL_TIMEOUT_SECONDS", "720")))
REQUEST_TIMEOUT_SECONDS = max(5, int(os.getenv("ROSHA_REQUEST_TIMEOUT_SECONDS", "20")))
MAX_ATTEMPTS = max(1, int(os.getenv("ROSHA_MAX_ATTEMPTS", "2")))
MAX_RETRY_DELAY_SECONDS = max(5, int(os.getenv("ROSHA_RETRY_MAX_DELAY_SECONDS", "60")))
TEMPORARILY_SUSPENDED = {"فپردیس", "شتبریز"}
REQUIRED_PRICE_FIELDS = ("close", "last", "prev_close", "volume", "trades")
OPTIONAL_PRICE_FIELDS = ("open", "high", "low", "value")


def number(value):
    if value is None or value == "":
        return None
    try:
        result = float(str(value).replace(",", "").replace("٬", "").strip())
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def is_rate_limit_error(exc):
    """Return whether a failed request was explicitly rate-limited by ROSHA."""
    return (
        isinstance(exc, requests.HTTPError)
        and getattr(getattr(exc, "response", None), "status_code", None) == 429
    )


def get_with_retry(session, url, timeout=20, max_attempts=2, deadline=None, max_retry_delay=10):
    """Retry transient failures only while the shared run deadline permits."""
    for attempt in range(max_attempts):
        remaining = (deadline - time.monotonic()) if deadline is not None else timeout
        if remaining <= 0:
            raise TimeoutError("ROSHA total run deadline reached")
        request_timeout = max(1, min(timeout, remaining))
        try:
            response = session.get(url, timeout=request_timeout)
        except requests.RequestException:
            if attempt == max_attempts - 1:
                raise
            remaining = (deadline - time.monotonic()) if deadline is not None else max_retry_delay
            if remaining <= 0:
                raise TimeoutError("ROSHA total run deadline reached during retry")
            delay = min(5 * (2 ** attempt), max_retry_delay, remaining)
            print(f"ROSHA transient connection error; retrying in {delay:.1f}s")
            time.sleep(delay)
            continue

        if response.status_code == 429 or 500 <= response.status_code < 600:
            if attempt == max_attempts - 1:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After", "").strip()
            try:
                # Retry-After is the provider's minimum wait instruction; never cap it
                # downward. Use bounded exponential backoff only when the header is absent.
                requested_delay = max(1, float(retry_after)) if retry_after else min(
                    max_retry_delay, 30 * (2 ** attempt)
                )
            except ValueError:
                requested_delay = min(max_retry_delay, 30 * (2 ** attempt))
            remaining = (deadline - time.monotonic()) if deadline is not None else requested_delay
            if remaining <= 0 or requested_delay > remaining:
                status = response.status_code
                rate_remaining = response.headers.get("X-RateLimit-Remaining")
                rate_reset = response.headers.get("X-RateLimit-Reset")
                print(
                    f"ROSHA HTTP {status}; provider Retry-After/backoff requires "
                    f"{requested_delay:.1f}s but only {max(0, remaining):.1f}s remain; "
                    f"rate_remaining={rate_remaining or 'unknown'}; "
                    f"rate_reset={rate_reset or 'unknown'}; retry skipped"
                )
                response.raise_for_status()
            delay = requested_delay
            status = response.status_code
            rate_remaining = response.headers.get("X-RateLimit-Remaining")
            rate_reset = response.headers.get("X-RateLimit-Reset")
            response.close()
            print(
                f"ROSHA temporary HTTP {status}; "
                f"retry {attempt + 1}/{max_attempts - 1} in {delay:.1f}s; "
                f"rate_remaining={rate_remaining or 'unknown'}; "
                f"rate_reset={rate_reset or 'unknown'}"
            )
            time.sleep(delay)
            continue

        response.raise_for_status()
        return response

    raise RuntimeError("ROSHA request retry loop exhausted")


def main():
    if not API_KEY:
        raise SystemExit("Missing ROSHA_KEY repository secret")
    mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    instruments = mapping.get("instruments", {})
    if len(instruments) != 35:
        raise SystemExit(f"Expected 35 ROSHA mappings, found {len(instruments)}")

    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json",
        "User-Agent": "AGE-ROSHA-Market-Feed/1.0",
    })

    symbols, diagnostics = {}, []
    updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run_deadline = time.monotonic() + TOTAL_TIMEOUT_SECONDS
    instrument_items = list(instruments.items())
    consecutive_rate_limits = 0
    for index, (symbol, instrument) in enumerate(instrument_items):
        if time.monotonic() >= run_deadline:
            for pending_symbol, _ in instrument_items[index:]:
                diagnostics.append({
                    "symbol": pending_symbol,
                    "status": "failed",
                    "error": "ROSHA total run deadline reached before request",
                })
                print(f"ROSHA deadline reached; skipped remaining symbol {pending_symbol}")
            break
        if index:
            time.sleep(min(DELAY_SECONDS, max(0, run_deadline - time.monotonic())))
        if time.monotonic() >= run_deadline:
            for pending_symbol, _ in instrument_items[index:]:
                diagnostics.append({
                    "symbol": pending_symbol,
                    "status": "failed",
                    "error": "ROSHA total run deadline reached before request",
                })
                print(f"ROSHA deadline reached; skipped remaining symbol {pending_symbol}")
            break
        code = str(instrument.get("ins_code", "")).strip()
        endpoint = f"/instruments/{quote(code, safe='')}/daily"
        try:
            response = get_with_retry(
                session, BASE_URL + endpoint, timeout=REQUEST_TIMEOUT_SECONDS,
                max_attempts=MAX_ATTEMPTS, deadline=run_deadline,
                max_retry_delay=MAX_RETRY_DELAY_SECONDS,
            )
            consecutive_rate_limits = 0
            payload = response.json()
            if isinstance(payload, dict):
                rows = payload.get("rows")
                response_ticker = payload.get("ticker")
                response_code = payload.get("ins_code")
                adjusted = payload.get("adjusted")
            elif isinstance(payload, list):
                rows, response_ticker, response_code, adjusted = payload, None, None, None
            else:
                raise ValueError("Unrecognized ROSHA response structure")
            if not isinstance(rows, list) or not rows:
                raise ValueError("ROSHA returned no daily rows")
            if response_ticker is not None and response_ticker != symbol:
                raise ValueError("ROSHA ticker does not match requested symbol")
            if response_code is not None and str(response_code) != code:
                raise ValueError("ROSHA instrument code does not match requested mapping")

            quality = audit_rows(rows)
            valid_rows = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                day = str(row.get("d") or "")
                try:
                    parsed_day = datetime.strptime(day, "%Y-%m-%d")
                except ValueError:
                    continue
                valid_rows.append((parsed_day, row))
            if not valid_rows:
                raise ValueError("No valid dated daily rows")
            _, latest = max(valid_rows, key=lambda item: item[0])
            values = {field: number(latest.get(field)) for field in REQUIRED_PRICE_FIELDS}
            missing = [field for field, value in values.items() if value is None]
            if missing:
                raise ValueError("Latest daily row missing required fields: " + ", ".join(missing))
            if any(values[field] < 0 for field in REQUIRED_PRICE_FIELDS):
                raise ValueError("Latest daily row contains negative numeric values")
            latest_optional_missing = [field for field in OPTIONAL_PRICE_FIELDS if number(latest.get(field)) is None]
            historical_missing_rows = int(quality.get("traded_rows_with_missing_prices") or 0)
            close = values["close"]
            prev_close = values["prev_close"]
            is_suspended = symbol in TEMPORARILY_SUSPENDED
            daily_pct = ((close / prev_close) - 1) * 100 if prev_close else None
            symbols[symbol] = {
                "symbol": symbol,
                "companyName": symbol,
                "marketPrice": None if is_suspended else close,
                "lastPrice": None if is_suspended else values["last"],
                "yesterdayPrice": prev_close,
                "dailyPct": None if is_suspended else daily_pct,
                "firstPrice": None if is_suspended else number(latest.get("open")),
                "lowPrice": None if is_suspended else number(latest.get("low")),
                "highPrice": None if is_suspended else number(latest.get("high")),
                "volume": None if is_suspended else values["volume"],
                "tradeValue": None if is_suspended else number(latest.get("value")),
                "tradeCount": None if is_suspended else values["trades"],
                "tradingStatus": "temporarily_suspended" if is_suspended else "active",
                "tradingStatusLabel": "بسته / متوقف از معامله" if is_suspended else "فعال",
                "source": "ROSHA Market Data API",
                "sourceDate": latest.get("d"),
                "sourceJDate": latest.get("jdate"),
                "adjusted": adjusted,
                "mappingActive": instrument.get("active"),
                "mappingStatus": instrument.get("status"),
                "quality": {
                    "rowCount": quality.get("row_count"),
                    "tradedRowsWithMissingPrices": quality.get("traded_rows_with_missing_prices"),
                    "criticalMissingValueRows": quality.get("critical_missing_value_rows"),
                    "invalidNumericRows": quality.get("invalid_numeric_rows"),
                    "closeOutsideHighLowRows": quality.get("close_outside_high_low_rows"),
                    "lastOutsideHighLowRows": quality.get("last_outside_high_low_rows"),
                    "historicalTradedRowsWithMissingPrices": historical_missing_rows,
                    "latestMissingOptionalFields": latest_optional_missing,
                    "historicalMissingPriceDetails": quality.get("review_examples", {}).get("traded_rows_with_missing_price_details", []),
                },
            }
            diagnostics.append({
                "symbol": symbol,
                "status": "temporarily_suspended" if is_suspended else "ok",
                "latestHistoricalDate": latest.get("d"),
                "latestMissingOptionalFields": latest_optional_missing,
                "historicalTradedRowsWithMissingPrices": historical_missing_rows,
                "mappingActive": instrument.get("active"),
            })
        except (requests.RequestException, ValueError, TypeError, TimeoutError, RuntimeError) as exc:
            if symbol in TEMPORARILY_SUSPENDED:
                symbols[symbol] = {
                    "symbol": symbol,
                    "companyName": symbol,
                    "marketPrice": None,
                    "lastPrice": None,
                    "dailyPct": None,
                    "tradingStatus": "temporarily_suspended",
                    "tradingStatusLabel": "بسته / متوقف از معامله",
                    "source": "ROSHA Market Data API",
                    "sourceDate": None,
                    "mappingActive": False,
                    "mappingStatus": "temporarily_suspended",
                }
                diagnostics.append({
                    "symbol": symbol,
                    "status": "temporarily_suspended",
                    "reason": "No current trading quote expected while the instrument is suspended",
                })
                print(f"ROSHA: {symbol} is temporarily suspended; current quote omitted")
            else:
                diagnostics.append({"symbol": symbol, "status": "failed", "error": str(exc)})
                print(f"ROSHA market warning for {symbol}: {type(exc).__name__}: {exc}")
                if is_rate_limit_error(exc):
                    consecutive_rate_limits += 1
                else:
                    consecutive_rate_limits = 0
                if consecutive_rate_limits >= 2:
                    print("ROSHA rate-limit circuit breaker opened after two consecutive HTTP 429 symbol failures")
                    for pending_symbol, _ in instrument_items[index + 1:]:
                        diagnostics.append({
                            "symbol": pending_symbol,
                            "status": "failed",
                            "error": "Skipped after provider-wide HTTP 429 rate-limit circuit breaker",
                        })
                        print(f"ROSHA rate-limit circuit breaker skipped {pending_symbol}")
                    break

    failed = [item for item in diagnostics if item["status"] == "failed"]
    mapping_review_symbols = [
        symbol for symbol, instrument in instruments.items()
        if instrument.get("active") is False and symbol not in TEMPORARILY_SUSPENDED
    ]
    if failed:
        raise SystemExit(
            f"ROSHA market snapshot not published: {len(failed)}/35 symbols failed; "
            "previous snapshot preserved"
        )
    active_symbols = [symbol for symbol in symbols if symbol not in TEMPORARILY_SUSPENDED]
    warning_symbols = sorted(
        symbol for symbol in active_symbols
        if (symbols[symbol].get("quality", {}).get("historicalTradedRowsWithMissingPrices", 0) > 0
            or symbols[symbol].get("quality", {}).get("latestMissingOptionalFields"))
    )
    historical_warning_rows = sum(
        symbols[symbol].get("quality", {}).get("historicalTradedRowsWithMissingPrices", 0)
        for symbol in active_symbols
    )
    latest_optional_warning_fields = sum(
        len(symbols[symbol].get("quality", {}).get("latestMissingOptionalFields", []))
        for symbol in active_symbols
    )
    as_of_dates = [symbols[symbol].get("sourceDate") for symbol in active_symbols if symbols[symbol].get("sourceDate")]
    result = {
        "source": "ROSHA Market Data API",
        "sourceKey": "rosha",
        "updatedAt": updated_at,
        "asOfDate": max(as_of_dates) if as_of_dates else None,
        "requestedCount": len(instruments),
        "matchedCount": len(symbols),
        "missingSymbols": [],
        "temporarilyClosedSymbols": sorted(TEMPORARILY_SUSPENDED),
        "activeSymbolsCount": len(instruments) - len(TEMPORARILY_SUSPENDED),
        "mappingReviewSymbols": mapping_review_symbols,
        "dataQuality": {
            "status": "warning" if warning_symbols else "no_historical_warnings_detected",
            "scope": "ROSHA daily rows returned by the current request (API default limit)",
            "warningSymbols": warning_symbols,
            "historicalTradedRowsWithMissingPrices": historical_warning_rows,
            "latestMissingOptionalFieldCount": latest_optional_warning_fields,
            "latestMissingOptionalFieldsAreNull": True,
            "crossProviderVerification": "unavailable_not_checked_by_market_updater",
        },
        "snapshotReadiness": {
            "status": "CONDITIONAL",
            "hardBlockers": [],
            "productionActivationAuthorized": False,
            "note": "Staged candidate only; production activation requires separate approval.",
        },
        "symbols": symbols,
        "diagnostics": diagnostics,
        "units": {"prices": "IRR", "volume": "shares"},
        "productionPriceFeedSwitched": False,
        "portfolioDataModified": False,
        "supabaseModified": False,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(OUT_FILE)
    print(
        f"Published isolated ROSHA snapshot: {len(symbols)}/35 portfolio symbols; "
        f"{len(instruments) - len(TEMPORARILY_SUSPENDED)} active, "
        f"{len(TEMPORARILY_SUSPENDED)} temporarily suspended"
    )


if __name__ == "__main__":
    main()

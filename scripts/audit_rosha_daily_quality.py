#!/usr/bin/env python3
"""Read-only quality audit of ROSHA daily history for AGE's mapped instruments."""
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT_DIR = ROOT / "artifacts"
RAW_OUT = OUT_DIR / "rosha_daily_quality_raw.json"
SUMMARY_OUT = OUT_DIR / "rosha_daily_quality_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
MIN_REQUEST_INTERVAL_SECONDS = max(12.0, float(os.getenv("ROSHA_MIN_REQUEST_INTERVAL_SECONDS", "12")))
MAX_RETRIES = 4
RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}
_last_request_at = 0.0

REQUIRED_FIELDS = {
    "d", "open", "high", "low", "close", "last",
    "prev_close", "volume", "value", "trades", "jdate"
}
PRICE_FIELDS = ("open", "high", "low", "close", "last")
CORE_PRICE_FIELDS = ("close", "last", "prev_close")
NUMERIC_FIELDS = (*PRICE_FIELDS, "prev_close", "volume", "value", "trades")


def missing(value):
    return value is None or value == ""


def number(value):
    if missing(value):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def wait_for_request_slot():
    """Keep all attempts, including retries, below the provider's 10/minute limit."""
    global _last_request_at
    now = time.monotonic()
    remaining = MIN_REQUEST_INTERVAL_SECONDS - (now - _last_request_at)
    if remaining > 0:
        time.sleep(remaining)
    _last_request_at = time.monotonic()


def retry_after_seconds(response, fallback):
    """Honor Retry-After as seconds or an HTTP date; otherwise use backoff."""
    value = response.headers.get("Retry-After", "").strip()
    if value:
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                retry_at = datetime.strptime(
                    value, "%a, %d %b %Y %H:%M:%S GMT"
                ).replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except ValueError:
                pass
    return fallback


def get_with_retry(session, url, timeout=30):
    """Retry rate-limit and transient server errors without increasing request rate."""
    waits = []
    last_response = None
    for attempt in range(MAX_RETRIES + 1):
        wait_for_request_slot()
        try:
            response = session.get(url, timeout=timeout)
        except requests.RequestException:
            if attempt >= MAX_RETRIES:
                raise
            delay = 15.0 * (2 ** attempt)
            waits.append(delay)
            time.sleep(delay)
            continue

        last_response = response
        if response.status_code not in RETRYABLE_HTTP_STATUSES or attempt >= MAX_RETRIES:
            return response, attempt, waits

        fallback = (90.0 * (2 ** attempt)) if response.status_code == 429 else (20.0 * (2 ** attempt))
        delay = retry_after_seconds(response, fallback)
        waits.append(delay)
        time.sleep(delay)

    return last_response, MAX_RETRIES, waits


def fetch_tsetmc_history(tsetmc_session, ins_code):
    """Fetch TSETMC history with read-only endpoint fallbacks; never send ROSHA auth."""
    encoded_code = quote(str(ins_code), safe="")
    candidates = [
        (
            "https",
            f"https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceDailyList/{encoded_code}/0",
            "json",
        ),
        (
            "http",
            f"http://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceDailyList/{encoded_code}/0",
            "json",
        ),
        (
            "legacy",
            "http://old.tsetmc.com/tsev2/data/InstTradeHistory.aspx",
            "legacy",
        ),
    ]
    errors = []
    for endpoint_name, url, response_format in candidates:
        try:
            if response_format == "legacy":
                response = tsetmc_session.get(
                    url,
                    params={"i": str(ins_code), "Top": 999999, "A": 0},
                    timeout=15,
                )
            else:
                response = tsetmc_session.get(url, timeout=15)
            response.raise_for_status()
            if response_format == "json":
                payload = response.json()
                records = payload.get("closingPriceDaily") if isinstance(payload, dict) else None
                if not isinstance(records, list):
                    raise ValueError("TSETMC response has no closingPriceDaily list")
            else:
                records = []
                for raw_line in response.text.split(";"):
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    fields = raw_line.split("@")
                    if len(fields) != 10:
                        continue
                    day, high, low, close, last, open_price, yesterday, value, volume, trades = fields
                    try:
                        records.append({
                            "dEven": int(day),
                            "priceMax": float(high),
                            "priceMin": float(low),
                            "pClosing": float(close),
                            "pDrCotVal": float(last),
                            "priceFirst": float(open_price),
                            "priceYesterday": float(yesterday),
                            "qTotCap": float(value),
                            "qTotTran5J": float(volume),
                            "zTotTran": float(trades),
                        })
                    except (TypeError, ValueError):
                        continue
                if not records:
                    raise ValueError("Legacy TSETMC response contained no parseable history rows")

            by_date = {}
            for row in records:
                if not isinstance(row, dict):
                    continue
                raw_date = str(row.get("dEven") or "")
                try:
                    day = datetime.strptime(raw_date, "%Y%m%d").strftime("%Y-%m-%d")
                except ValueError:
                    continue
                by_date[day] = row
            if not by_date:
                raise ValueError("TSETMC response contained no valid trading dates")
            return records, by_date, endpoint_name
        except (requests.RequestException, ValueError, TypeError) as exc:
            errors.append(f"{endpoint_name}: {type(exc).__name__}: {exc}")

    raise requests.RequestException("All TSETMC endpoint variants failed: " + " | ".join(errors))


def compare_with_tsetmc(symbol, ins_code, rosha_rows, tsetmc_session):
    """Compare only suspicious ROSHA dates; never replace or normalize ROSHA values."""
    targets = []
    for row in rosha_rows:
        if not isinstance(row, dict):
            continue
        day = str(row.get("d") or "")
        if not day:
            continue
        volume, trades = number(row.get("volume")), number(row.get("trades"))
        traded = (volume or 0) > 0 or (trades or 0) > 0
        missing_prices = [field for field in PRICE_FIELDS if missing(row.get(field))]
        low, high = number(row.get("low")), number(row.get("high"))
        last = number(row.get("last"))
        last_outside = (
            low is not None and high is not None and last is not None
            and not low <= last <= high
        )
        if traded and (missing_prices or last_outside):
            targets.append((day, row, missing_prices, last_outside))

    if not targets:
        return {
            "status": "not_needed",
            "target_dates": 0,
            "verified_dates": 0,
            "mismatched_dates": 0,
            "missing_tsetmc_dates": 0,
            "comparisons": [],
        }

    try:
        records, by_date, endpoint_used = fetch_tsetmc_history(tsetmc_session, ins_code)
    except (requests.RequestException, ValueError, TypeError) as exc:
        return {
            "status": "source_unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "target_dates": len(targets),
            "verified_dates": 0,
            "mismatched_dates": 0,
            "missing_tsetmc_dates": 0,
            "comparisons": [],
        }

    field_map = {
        "open": "priceFirst",
        "high": "priceMax",
        "low": "priceMin",
        "close": "pClosing",
        "last": "pDrCotVal",
        "prev_close": "priceYesterday",
        "volume": "qTotTran5J",
        "value": "qTotCap",
        "trades": "zTotTran",
    }
    comparisons = []
    for day, rosha, missing_prices, last_outside in targets:
        tse = by_date.get(day)
        if tse is None:
            comparisons.append({
                "date": day,
                "status": "date_not_found_in_tsetmc",
                "rosha_missing_fields": missing_prices,
                "rosha_last_outside_high_low": last_outside,
            })
            continue
        mismatches, matches = {}, []
        for rosha_field, tse_field in field_map.items():
            rv = number(rosha.get(rosha_field))
            tv = number(tse.get(tse_field))
            if rv is None and tv is None:
                continue
            if rv is not None and tv is not None and rv == tv:
                matches.append(rosha_field)
            else:
                mismatches[rosha_field] = {
                    "rosha": rv,
                    "tsetmc": tv,
                    "tsetmc_field": tse_field,
                }
        comparisons.append({
            "date": day,
            "status": "matched" if not mismatches else "field_mismatch",
            "rosha_missing_fields": missing_prices,
            "rosha_last_outside_high_low": last_outside,
            "matched_fields": matches,
            "mismatches": mismatches,
        })

    verified = sum(x["status"] == "matched" for x in comparisons)
    mismatched = sum(x["status"] == "field_mismatch" for x in comparisons)
    missing_dates = sum(x["status"] == "date_not_found_in_tsetmc" for x in comparisons)
    return {
        "status": "completed",
        "tsetmc_record_count": len(records),
        "tsetmc_endpoint_used": endpoint_used,
        "target_dates": len(targets),
        "verified_dates": verified,
        "mismatched_dates": mismatched,
        "missing_tsetmc_dates": missing_dates,
        "comparisons": comparisons,
        "interpretation": "Cross-source comparison only; ROSHA values are never overwritten.",
    }


def audit_rows(rows):
    """Treat null intraday prices on zero-trade days as informational."""
    q = {
        "row_count": len(rows),
        "schema_missing_fields": [],
        "null_field_counts": {},
        "no_trade_rows": 0,
        "no_trade_rows_with_null_intraday_prices": 0,
        "traded_rows": 0,
        "traded_rows_with_missing_prices": 0,
        "critical_missing_value_rows": 0,
        "invalid_numeric_rows": 0,
        "invalid_high_low_rows": 0,
        "close_outside_high_low_rows": 0,
        "close_outside_high_low_within_prev_close_vwap_envelope_rows": 0,
        "close_outside_high_low_outside_prev_close_vwap_envelope_rows": 0,
        "close_outside_high_low_vwap_envelope_unavailable_rows": 0,
        "last_outside_high_low_rows": 0,
        "invalid_date_rows": 0,
        "duplicate_date_rows": 0,
        "review_examples": {
            "traded_rows_with_missing_prices": [],
            "traded_rows_with_missing_price_details": [],
            "invalid_numeric_values": [],
            "high_below_low": [],
            "close_outside_high_low": [],
            "close_outside_high_low_outside_prev_close_vwap_envelope": [],
            "last_outside_high_low": [],
        },
    }
    dates = set()
    absent_schema = set()

    def example(kind, value):
        if len(q["review_examples"][kind]) < 5:
            q["review_examples"][kind].append(value)

    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            q["critical_missing_value_rows"] += 1
            continue

        absent_schema.update(REQUIRED_FIELDS - set(row))
        for field in REQUIRED_FIELDS:
            if missing(row.get(field)):
                q["null_field_counts"][field] = q["null_field_counts"].get(field, 0) + 1

        day = str(row.get("d") or "")
        try:
            datetime.strptime(day, "%Y-%m-%d")
            if day in dates:
                q["duplicate_date_rows"] += 1
            dates.add(day)
        except (TypeError, ValueError):
            q["invalid_date_rows"] += 1

        volume, trades = number(row.get("volume")), number(row.get("trades"))
        no_trade = volume == 0 and trades == 0
        missing_prices = [f for f in PRICE_FIELDS if missing(row.get(f))]
        if no_trade:
            q["no_trade_rows"] += 1
            if any(f in missing_prices for f in ("open", "high", "low")):
                q["no_trade_rows_with_null_intraday_prices"] += 1
        else:
            q["traded_rows"] += 1
            if missing_prices:
                q["traded_rows_with_missing_prices"] += 1
                detail = {
                    "row_index": idx, "date": day, "missing": missing_prices
                }
                example("traded_rows_with_missing_prices", detail)
                q["review_examples"]["traded_rows_with_missing_price_details"].append(detail)

        if (any(missing(row.get(f)) for f in CORE_PRICE_FIELDS)
                or missing(row.get("volume")) or missing(row.get("trades"))):
            q["critical_missing_value_rows"] += 1

        bad_fields = []
        for field in NUMERIC_FIELDS:
            value = row.get(field)
            if missing(value):
                continue
            parsed = number(value)
            if parsed is None or parsed < 0:
                bad_fields.append(field)
        if bad_fields:
            q["invalid_numeric_rows"] += 1
            example("invalid_numeric_values", {
                "row_index": idx, "date": day, "fields": bad_fields
            })

        low, high = number(row.get("low")), number(row.get("high"))
        close, last = number(row.get("close")), number(row.get("last"))
        if low is not None and high is not None and high < low:
            q["invalid_high_low_rows"] += 1
            example("high_below_low", {
                "row_index": idx, "date": day, "low": low, "high": high
            })
        elif low is not None and high is not None:
            # Review-only: official close/last may differ from the intraday H/L range.
            if close is not None and not low <= close <= high:
                q["close_outside_high_low_rows"] += 1
                example("close_outside_high_low", {
                    "row_index": idx, "date": day,
                    "low": low, "high": high, "close": close
                })
                # Diagnostic only: an official close can reflect the previous
                # close/base-volume calculation rather than the raw trade range.
                # The API does not expose enough inputs here to validate that formula.
                previous_close = number(row.get("prev_close"))
                traded_value = number(row.get("value"))
                traded_volume = number(row.get("volume"))
                if previous_close is None or traded_value is None or traded_volume is None or traded_volume <= 0:
                    q["close_outside_high_low_vwap_envelope_unavailable_rows"] += 1
                else:
                    vwap = traded_value / traded_volume
                    if min(previous_close, vwap) <= close <= max(previous_close, vwap):
                        q["close_outside_high_low_within_prev_close_vwap_envelope_rows"] += 1
                    else:
                        q["close_outside_high_low_outside_prev_close_vwap_envelope_rows"] += 1
                        example("close_outside_high_low_outside_prev_close_vwap_envelope", {
                            "row_index": idx, "date": day,
                            "previous_close": previous_close, "vwap": vwap,
                            "low": low, "high": high, "close": close
                        })
            if last is not None and not low <= last <= high:
                q["last_outside_high_low_rows"] += 1
                example("last_outside_high_low", {
                    "row_index": idx, "date": day,
                    "low": low, "high": high, "last": last
                })

    q["schema_missing_fields"] = sorted(absent_schema)
    return q


def main():
    if not API_KEY:
        raise SystemExit("Missing ROSHA_KEY repository secret")
    if not MAP_FILE.exists():
        raise SystemExit("ROSHA instrument mapping file is missing")

    mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    instruments = mapping.get("instruments", {})
    if not instruments:
        raise SystemExit("No mapped instruments found")

    session = requests.Session()
    tsetmc_session = requests.Session()  # Deliberately has no ROSHA Authorization header.
    tsetmc_session.headers.update({"Accept": "application/json", "User-Agent": "AGE-ROSHA-TSETMC-CrossCheck/1.0"})
    session.headers.update({
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json",
        "User-Agent": "AGE-ROSHA-Daily-Quality-Audit/2.0",
    })

    raw_results, summaries = [], []
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for index, (symbol, instrument) in enumerate(instruments.items()):
        code = str(instrument.get("ins_code", "")).strip()
        item = {
            "symbol": symbol,
            "ins_code": code,
            "mapping_active": instrument.get("active"),
            "mapping_status": instrument.get("status"),
            "endpoint": f"/instruments/{quote(code, safe='')}/daily" if code else None,
            "tested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "http_status": None,
            "status": "not_tested",
            "row_count": 0,
            "latest_date": None,
            "latest_jdate": None,
            "history_note": "row_count_is_informational; no minimum history threshold is applied",
        }
        payload = None

        if not code:
            item["status"] = "missing_instrument_code"
        else:
            try:
                response, retry_count, retry_waits = get_with_retry(
                    session, BASE_URL + item["endpoint"] + "?limit=5000&adjusted=false", timeout=30
                )
                item["http_status"] = response.status_code
                item["retry_count"] = retry_count
                item["retry_wait_seconds"] = sum(retry_waits)
                if response.status_code != 200:
                    item["status"] = "http_error"
                    item["response_excerpt"] = response.text[:500]
                else:
                    try:
                        payload = response.json()
                    except ValueError:
                        item["status"] = "invalid_json"

                    if isinstance(payload, dict):
                        rows = payload.get("rows")
                        item["adjusted"] = payload.get("adjusted")
                        ticker, response_code = payload.get("ticker"), payload.get("ins_code")
                        item["response_ticker"] = ticker
                        item["response_ins_code"] = str(response_code) if response_code is not None else None
                        item["ticker_matches_requested"] = ticker == symbol
                        item["ins_code_matches_requested"] = (
                            str(response_code) == code if response_code is not None else None
                        )
                    elif isinstance(payload, list):
                        rows = payload
                        item["adjusted"] = None
                    else:
                        rows = None

                    if item["status"] != "invalid_json":
                        if not isinstance(rows, list) or not rows:
                            item["status"] = "empty_or_unrecognized_payload"
                        else:
                            item.update(audit_rows(rows))
                            valid_dates = []
                            for row in rows:
                                if isinstance(row, dict):
                                    try:
                                        d = str(row.get("d", ""))
                                        datetime.strptime(d, "%Y-%m-%d")
                                        valid_dates.append((d, row.get("jdate")))
                                    except (TypeError, ValueError):
                                        pass
                            if valid_dates:
                                item["latest_date"], item["latest_jdate"] = max(valid_dates)

                            mismatch = (
                                item.get("ticker_matches_requested") is False
                                or item.get("ins_code_matches_requested") is False
                            )
                            has_quality_errors = any((
                                item["schema_missing_fields"],
                                item["critical_missing_value_rows"],
                                item["traded_rows_with_missing_prices"],
                                item["invalid_numeric_rows"],
                                item["invalid_high_low_rows"],
                                item["invalid_date_rows"],
                                item["duplicate_date_rows"],
                            ))
                            if mismatch:
                                item["status"] = "payload_received_mapping_mismatch"
                            elif has_quality_errors:
                                item["status"] = "payload_received_with_quality_warnings"
                            else:
                                item["status"] = "daily_payload_received"

            except requests.RequestException as exc:
                item["status"] = "request_error"
                item["error"] = type(exc).__name__

        if isinstance(payload, dict):
            rosha_rows_for_compare = payload.get("rows")
        elif isinstance(payload, list):
            rosha_rows_for_compare = payload
        else:
            rosha_rows_for_compare = None
        if item.get("http_status") == 200 and isinstance(rosha_rows_for_compare, list):
            item["tsetmc_cross_check"] = compare_with_tsetmc(
                symbol, code, rosha_rows_for_compare, tsetmc_session
            )

        raw_results.append({"audit": item, "payload": payload})
        summaries.append(item)
        print(json.dumps(item, ensure_ascii=False))

    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    successful = sum(
        x["http_status"] == 200 and x["status"] in {
            "daily_payload_received", "payload_received_with_quality_warnings"
        } for x in summaries
    )
    aggregate_fields = (
        "row_count", "no_trade_rows", "no_trade_rows_with_null_intraday_prices",
        "traded_rows", "traded_rows_with_missing_prices", "critical_missing_value_rows",
        "invalid_numeric_rows", "invalid_high_low_rows", "close_outside_high_low_rows",
        "close_outside_high_low_within_prev_close_vwap_envelope_rows",
        "close_outside_high_low_outside_prev_close_vwap_envelope_rows",
        "close_outside_high_low_vwap_envelope_unavailable_rows",
        "last_outside_high_low_rows", "invalid_date_rows", "duplicate_date_rows",
    )
    aggregate = {
        key: sum(x.get(key, 0) for x in summaries)
        for key in aggregate_fields
    }
    temporarily_suspended_symbols = [
        x["symbol"] for x in summaries
        if x.get("mapping_status") == "temporarily_suspended"
    ]
    mapping_review_statuses = {
        "mapping_review", "ambiguous", "needs_review", "unresolved",
        "candidate_review", "selected_active_candidate_needs_review",
    }
    mapping_review_symbols = [
        x["symbol"] for x in summaries
        if x.get("mapping_status") in mapping_review_statuses
        or (x.get("mapping_active") is False
            and x["symbol"] not in temporarily_suspended_symbols)
    ]
    active_summaries = [x for x in summaries if x.get("mapping_active") is True]
    active_payload_ok = [
        x for x in active_summaries
        if x.get("http_status") == 200
        and x.get("status") in {
            "daily_payload_received", "payload_received_with_quality_warnings"
        }
    ]
    active_mapping_verified = [
        x for x in active_payload_ok
        if x.get("ticker_matches_requested") is True
        and x.get("ins_code_matches_requested") is True
    ]
    active_quality_warnings = [
        x for x in active_payload_ok
        if x.get("status") == "payload_received_with_quality_warnings"
    ]
    missing_price_findings = [
        {
            "symbol": x["symbol"],
            "date": example["date"],
            "missing_fields": example["missing"],
        }
        for x in summaries
        for example in x.get("review_examples", {}).get(
            "traded_rows_with_missing_price_details", []
        )
    ]
    production_readiness = {
        "active_symbols_expected": len(active_summaries),
        "active_symbols_with_usable_payload": len(active_payload_ok),
        "active_symbols_with_verified_ticker_and_ins_code": len(active_mapping_verified),
        "active_symbols_with_quality_warnings": [
            x["symbol"] for x in active_quality_warnings
        ],
        "temporarily_suspended_symbols": temporarily_suspended_symbols,
        "mapping_review_symbols": mapping_review_symbols,
        "active_coverage_complete": len(active_payload_ok) == len(active_summaries),
        "active_mapping_verification_complete": (
            len(active_mapping_verified) == len(active_summaries)
        ),
        "quality_clean": len(active_quality_warnings) == 0,
        "ready_for_production": (
            len(active_payload_ok) == len(active_summaries)
            and len(active_mapping_verified) == len(active_summaries)
            and not active_quality_warnings
            and not mapping_review_symbols
        ),
        "policy": (
            "Suspended holdings are retained but excluded from active quote coverage. "
            "A symbol with missing prices on traded days remains a quality warning; "
            "it is not silently repaired or replaced."
        ),
    }
    summary = {
        "source": "ROSHA Market Data API",
        "audit_version": "2.4",
        "execution_context": {
            "github_ref": os.getenv("GITHUB_REF"),
            "github_sha": os.getenv("GITHUB_SHA"),
            "github_run_id": os.getenv("GITHUB_RUN_ID"),
            "github_run_attempt": os.getenv("GITHUB_RUN_ATTEMPT"),
        },
        "request_policy": {
            "minimum_interval_seconds": MIN_REQUEST_INTERVAL_SECONDS,
            "max_retries": MAX_RETRIES,
            "retryable_http_statuses": sorted(RETRYABLE_HTTP_STATUSES),
            "rate_limit": "At least 12 seconds between all ROSHA attempts (5 requests/minute maximum); Retry-After is honored; otherwise HTTP 429 uses 90s, 180s, 360s, then 720s backoff.",
        },
        "started_at": started_at,
        "finished_at": finished_at,
        "requested_symbols": len(instruments),
        "http_200_symbols": sum(x["http_status"] == 200 for x in summaries),
        "payload_received_symbols": successful,
        "clean_schema_symbols": sum(x["status"] == "daily_payload_received" for x in summaries),
        "failed_symbols": len(instruments) - successful,
        "tsetmc_cross_check": {
            "symbols_with_targets": sum(x.get("tsetmc_cross_check", {}).get("target_dates", 0) > 0 for x in summaries),
            "symbols_checked": sum(x.get("tsetmc_cross_check", {}).get("status") == "completed" for x in summaries),
            "symbols_with_source_unavailable": sum(x.get("tsetmc_cross_check", {}).get("status") == "source_unavailable" for x in summaries),
            "target_dates": sum(x.get("tsetmc_cross_check", {}).get("target_dates", 0) for x in summaries),
            "verified_dates": sum(x.get("tsetmc_cross_check", {}).get("verified_dates", 0) for x in summaries),
            "mismatched_dates": sum(x.get("tsetmc_cross_check", {}).get("mismatched_dates", 0) for x in summaries),
            "missing_tsetmc_dates": sum(x.get("tsetmc_cross_check", {}).get("missing_tsetmc_dates", 0) for x in summaries),
            "source_unavailable_symbols": [x["symbol"] for x in summaries if x.get("tsetmc_cross_check", {}).get("status") == "source_unavailable"],
        },
        "mapping_review_symbols": mapping_review_symbols,
        "temporarily_suspended_symbols": temporarily_suspended_symbols,
        "production_readiness": production_readiness,
        "traded_day_missing_price_findings": missing_price_findings,
        "traded_day_missing_price_field_count": sum(
            len(x["missing_fields"]) for x in missing_price_findings
        ),
        "exactly_5000_row_symbols": [x["symbol"] for x in summaries if x.get("row_count") == 5000],
        "history_limit_requested": 5000,
        "row_count_5000_interpretation": "Potential response-size ceiling only; symbols returning exactly 5000 rows require date-range pagination to determine whether older history exists.",
        "aggregate_quality": aggregate,
        "interpretation_policy": {
            "no_trade_days": "Null open/high/low on a zero-volume and zero-trade day are informational, not errors.",
            "traded_days": "Missing open/high/low/close/last on a day with activity is a quality warning.",
            "close_and_last_vs_high_low": "Out-of-range close/last is review-only. A close inside the previous-close-to-daily-VWAP envelope is separately counted as a diagnostic pattern only; this does not prove the exchange formula or validate the source fields.",
            "history": "No minimum row-count threshold; short histories are informational and may reflect recent IPO/listing dates. Exact 5000-row responses are tracked separately and do not block daily quote readiness.",
            "mapping": "Temporarily suspended symbols are reported separately from unresolved mapping reviews; they remain in the portfolio but are excluded from active quote coverage.",
            "prices": "Daily unadjusted data remains in source units (rial); close is official closing price and last is last traded price.",
        },
        "portfolio_data_modified": False,
        "production_price_feed_switched": False,
        "supabase_modified": False,
        "results": summaries,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RAW_OUT.write_text(json.dumps({
        "summary": summary, "results": raw_results
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if successful != len(instruments):
        raise SystemExit("One or more daily-history requests did not return a usable payload")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Read-only ROSHA daily staging monitor; never writes production data."""
import json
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
BASELINE_FILE = ROOT / "reports" / "rosha_daily_staging_baseline.json"
OUT_DIR = ROOT / "artifacts"
RAW_OUT = OUT_DIR / "rosha_daily_staging_raw.json"
SUMMARY_OUT = OUT_DIR / "rosha_daily_staging_summary.json"
BASE_URL = "https://poolick.ir/v1"
API_KEY = os.getenv("ROSHA_KEY", "").strip()
DELAY_SECONDS = 7
AGGREGATE_FIELDS = (
    "row_count", "no_trade_rows", "no_trade_rows_with_null_intraday_prices",
    "traded_rows", "traded_rows_with_missing_prices", "critical_missing_value_rows",
    "invalid_numeric_rows", "invalid_high_low_rows", "close_outside_high_low_rows",
    "last_outside_high_low_rows", "invalid_date_rows", "duplicate_date_rows",
)
COMPARE_FIELDS = (
    "traded_rows_with_missing_prices", "critical_missing_value_rows",
    "invalid_numeric_rows", "invalid_high_low_rows",
    "close_outside_high_low_rows", "last_outside_high_low_rows",
    "invalid_date_rows", "duplicate_date_rows",
)


def latest_dates(rows):
    valid = []
    for row in rows:
        if isinstance(row, dict):
            day = str(row.get("d") or "")
            try:
                datetime.strptime(day, "%Y-%m-%d")
                valid.append((day, row.get("jdate")))
            except ValueError:
                pass
    return max(valid) if valid else (None, None)


def compare_with_baseline(current, baseline):
    baseline_by_symbol = {x["symbol"]: x for x in baseline.get("results", [])}
    comparisons = []
    for item in current:
        old = baseline_by_symbol.get(item["symbol"])
        if not old:
            comparisons.append({
                "symbol": item["symbol"],
                "comparison_status": "not_in_baseline",
            })
            continue
        deltas = {
            field: item.get(field, 0) - old.get(field, 0)
            for field in COMPARE_FIELDS
        }
        comparisons.append({
            "symbol": item["symbol"],
            "baseline_latest_date": old.get("latest_date"),
            "current_latest_date": item.get("latest_date"),
            "latest_date_advanced": (
                item.get("latest_date") > old.get("latest_date")
                if item.get("latest_date") and old.get("latest_date") else None
            ),
            "baseline_row_count": old.get("row_count"),
            "current_row_count": item.get("row_count"),
            "row_count_delta": (
                item.get("row_count", 0) - old.get("row_count", 0)
            ),
            "mapping_status_changed": (
                item.get("mapping_status") != old.get("mapping_status")
                or item.get("mapping_active") != old.get("mapping_active")
            ),
            "quality_deltas": deltas,
        })
    return comparisons


def main():
    if not API_KEY:
        raise SystemExit("Missing ROSHA_KEY repository secret")
    if not MAP_FILE.exists() or not BASELINE_FILE.exists():
        raise SystemExit("Mapping file or staging baseline is missing")

    mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    baseline = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    instruments = mapping.get("instruments", {})
    expected = int(baseline.get("requested_symbols", 0))
    if len(instruments) != expected or expected != 35:
        raise SystemExit(
            f"Unexpected mapping size: found {len(instruments)}, expected {expected}"
        )

    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json",
        "User-Agent": "AGE-ROSHA-Daily-Staging-Monitor/1.0",
    })

    raw_results, summaries = [], []
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for index, (symbol, instrument) in enumerate(instruments.items()):
        if index:
            time.sleep(DELAY_SECONDS)
        code = str(instrument.get("ins_code", "")).strip()
        item = {
            "symbol": symbol,
            "ins_code": code,
            "mapping_active": instrument.get("active"),
            "mapping_status": instrument.get("status"),
            "http_status": None,
            "status": "not_tested",
            "row_count": 0,
            "latest_date": None,
            "latest_jdate": None,
        }
        payload = None
        try:
            if not code:
                item["status"] = "missing_instrument_code"
            else:
                endpoint = f"/instruments/{quote(code, safe='')}/daily"
                response = session.get(BASE_URL + endpoint, timeout=30)
                item["http_status"] = response.status_code
                if response.status_code != 200:
                    item["status"] = "http_error"
                    item["response_excerpt"] = response.text[:300]
                else:
                    try:
                        payload = response.json()
                    except ValueError:
                        item["status"] = "invalid_json"
                        payload = None

                    if payload is not None:
                        if isinstance(payload, dict):
                            rows = payload.get("rows")
                            ticker = payload.get("ticker")
                            response_code = payload.get("ins_code")
                            item["response_ticker"] = ticker
                            item["response_ins_code"] = (
                                str(response_code) if response_code is not None else None
                            )
                            item["ticker_matches_requested"] = ticker == symbol
                            item["ins_code_matches_requested"] = (
                                str(response_code) == code
                                if response_code is not None else None
                            )
                            item["adjusted"] = payload.get("adjusted")
                        elif isinstance(payload, list):
                            rows = payload
                            item["adjusted"] = None
                        else:
                            rows = None

                        if not isinstance(rows, list) or not rows:
                            item["status"] = "empty_or_unrecognized_payload"
                        else:
                            item.update(audit_rows(rows))
                            item["latest_date"], item["latest_jdate"] = latest_dates(rows)
                            mismatch = (
                                item.get("ticker_matches_requested") is False
                                or item.get("ins_code_matches_requested") is False
                            )
                            hard_quality_errors = any((
                                item.get("schema_missing_fields"),
                                item.get("critical_missing_value_rows"),
                                item.get("traded_rows_with_missing_prices"),
                                item.get("invalid_numeric_rows"),
                                item.get("invalid_high_low_rows"),
                                item.get("invalid_date_rows"),
                                item.get("duplicate_date_rows"),
                            ))
                            if mismatch:
                                item["status"] = "payload_received_mapping_mismatch"
                            elif hard_quality_errors:
                                item["status"] = "payload_received_with_quality_warnings"
                            else:
                                item["status"] = "daily_payload_received"
        except requests.RequestException as exc:
            item["status"] = "request_error"
            item["error"] = type(exc).__name__

        raw_results.append({"audit": item, "payload": payload})
        summaries.append(item)
        print(json.dumps(item, ensure_ascii=False))

    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    usable = sum(
        x.get("http_status") == 200 and x.get("status") in {
            "daily_payload_received", "payload_received_with_quality_warnings"
        } for x in summaries
    )
    aggregate = {
        field: sum(x.get(field, 0) for x in summaries)
        for field in AGGREGATE_FIELDS
    }
    comparison = compare_with_baseline(summaries, baseline)
    summary = {
        "source": "ROSHA Market Data API",
        "monitor": "staging_only",
        "monitor_version": "1.0",
        "started_at": started_at,
        "finished_at": finished_at,
        "requested_symbols": len(instruments),
        "http_200_symbols": sum(x.get("http_status") == 200 for x in summaries),
        "payload_received_symbols": usable,
        "clean_schema_symbols": sum(
            x.get("status") == "daily_payload_received" for x in summaries
        ),
        "failed_symbols": len(instruments) - usable,
        "mapping_review_symbols": [
            x["symbol"] for x in summaries if x.get("mapping_active") is False
        ],
        "aggregate_quality": aggregate,
        "baseline": {
            "name": baseline.get("baseline_name"),
            "run_finished_at": baseline.get("baseline_run_finished_at"),
            "comparison": comparison,
        },
        "interpretation_policy": {
            "no_trade_days": "Null open/high/low on zero-volume and zero-trade days are informational.",
            "traded_days": "Missing traded-day prices and critical values are quality warnings.",
            "close_and_last_vs_high_low": "Out-of-range close/last remains review-only; never auto-corrected.",
            "history": "No minimum row-count threshold is applied.",
            "prices": "Daily unadjusted source values remain in rial; close is official close and last is last traded price.",
            "isolation": "This workflow only reads ROSHA and repository reference files; it does not write portfolio, Supabase, or production feed data.",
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
    SUMMARY_OUT.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if usable != len(instruments):
        raise SystemExit("Staging monitor: one or more symbols did not return usable daily data")


if __name__ == "__main__":
    main()

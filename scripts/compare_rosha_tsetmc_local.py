#!/usr/bin/env python3
"""Read-only local comparison of ROSHA daily rows against TSETMC history.

Usage:
  python scripts/compare_rosha_tsetmc_local.py --raw path\\to\\rosha_daily_quality_raw.json

All active instruments in the ROSHA instrument map are queried by default. Use
--symbols to limit the run to a selected subset. Temporarily suspended instruments
are excluded by default. No API keys are used, and no portfolio, Supabase, or
production data is modified.
"""
import argparse
import csv
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAP = ROOT / "data" / "rosha_instrument_map.json"
DEFAULT_OUT = ROOT / "artifacts" / "local_rosha_tsetmc_comparison.json"
DEFAULT_CSV = ROOT / "artifacts" / "local_rosha_tsetmc_comparison.csv"
FIELD_MAP = {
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


def as_number(value):
    if value is None or value == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def normalize_date(value):
    raw = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def extract_rosha_payloads(document):
    """Support the audit artifact's results/raw_results list and direct list form."""
    if isinstance(document, list):
        items = document
    elif isinstance(document, dict):
        items = document.get("results")
        if not isinstance(items, list):
            items = document.get("raw_results")
        if not isinstance(items, list):
            items = document.get("symbols")
        if not isinstance(items, list):
            raise ValueError("Raw JSON has no results/raw_results/symbols list")
    else:
        raise ValueError("Unsupported ROSHA raw JSON root")

    found = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        audit = item.get("audit") if isinstance(item.get("audit"), dict) else item
        symbol = audit.get("symbol")
        payload = item.get("payload")
        if payload is None and isinstance(item.get("data"), (dict, list)):
            payload = item["data"]
        if isinstance(payload, dict):
            rows = payload.get("rows")
        elif isinstance(payload, list):
            rows = payload
        else:
            rows = item.get("rows")
        if symbol and isinstance(rows, list):
            found[str(symbol)] = rows
    return found


def is_tsetmc_no_trade_candidate(row):
    """Conservative heuristic: zero OHLC range plus zero trading activity."""
    activity_fields = ("qTotTran5J", "qTotCap", "zTotTran")
    price_range_fields = ("priceFirst", "priceMax", "priceMin")
    activity = [as_number(row.get(field)) for field in activity_fields]
    price_range = [as_number(row.get(field)) for field in price_range_fields]
    return (
        all(value == 0 for value in activity)
        and all(value == 0 for value in price_range)
    )


def fetch_tsetmc(ins_code, timeout):
    url = (
        "https://cdn.tsetmc.com/api/ClosingPrice/"
        f"GetClosingPriceDailyList/{ins_code}/0"
    )
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "AGE-Local-ROSHA-TSETMC-Comparison/1.0",
    })
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        payload = json.loads(response.read().decode("utf-8-sig"))
    rows = payload.get("closingPriceDaily") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("TSETMC response has no closingPriceDaily list")
    by_date = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        day = normalize_date(row.get("dEven"))
        if day:
            by_date[day] = row
    return len(rows), by_date, url


def compare_symbol(symbol, ins_code, rosha_rows, timeout):
    rosha_by_date = {}
    for row in rosha_rows:
        if isinstance(row, dict):
            day = normalize_date(row.get("d"))
            if day:
                rosha_by_date[day] = row

    try:
        tsetmc_count, tsetmc_by_date, endpoint = fetch_tsetmc(ins_code, timeout)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, RuntimeError) as exc:
        return {
            "symbol": symbol,
            "ins_code": ins_code,
            "status": "tsetmc_unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "rosha_rows_with_valid_dates": len(rosha_by_date),
            "comparisons": [],
        }

    common_dates = sorted(set(rosha_by_date) & set(tsetmc_by_date))
    comparisons = []
    for day in common_dates:
        rr, tr = rosha_by_date[day], tsetmc_by_date[day]
        matched, mismatches, missing = [], {}, []
        no_trade_candidate = is_tsetmc_no_trade_candidate(tr)
        tsetmc_activity = {
            "volume": as_number(tr.get("qTotTran5J")),
            "value": as_number(tr.get("qTotCap")),
            "trades": as_number(tr.get("zTotTran")),
        }
        for rf, tf in FIELD_MAP.items():
            rv, tv = as_number(rr.get(rf)), as_number(tr.get(tf))
            if rv is None and tv is None:
                continue
            if rv is not None and tv is not None and math.isclose(rv, tv, rel_tol=0.0, abs_tol=0.0):
                matched.append(rf)
            elif rv is None or tv is None:
                if rv is None and tv == 0 and rf in ("open", "high", "low"):
                    has_activity = any(value not in (None, 0) for value in tsetmc_activity.values())
                    if has_activity:
                        classification = "tsetmc_zero_price_with_activity"
                    elif no_trade_candidate:
                        classification = "no_trade_candidate"
                    else:
                        classification = "tsetmc_zero_price_anomaly"
                elif rv is None and tv is None:
                    classification = "both_missing"
                elif rv is None:
                    classification = "rosha_missing"
                else:
                    classification = "tsetmc_missing"
                missing.append({
                    "field": rf, "rosha": rv, "tsetmc": tv,
                    "tsetmc_field": tf, "classification": classification,
                })
            else:
                mismatches[rf] = {
                    "rosha": rv, "tsetmc": tv, "difference": rv - tv,
                    "tsetmc_field": tf, "classification": "numeric_mismatch",
                }
        comparisons.append({
            "date": day,
            "status": "matched" if not mismatches and not missing else "field_mismatch_or_missing",
            "tsetmc_no_trade_candidate": no_trade_candidate,
            "tsetmc_activity": tsetmc_activity,
            "matched_fields": matched,
            "mismatches": mismatches,
            "missing_values": missing,
        })

    mismatch_days = sum(x["status"] != "matched" for x in comparisons)
    missing_items = [item for day in comparisons for item in day["missing_values"]]
    mismatch_items = [item for day in comparisons for item in day["mismatches"].values()]
    return {
        "symbol": symbol,
        "ins_code": ins_code,
        "status": "completed",
        "tsetmc_endpoint": endpoint,
        "tsetmc_row_count": tsetmc_count,
        "rosha_rows_with_valid_dates": len(rosha_by_date),
        "rosha_first_date": min(rosha_by_date) if rosha_by_date else None,
        "rosha_last_date": max(rosha_by_date) if rosha_by_date else None,
        "tsetmc_first_date": min(tsetmc_by_date) if tsetmc_by_date else None,
        "tsetmc_last_date": max(tsetmc_by_date) if tsetmc_by_date else None,
        "rosha_1000_row_limit_suspected": len(rosha_by_date) >= 1000,
        "overlapping_dates": len(common_dates),
        "fully_matched_dates": len(comparisons) - mismatch_days,
        "dates_with_differences_or_missing_values": mismatch_days,
        "tsetmc_no_trade_candidate_dates": sum(x["tsetmc_no_trade_candidate"] for x in comparisons),
        "rosha_missing_fields_on_no_trade_candidate_dates": sum(
            item["classification"] == "no_trade_candidate" for item in missing_items
        ),
        "rosha_missing_fields_on_other_dates": sum(
            item["classification"] == "rosha_missing" for item in missing_items
        ),
        "tsetmc_zero_price_with_activity_fields": sum(
            item["classification"] == "tsetmc_zero_price_with_activity" for item in missing_items
        ),
        "tsetmc_zero_price_anomaly_fields": sum(
            item["classification"] == "tsetmc_zero_price_anomaly" for item in missing_items
        ),
        "tsetmc_missing_fields": sum(
            item["classification"] == "tsetmc_missing" for item in missing_items
        ),
        "numeric_mismatch_fields": len(mismatch_items),
        "rosha_only_dates": sorted(set(rosha_by_date) - set(tsetmc_by_date)),
        "tsetmc_only_dates": sorted(set(tsetmc_by_date) - set(rosha_by_date)),
        "comparisons": comparisons,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, help="Path to rosha_daily_quality_raw.json from the audit artifact")
    parser.add_argument("--map", default=str(DEFAULT_MAP), help="Path to data/rosha_instrument_map.json")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="JSON output path")
    parser.add_argument("--csv", default=str(DEFAULT_CSV), help="CSV output path")
    parser.add_argument("--timeout", type=int, default=30, help="Per-symbol HTTP timeout in seconds")
    parser.add_argument(
        "--symbols", nargs="*", default=None,
        help="Optional symbol subset; by default compare every active mapped symbol",
    )
    args = parser.parse_args()

    raw_path, map_path = Path(args.raw), Path(args.map)
    if not raw_path.is_file():
        raise SystemExit(f"ROSHA raw file not found: {raw_path}")
    if not map_path.is_file():
        raise SystemExit(f"Instrument map not found: {map_path}")

    raw_document = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    mapping = json.loads(map_path.read_text(encoding="utf-8-sig"))
    instruments = mapping.get("instruments", {})
    rosha_data = extract_rosha_payloads(raw_document)
    suspended_symbols = [
        symbol for symbol, instrument in instruments.items()
        if instrument.get("status") == "temporarily_suspended"
    ]
    selected_symbols = args.symbols if args.symbols is not None else [
        symbol for symbol, instrument in instruments.items()
        if instrument.get("active", True)
    ]

    results = []
    for index, symbol in enumerate(selected_symbols):
        instrument = instruments.get(symbol) or {}
        ins_code = str(instrument.get("ins_code") or "").strip()
        if not ins_code:
            results.append({"symbol": symbol, "status": "missing_instrument_code", "comparisons": []})
            continue
        rows = rosha_data.get(symbol)
        if rows is None:
            results.append({"symbol": symbol, "ins_code": ins_code,
                            "status": "symbol_missing_from_rosha_raw_artifact", "comparisons": []})
            continue
        result = compare_symbol(symbol, ins_code, rows, args.timeout)
        results.append(result)
        print(f"{symbol}: {result['status']}; overlapping dates={result.get('overlapping_dates', 0)}")
        if index < len(selected_symbols) - 1:
            time.sleep(1)

    output = {
        "report": "Local read-only ROSHA vs TSETMC historical comparison",
        "coverage": {
            "comparison_scope": "explicit_subset" if args.symbols is not None else "all_active_mapped_symbols",
            "selected_symbol_count": len(selected_symbols),
            "raw_symbols_available": len(rosha_data),
            "selected_symbols_missing_from_raw": [
                result["symbol"] for result in results
                if result.get("status") == "symbol_missing_from_rosha_raw_artifact"
            ],
            "selected_symbols_missing_in_map": [
                result["symbol"] for result in results
                if result.get("status") == "missing_instrument_code"
            ],
            "temporarily_suspended_symbols_excluded_by_default": (
                suspended_symbols if args.symbols is None else []
            ),
        },
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_note": "ROSHA rows come from the supplied GitHub Actions audit artifact; TSETMC history is fetched live.",
        "symbols": results,
        "safety": {
            "api_keys_used": False,
            "portfolio_data_modified": False,
            "supabase_modified": False,
            "production_price_feed_switched": False,
            "rosha_values_overwritten": False,
        },
    }
    out_path, csv_path = Path(args.out), Path(args.csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "symbol", "date", "status", "field", "rosha", "tsetmc", "difference", "classification"
        ])
        writer.writeheader()
        for symbol_result in results:
            for day in symbol_result.get("comparisons", []):
                for field, values in day.get("mismatches", {}).items():
                    writer.writerow({
                        "symbol": symbol_result.get("symbol"), "date": day.get("date"),
                        "status": "mismatch", "field": field,
                        "rosha": values.get("rosha"), "tsetmc": values.get("tsetmc"),
                        "difference": values.get("difference"),
                        "classification": values.get("classification", "numeric_mismatch"),
                    })
                for values in day.get("missing_values", []):
                    writer.writerow({
                        "symbol": symbol_result.get("symbol"), "date": day.get("date"),
                        "status": "missing", "field": values.get("field"),
                        "rosha": values.get("rosha"), "tsetmc": values.get("tsetmc"),
                        "classification": values.get("classification", "unclassified"),
                    })
    print(f"JSON report: {out_path}")
    print(f"CSV differences: {csv_path}")
    print("Read-only run complete; portfolio/Supabase/production data were not changed.")


if __name__ == "__main__":
    main()

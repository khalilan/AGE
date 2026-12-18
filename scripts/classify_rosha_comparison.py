#!/usr/bin/env python3
"""Classify a local ROSHA/TSETMC comparison without changing either source.
Numeric disagreements and missing values on potentially traded days require
human review. No source is preferred and no value is repaired or overwritten.
"""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REVIEW_CLASSES = {"numeric_mismatch", "rosha_missing", "tsetmc_missing",
                  "tsetmc_zero_price_with_activity", "both_missing", "unclassified"}
WARNING_CLASSES = {"tsetmc_zero_price_anomaly"}


def classify_symbol(item):
    status = item.get("status")
    if status != "completed":
        return "review_required", [f"comparison_status:{status or 'missing'}"], {}
    comparisons = item.get("comparisons")
    if not isinstance(comparisons, list) or not comparisons:
        return "review_required", ["no_overlapping_dates"], {}

    counts, details = Counter(), []
    for day in comparisons:
        date = day.get("date")
        for field, mismatch in (day.get("mismatches") or {}).items():
            classification = mismatch.get("classification", "numeric_mismatch")
            counts[classification] += 1
            details.append({"date": date, "field": field, "classification": classification,
                            "rosha": mismatch.get("rosha"), "tsetmc": mismatch.get("tsetmc"),
                            "difference": mismatch.get("difference")})
        for missing in day.get("missing_values") or []:
            classification = missing.get("classification", "unclassified")
            counts[classification] += 1
            details.append({"date": date, "field": missing.get("field"),
                            "classification": classification, "rosha": missing.get("rosha"),
                            "tsetmc": missing.get("tsetmc")})

    review = sorted(name for name in REVIEW_CLASSES if counts[name])
    warnings = sorted(name for name in WARNING_CLASSES if counts[name])
    if review:
        level = "review_required"
    elif warnings or item.get("rosha_1000_row_limit_suspected"):
        level = "warning"
    else:
        level = "pass"

    reasons = [f"{name}:{counts[name]}" for name in review + warnings]
    if item.get("rosha_1000_row_limit_suspected"):
        reasons.append("possible_1000_row_response_limit")
    if item.get("rosha_only_dates") or item.get("tsetmc_only_dates"):
        reasons.append("source_date_coverage_differs")
        if level == "pass":
            level = "warning"

    return level, reasons, {
        "classification_counts": dict(sorted(counts.items())),
        "review_details": details,
        "overlapping_dates": item.get("overlapping_dates", len(comparisons)),
        "fully_matched_dates": item.get("fully_matched_dates"),
        "rosha_1000_row_limit_suspected": bool(item.get("rosha_1000_row_limit_suspected")),
        "rosha_only_date_count": len(item.get("rosha_only_dates") or []),
        "tsetmc_only_date_count": len(item.get("tsetmc_only_dates") or []),
    }


def build_report(document):
    symbols = document.get("symbols")
    if not isinstance(symbols, list):
        raise ValueError("Input JSON must contain a symbols array")
    results, totals = [], Counter()
    for item in symbols:
        level, reasons, metrics = classify_symbol(item)
        totals[level] += 1
        results.append({"symbol": item.get("symbol", "unknown"), "quality_status": level,
                        "reasons": reasons, "metrics": metrics})
    return {
        "report": "Conservative ROSHA/TSETMC data quality classification",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_comparison_created_at": document.get("created_at"),
        "coverage": document.get("coverage") or {},
        "summary": {"symbols_received": len(results), "pass": totals["pass"],
                    "warning": totals["warning"], "review_required": totals["review_required"],
                    "automatic_source_preference": False, "automatic_value_correction": False},
        "policy": {
            "pass": "No classified issue was found in the tested overlap window; this is not proof of absolute source accuracy.",
            "warning": "Informational anomalies, possible history truncation, or differing source date coverage.",
            "review_required": "Numeric disagreement, unresolved missing value, unavailable comparison, or absent overlap requires human review.",
            "no_trade_candidate": "Excluded from error counts and retained as informational context.",
            "source_preference": "Neither ROSHA nor TSETMC is treated as ground truth.",
        },
        "symbols": results,
        "safety": {"input_modified": False, "portfolio_data_modified": False,
                   "supabase_modified": False, "production_price_feed_switched": False,
                   "source_values_overwritten": False},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", required=True, help="JSON output from the local comparison script")
    parser.add_argument("--out", default="artifacts/rosha_tsetmc_quality_classification.json")
    args = parser.parse_args()
    source = Path(args.comparison)
    if not source.is_file():
        raise SystemExit(f"Comparison file not found: {source}")
    try:
        document = json.loads(source.read_text(encoding="utf-8-sig"))
        report = build_report(document)
    except (json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"Invalid comparison input: {exc}") from exc
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    print(f"Quality classification: {target}")
    print("Read-only classification complete; no source or portfolio data changed.")


if __name__ == "__main__":
    main()

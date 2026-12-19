#!/usr/bin/env python3
"""Read-only, fail-closed Ayar NAV adapter.

The adapter deliberately does not know or guess a provider endpoint or payload
mapping. Both URLs must be explicitly configured and return the documented
normalized JSON envelope. It never writes source data or calls a live provider
unless invoked with explicit HTTPS URLs.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "ayar-nav.schema.json"
FORMULA = "((marketPrice / navRedemptionPerUnit) - 1) * 100"


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def utc_now():
    return datetime.now(timezone.utc)


def parse_time(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO-8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate_endpoint(url):
    parsed = urlparse(url or "")
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("source URL must be an explicit HTTPS URL without embedded credentials")
    return url


def fetch_json(url, timeout=12):
    """GET only; redirects are rejected, and no credentials are forwarded."""
    validate_endpoint(url)
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "AGE-AyarNAV-ReadOnly/1.0"}, method="GET")
    opener = build_opener(NoRedirectHandler())
    with opener.open(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"source returned HTTP {response.status}")
        content_type = response.headers.get("Content-Type", "").lower()
        if "json" not in content_type:
            raise ValueError("source response is not declared as JSON")
        raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("source response exceeds 1 MB limit")
    return json.loads(raw.decode("utf-8"))


def normalize_observation(payload, configured_url, retrieved_at):
    """Accept only the adapter's documented normalized observation envelope."""
    if not isinstance(payload, dict):
        raise ValueError("observation must be a JSON object")
    if set(payload) - {"value", "asOf", "source"}:
        raise ValueError("observation contains unsupported fields")
    value = payload.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError("observation value must be a positive number")
    as_of = parse_time(payload.get("asOf"))
    source = payload.get("source")
    if not isinstance(source, dict) or not isinstance(source.get("id"), str) or not source["id"].strip() or not isinstance(source.get("name"), str) or not source["name"].strip():
        raise ValueError("source.id and source.name are required")
    if set(source) - {"id", "name", "url", "recordId"}:
        raise ValueError("source metadata contains unsupported fields")
    source_url = source.get("url") or configured_url
    validate_endpoint(source_url)
    normalized_source = {
        "id": source["id"],
        "name": source["name"],
        "url": source_url,
        "retrievedAt": retrieved_at.isoformat().replace("+00:00", "Z"),
        "recordId": source.get("recordId"),
    }
    return {
        "value": value,
        "currency": "IRR",
        "unit": "per_unit",
        "asOf": as_of.isoformat().replace("+00:00", "Z"),
        "source": normalized_source,
        "_parsedAsOf": as_of,
    }


def empty_result(status, issue, retrieved_at, nav_source=None):
    source = {
        "id": "age.ayar_nav_adapter",
        "name": "AGE read-only Ayar NAV adapter",
        "url": None,
        "retrievedAt": retrieved_at.isoformat().replace("+00:00", "Z"),
        "recordId": None,
    }
    return {
        "schemaVersion": "1.0.0",
        "fundSymbol": "عیار",
        "asOf": retrieved_at.isoformat().replace("+00:00", "Z"),
        "navRedemptionPerUnit": None,
        "marketPrice": None,
        "premiumDiscountPct": None,
        "calculation": {
            "formula": FORMULA,
            "calculatedAt": retrieved_at.isoformat().replace("+00:00", "Z"),
            "inputTimestamps": {"nav": None, "marketPrice": None},
            "maxObservationSkewSeconds": 0,
            "status": "not_calculated",
        },
        "source": nav_source or source,
        "sourceStatus": status,
        "quality": {"status": "warning" if status in ("not_checked", "unavailable", "partial", "stale") else "fail",
                    "checks": ["https_required", "read_only_get", "schema_validation"],
                    "issues": [issue]},
    }


def build_observation(nav_payload=None, market_payload=None, nav_url=None, market_url=None,
                      max_skew_seconds=120, max_age_seconds=900, now=None, fetcher=fetch_json):
    now = (now or utc_now()).astimezone(timezone.utc)
    retrieved = now.isoformat().replace("+00:00", "Z")
    if not nav_url and not market_url:
        result = empty_result("not_checked", "not_configured: set AYAR_NAV_SOURCE_URL and AYAR_MARKET_PRICE_SOURCE_URL", now)
        result["sourceStatus"] = "not_checked"
        return result

    nav = market = None
    errors = []
    try:
        if nav_payload is None:
            if not nav_url:
                raise ValueError("NAV source URL is not configured")
            nav_payload = fetcher(nav_url)
        nav = normalize_observation(nav_payload, nav_url, now)
    except Exception as exc:
        errors.append("nav_source: " + str(exc))

    try:
        if market_payload is None:
            if not market_url:
                raise ValueError("independent market-price source URL is not configured")
            market_payload = fetcher(market_url)
        market = normalize_observation(market_payload, market_url, now)
    except Exception as exc:
        errors.append("market_price_source: " + str(exc))

    status = "available" if nav and market else ("error" if errors and not nav else "partial")
    if not nav:
        result = empty_result(status, "; ".join(errors), now)
    else:
        result = empty_result(status, "; ".join(errors) or "awaiting quality checks", now, nav["source"])
        result["asOf"] = nav["asOf"]
        result["navRedemptionPerUnit"] = {k: v for k, v in nav.items() if not k.startswith("_")}
    if market:
        result["marketPrice"] = {k: v for k, v in market.items() if not k.startswith("_")}

    input_times = {"nav": nav["asOf"] if nav else None, "marketPrice": market["asOf"] if market else None}
    calc_status = "rejected_missing_input"
    if nav and market:
        nav_age = (now - nav["_parsedAsOf"]).total_seconds()
        market_age = (now - market["_parsedAsOf"]).total_seconds()
        if nav_age < 0 or market_age < 0 or nav_age > max_age_seconds or market_age > max_age_seconds:
            calc_status = "rejected_invalid_input"
            result["sourceStatus"] = "stale"
            result["quality"]["status"] = "warning"
            result["quality"]["issues"] = ["one or both observations are future-dated or stale"]
        elif abs((nav["_parsedAsOf"] - market["_parsedAsOf"]).total_seconds()) > max_skew_seconds:
            calc_status = "rejected_time_skew"
            result["quality"]["status"] = "warning"
            result["quality"]["issues"] = ["NAV and market-price timestamps exceed configured skew"]
        else:
            result["premiumDiscountPct"] = ((market["value"] / nav["value"]) - 1) * 100
            calc_status = "valid"
            result["quality"]["status"] = "pass"
            result["quality"]["issues"] = []
    result["calculation"] = {
        "formula": FORMULA,
        "calculatedAt": retrieved,
        "inputTimestamps": input_times,
        "maxObservationSkewSeconds": max_skew_seconds,
        "status": calc_status,
    }
    result["quality"]["checks"] = [
        "positive_values", "IRR_per_unit_normalization", "independent_timestamps",
        "max_age_seconds", "max_observation_skew", "no_redirects", "https_only",
    ]
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nav-url", default=os.getenv("AYAR_NAV_SOURCE_URL"))
    parser.add_argument("--market-price-url", default=os.getenv("AYAR_MARKET_PRICE_SOURCE_URL"))
    parser.add_argument("--max-skew-seconds", type=int, default=120)
    parser.add_argument("--max-age-seconds", type=int, default=900)
    parser.add_argument("--out", help="Optional output path; no file is written unless explicitly supplied")
    args = parser.parse_args()
    if args.max_skew_seconds < 0 or args.max_age_seconds <= 0:
        parser.error("skew must be non-negative and max age must be positive")
    try:
        result = build_observation(nav_url=args.nav_url, market_url=args.market_price_url,
                                   max_skew_seconds=args.max_skew_seconds, max_age_seconds=args.max_age_seconds)
    except Exception as exc:
        print(json.dumps({"adapterError": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(output + "\n", encoding="utf-8")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

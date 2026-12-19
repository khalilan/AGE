#!/usr/bin/env python3
"""Read-only NAV adapter for the official Ayar (Mofid) public fund portal.

The portal is official; its JSON route is not publicly documented. Route
discovery follows the public Next.js page metadata and is treated as an
unofficial provider contract until Mofid publishes documentation. No auth,
cookies, writes, redirects, or production integration are used.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "ayar-nav.schema.json"
PORTAL_URL = "https://ayar.mofidfund.com/"
TEHRAN = ZoneInfo("Asia/Tehran")
FLIGHT_PUSH = re.compile(r"<script>self\.__next_f\.push\((.*?)\)</script>", re.DOTALL)
FLIGHT_ROW = re.compile(r"^([0-9a-z]+):(.*)$", re.MULTILINE)


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def require_https(url):
    parsed = urlparse(url or "")
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("only explicit HTTPS URLs without embedded credentials are allowed")
    return url


def http_get(url, expected="application/json", timeout=12):
    require_https(url)
    req = Request(url, headers={"Accept": expected, "User-Agent": "AGE-AyarNAV-ReadOnly/1.0"}, method="GET")
    opener = build_opener(NoRedirectHandler())
    with opener.open(req, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"unexpected HTTP status: {response.status}")
        content_type = response.headers.get("Content-Type", "").lower()
        if expected not in content_type and not (expected == "text/html" and "html" in content_type):
            raise ValueError(f"unexpected content type: {content_type or 'missing'}")
        body = response.read(1_000_001)
        if len(body) > 1_000_000:
            raise ValueError("response exceeds 1 MB limit")
        return body


def _decode_flight_value(value):
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value


def parse_nextjs_flight(html):
    rows = {}
    for match in FLIGHT_PUSH.finditer(html):
        packet = json.loads(match.group(1))
        if not isinstance(packet, list) or len(packet) < 2 or not isinstance(packet[1], str):
            continue
        for row in FLIGHT_ROW.finditer(packet[1]):
            rows[row.group(1)] = _decode_flight_value(row.group(2))
    if not rows:
        raise ValueError("public portal did not expose the expected Next.js page metadata")
    return rows


def find_value(value, key):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if key in item:
                return item[key]
            stack.extend(reversed(list(item.values())))
        elif isinstance(item, list):
            stack.extend(reversed(item))
    return None


def discover_nav_url(html):
    flight = parse_nextjs_flight(html)
    api_path = find_value(flight, "apiPath")
    hive_path = find_value(flight, "hivePath")
    default_fund = find_value(flight, "defaultFund")
    if not isinstance(api_path, str) or not isinstance(hive_path, str) or not isinstance(default_fund, dict):
        raise ValueError("portal metadata is missing apiPath, hivePath, or defaultFund")
    basket_id = default_fund.get("basketId")
    if not isinstance(basket_id, (str, int)) or not str(basket_id).strip():
        raise ValueError("portal default fund has no basketId")
    # apiPath is a host name in the public portal metadata, not a complete URL.
    host = urlparse("https://" + api_path.strip("/"))
    if not host.netloc or host.path not in ("", "/") or host.username or host.password:
        raise ValueError("portal apiPath is not a valid host")
    hive = hive_path.strip("/")
    if not hive or "://" in hive or ".." in hive:
        raise ValueError("portal hivePath is invalid")
    pid = str(basket_id)
    return f"https://{host.netloc}/{hive}/{pid}/{pid}/Nav/GetNavStatistics"


def _positive_number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"{field} must be a positive JSON number")
    return value


def normalize_nav_payload(payload, retrieved_at, portal_url=PORTAL_URL):
    if not isinstance(payload, dict):
        raise ValueError("NAV endpoint response must be a JSON object")
    nav_value = _positive_number(payload.get("etfRedemptionNav"), "etfRedemptionNav")
    date_text, time_text = payload.get("etfDate"), payload.get("time")
    if not isinstance(date_text, str) or not isinstance(time_text, str):
        raise ValueError("etfDate and time are required strings")
    # The fund portal publishes Tehran local date/time; preserve its timezone.
    observed_at = datetime.fromisoformat(f"{date_text}T{time_text}").replace(tzinfo=TEHRAN)
    source = {
        "id": "mofid.ayar.public_fund_portal",
        "name": "Ayar Mofid official public fund portal",
        "url": portal_url,
        "retrievedAt": retrieved_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "recordId": None,
    }
    return nav_value, observed_at, source


def build_nav_observation(home_html=None, nav_payload=None, now=None, fetcher=http_get):
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    retrieved = now.isoformat().replace("+00:00", "Z")
    source = {
        "id": "mofid.ayar.public_fund_portal",
        "name": "Ayar Mofid official public fund portal",
        "url": PORTAL_URL,
        "retrievedAt": retrieved,
        "recordId": None,
    }
    issues = [
        "market_price_not_included_by_nav_only_adapter",
        "provider_api_route_is_not_officially_documented; verify before production use",
    ]
    status, quality_status = "error", "fail"
    nav_observation = None
    observed_at = None
    try:
        if home_html is None:
            home_html = fetcher(PORTAL_URL, "text/html").decode("utf-8")
        nav_url = discover_nav_url(home_html)
        if nav_payload is None:
            nav_payload = json.loads(fetcher(nav_url, "application/json").decode("utf-8"))
        value, observed_at, source = normalize_nav_payload(nav_payload, now)
        nav_observation = {
            "value": value,
            "currency": "IRR",
            "unit": "per_unit",
            "asOf": observed_at.isoformat(),
            "source": source,
        }
        status, quality_status = "partial", "warning"
        issues = [
            "market_price_not_included_by_nav_only_adapter",
            "provider_api_route_is_not_officially_documented; verify before production use",
        ]
    except Exception as exc:
        issues.append("provider_fetch_or_parse_error: " + str(exc))

    result = {
        "schemaVersion": "1.0.0",
        "fundSymbol": "عیار",
        "asOf": observed_at.isoformat() if observed_at else retrieved,
        "navRedemptionPerUnit": nav_observation,
        # The discovered endpoint currently confirms only the instant redemption
        # NAV. Final NAV and other portal columns remain null until their exact
        # provider fields are independently identified.
        "navFinal": None,
        "navInstant": ({
            "date": nav_payload.get("etfDate"),
            "time": nav_payload.get("time"),
            "issue": None,
            "redemption": nav_observation["value"],
            "statistical": None,
            "investmentUnits": None,
            "remainingUnits": None,
            "totalNetAssets": None,
            "source": source,
        } if nav_observation is not None else None),
        "marketPrice": None,
        "premiumDiscountPct": None,
        "calculation": {
            "formula": "((marketPrice / navRedemptionPerUnit) - 1) * 100",
            "calculatedAt": retrieved,
            "inputTimestamps": {
                "nav": observed_at.isoformat() if observed_at else None,
                "marketPrice": None,
            },
            "maxObservationSkewSeconds": 120,
            "status": "rejected_missing_input",
        },
        "source": source,
        "sourceStatus": status,
        "quality": {
            "status": quality_status,
            "checks": [
                "https_only", "redirects_rejected", "read_only_get",
                "portal_identity_metadata", "positive_redemption_nav",
                "tehran_timezone_preserved", "schema_validation",
            ],
            "issues": issues,
        },
    }
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", help="Optional output path; stdout is the default")
    args = parser.parse_args()
    try:
        result = build_nav_observation()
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

#!/usr/bin/env python3
"""Read-only DNS, TCP and anonymous HTTP diagnostics for TSETMC from GitHub Actions."""
import json
import socket
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
MAP_FILE = ROOT / "data" / "rosha_instrument_map.json"
OUT_FILE = ROOT / "artifacts" / "tsetmc_connectivity.json"
TARGET_SYMBOLS = ("عیار", "فجهان", "تکاردان")
HOSTS_PORTS = (("cdn.tsetmc.com", 443), ("cdn.tsetmc.com", 80), ("old.tsetmc.com", 80))
TIMEOUT = 8


def dns_check(host):
    started = time.monotonic()
    try:
        records = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        addresses = sorted({item[4][0] for item in records})
        return {"host": host, "status": "ok", "address_count": len(addresses),
                "elapsed_ms": round((time.monotonic() - started) * 1000)}
    except OSError as exc:
        return {"host": host, "status": "error", "error": type(exc).__name__,
                "elapsed_ms": round((time.monotonic() - started) * 1000)}


def tcp_check(host, port):
    started = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT):
            return {"host": host, "port": port, "status": "connected",
                    "elapsed_ms": round((time.monotonic() - started) * 1000)}
    except OSError as exc:
        return {"host": host, "port": port, "status": "error",
                "error": type(exc).__name__,
                "elapsed_ms": round((time.monotonic() - started) * 1000)}


def get_check(name, url):
    started = time.monotonic()
    request = Request(url, headers={
        "Accept": "application/json,text/plain,*/*",
        "User-Agent": "AGE-TSETMC-Connectivity-Diagnostic/1.0",
    }, method="GET")
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            # Read only a small prefix; no response body or market data is persisted.
            response.read(256)
            return {"name": name, "status": "http_response",
                    "http_status": response.status,
                    "elapsed_ms": round((time.monotonic() - started) * 1000)}
    except HTTPError as exc:
        return {"name": name, "status": "http_response", "http_status": exc.code,
                "elapsed_ms": round((time.monotonic() - started) * 1000)}
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return {"name": name, "status": "error", "error": type(reason).__name__,
                "elapsed_ms": round((time.monotonic() - started) * 1000)}


def main():
    mapping = json.loads(MAP_FILE.read_text(encoding="utf-8"))
    instruments = mapping.get("instruments", {})
    dns = [dns_check(host) for host in ("cdn.tsetmc.com", "old.tsetmc.com")]
    tcp = [tcp_check(host, port) for host, port in HOSTS_PORTS]
    http = []
    for symbol in TARGET_SYMBOLS:
        item = instruments.get(symbol) or {}
        code = str(item.get("ins_code", "")).strip()
        if not code:
            http.append({"symbol": symbol, "status": "missing_instrument_code"})
            continue
        encoded = code
        http.append({"symbol": symbol, **get_check(
            "cdn_https", f"https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceDailyList/{encoded}/0"
        )})
        http.append({"symbol": symbol, **get_check(
            "cdn_http", f"http://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceDailyList/{encoded}/0"
        )})
        legacy_url = "http://old.tsetmc.com/tsev2/data/InstTradeHistory.aspx?" + urlencode(
            {"i": code, "Top": 999999, "A": 0}
        )
        http.append({"symbol": symbol, **get_check("legacy_http", legacy_url)})

    result = {
        "diagnostic": "TSETMC connectivity only; anonymous GET; no API keys or authorization headers",
        "tested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "execution_context": {
            "github_ref": __import__("os").getenv("GITHUB_REF"),
            "github_sha": __import__("os").getenv("GITHUB_SHA"),
            "github_run_id": __import__("os").getenv("GITHUB_RUN_ID"),
        },
        "timeout_seconds": TIMEOUT,
        "dns": dns,
        "tcp": tcp,
        "http": http,
        "market_data_saved": False,
        "portfolio_data_modified": False,
        "supabase_modified": False,
        "production_price_feed_switched": False,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

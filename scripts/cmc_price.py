"""Strict parsing for CoinMarketCap v2 Simple Price responses."""
from __future__ import annotations


def parse_simple_price(payload, asset_id, expected_symbol=None):
    """Return (asset, USD quote) from the documented v2 Simple Price envelope."""
    if not isinstance(payload, dict):
        raise ValueError("CoinMarketCap response must be a JSON object")

    status = payload.get("status") or {}
    if isinstance(status, dict):
        code = status.get("error_code")
        if code not in (None, 0, "0"):
            raise ValueError(
                f"CoinMarketCap API error {code}: {status.get('error_message') or 'unknown error'}"
            )

    data = payload.get("data")
    if isinstance(data, list):
        item = next(
            (row for row in data if isinstance(row, dict) and str(row.get("id")) == str(asset_id)),
            None,
        )
    elif isinstance(data, dict):
        item = data.get(str(asset_id)) or data.get(asset_id)
        if item is None and str(data.get("id", "")) == str(asset_id):
            item = data
    else:
        item = None

    if not isinstance(item, dict):
        raise ValueError(f"CoinMarketCap returned no record for ID {asset_id}")

    if expected_symbol and str(item.get("symbol", "")).upper() != expected_symbol.upper():
        raise ValueError(
            f"CoinMarketCap ID {asset_id} resolved to {item.get('symbol')!r}, "
            f"expected {expected_symbol!r}"
        )

    # v2 Simple Price uses quotes: [{symbol: 'USD', price: ...}].
    # Accept the older quote: {USD: ...} shape for safe backward compatibility.
    quotes = item.get("quotes")
    if quotes is None:
        quotes = item.get("quote")

    if isinstance(quotes, list):
        quote = next(
            (row for row in quotes if isinstance(row, dict)
             and str(row.get("symbol") or row.get("currency") or "").upper() == "USD"),
            None,
        )
    elif isinstance(quotes, dict):
        quote = quotes.get("USD") or quotes
    else:
        quote = None

    if not isinstance(quote, dict) or quote.get("price") is None:
        raise ValueError(
            f"CoinMarketCap record {asset_id} has no USD quote; "
            f"record keys: {sorted(item.keys())}"
        )

    return item, quote

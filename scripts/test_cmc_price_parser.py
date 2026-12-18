import unittest

from cmc_price import parse_simple_price


class CoinMarketCapSimplePriceTests(unittest.TestCase):
    def test_documented_v2_quotes_array(self):
        payload = {
            "data": [{
                "id": 39250, "symbol": "USOon",
                "quotes": [{
                    "symbol": "USD", "price": 135.28,
                    "percent_change_24h": 2.84, "volume_24h": 200340,
                    "market_cap": 3990000, "last_updated": "2026-12-18T12:00:00Z",
                }],
            }],
            "status": {"error_code": "0", "error_message": ""},
        }
        item, quote = parse_simple_price(payload, 39250, "USOon")
        self.assertEqual(item["symbol"], "USOon")
        self.assertEqual(quote["price"], 135.28)
        self.assertEqual(quote["percent_change_24h"], 2.84)

    def test_legacy_quote_object_is_supported(self):
        payload = {"data": [{
            "id": 42896, "symbol": "ANT",
            "quote": {"USD": {"price": 137.0, "last_updated": "2026-12-18T12:00:00Z"}},
        }]}
        _, quote = parse_simple_price(payload, 42896, "ANT")
        self.assertEqual(quote["price"], 137.0)

    def test_wrong_id_symbol_pair_is_rejected(self):
        payload = {"data": [{"id": 39250, "symbol": "OTHER",
                             "quotes": [{"symbol": "USD", "price": 1}]}]}
        with self.assertRaisesRegex(ValueError, "expected 'USOon'"):
            parse_simple_price(payload, 39250, "USOon")

    def test_missing_quote_is_rejected(self):
        payload = {"data": [{"id": 39250, "symbol": "USOon", "quotes": []}]}
        with self.assertRaisesRegex(ValueError, "no USD quote"):
            parse_simple_price(payload, 39250, "USOon")

    def test_api_error_is_rejected(self):
        payload = {"data": [], "status": {"error_code": 429, "error_message": "rate limit"}}
        with self.assertRaisesRegex(ValueError, "API error 429"):
            parse_simple_price(payload, 39250, "USOon")


if __name__ == "__main__":
    unittest.main()

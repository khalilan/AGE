import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("fetch_ayar_nav", ROOT / "scripts" / "fetch_ayar_nav.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


NOW = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
NAV_URL = "https://nav.example.test/normalized"
PRICE_URL = "https://price.example.test/normalized"


def envelope(value, as_of, source_id):
    return {"value": value, "asOf": as_of, "source": {
        "id": source_id, "name": source_id + " synthetic fixture"
    }}


class AyarNavAdapterTests(unittest.TestCase):
    def test_missing_configuration_returns_not_checked_and_null_values(self):
        result = MODULE.build_observation(now=NOW)
        self.assertEqual("not_checked", result["sourceStatus"])
        self.assertIsNone(result["navRedemptionPerUnit"])
        self.assertIsNone(result["marketPrice"])
        self.assertIsNone(result["premiumDiscountPct"])

    def test_valid_independent_observations_calculate_premium(self):
        result = MODULE.build_observation(
            nav_payload=envelope(125000, "2026-12-19T09:59:00Z", "nav-fixture"),
            market_payload=envelope(126000, "2026-12-19T10:00:00Z", "price-fixture"),
            nav_url=NAV_URL, market_url=PRICE_URL, now=NOW, max_skew_seconds=120)
        self.assertEqual("available", result["sourceStatus"])
        self.assertAlmostEqual(0.8, result["premiumDiscountPct"])
        self.assertEqual("valid", result["calculation"]["status"])
        self.assertEqual("nav-fixture", result["navRedemptionPerUnit"]["source"]["id"])
        self.assertEqual("price-fixture", result["marketPrice"]["source"]["id"])

    def test_timestamp_skew_blocks_calculation(self):
        result = MODULE.build_observation(
            nav_payload=envelope(125000, "2026-12-19T09:55:00Z", "nav-fixture"),
            market_payload=envelope(126000, "2026-12-19T10:00:00Z", "price-fixture"),
            nav_url=NAV_URL, market_url=PRICE_URL, now=NOW, max_skew_seconds=120)
        self.assertIsNone(result["premiumDiscountPct"])
        self.assertEqual("rejected_time_skew", result["calculation"]["status"])

    def test_stale_or_future_observation_blocks_calculation(self):
        result = MODULE.build_observation(
            nav_payload=envelope(125000, "2026-12-19T09:00:00Z", "nav-fixture"),
            market_payload=envelope(126000, "2026-12-19T10:00:00Z", "price-fixture"),
            nav_url=NAV_URL, market_url=PRICE_URL, now=NOW, max_age_seconds=300)
        self.assertIsNone(result["premiumDiscountPct"])
        self.assertEqual("stale", result["sourceStatus"])

    def test_null_or_nonpositive_value_is_rejected_without_guessing(self):
        result = MODULE.build_observation(
            nav_payload=envelope(0, "2026-12-19T09:59:00Z", "nav-fixture"),
            market_payload=envelope(126000, "2026-12-19T10:00:00Z", "price-fixture"),
            nav_url=NAV_URL, market_url=PRICE_URL, now=NOW)
        self.assertIsNone(result["navRedemptionPerUnit"])
        self.assertIsNone(result["premiumDiscountPct"])
        self.assertIn("nav_source:", result["quality"]["issues"][0])

    def test_missing_market_source_never_reuses_other_price(self):
        result = MODULE.build_observation(
            nav_payload=envelope(125000, "2026-12-19T09:59:00Z", "nav-fixture"),
            nav_url=NAV_URL, now=NOW)
        self.assertIsNotNone(result["navRedemptionPerUnit"])
        self.assertIsNone(result["marketPrice"])
        self.assertIsNone(result["premiumDiscountPct"])
        self.assertEqual("rejected_missing_input", result["calculation"]["status"])

    def test_non_https_or_credential_urls_are_rejected(self):
        for url in ("http://example.test/nav", "https://user:pass@example.test/nav"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                MODULE.validate_endpoint(url)

    def test_fetcher_receives_only_explicit_configured_urls(self):
        calls = []
        def fake_fetch(url):
            calls.append(url)
            return envelope(100, "2026-12-19T10:00:00Z", "fixture")
        MODULE.build_observation(nav_url=NAV_URL, market_url=PRICE_URL,
                                 fetcher=fake_fetch, now=NOW)
        self.assertEqual([NAV_URL, PRICE_URL], calls)


if __name__ == "__main__":
    unittest.main()

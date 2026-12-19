import importlib.util
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("fetch_ayar_nika_nav", ROOT / "scripts" / "fetch_ayar_nika_nav.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

NOW = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)


def portal_html():
    chunk = (
        '0:' + json.dumps({
            "apiPath": "api.example.test",
            "hivePath": "vhive/HivePortal",
            "defaultFund": {"basketId": "12", "fundId": "12"},
        }, separators=(",", ":"))
    )
    return '<html><script>self.__next_f.push(' + json.dumps([1, chunk]) + ')</script></html>'


def nav_payload():
    return {"etfRedemptionNav": 665289, "etfIssuanceNav": 668324,
            "etfDate": "2026-12-19", "time": "13:30:00"}


class AyarNikaNavTests(unittest.TestCase):
    def test_discovers_route_from_portal_metadata_without_guessing_ids(self):
        url = MODULE.discover_nav_url(portal_html())
        self.assertEqual(
            "https://api.example.test/vhive/HivePortal/12/12/Nav/GetNavStatistics", url
        )

    def test_maps_redemption_nav_and_preserves_tehran_timezone(self):
        result = MODULE.build_nav_observation(
            home_html=portal_html(), nav_payload=nav_payload(), now=NOW
        )
        self.assertEqual("partial", result["sourceStatus"])
        self.assertEqual(665289, result["navRedemptionPerUnit"]["value"])
        self.assertEqual("IRR", result["navRedemptionPerUnit"]["currency"])
        self.assertEqual("per_unit", result["navRedemptionPerUnit"]["unit"])
        self.assertIsNone(result["navFinal"])
        self.assertEqual("2026-12-19", result["navInstant"]["date"])
        self.assertEqual("13:30:00", result["navInstant"]["time"])
        self.assertEqual(665289, result["navInstant"]["redemption"])
        self.assertIsNone(result["navInstant"]["issue"])
        self.assertIsNone(result["navInstant"]["totalNetAssets"])
        self.assertTrue(result["navRedemptionPerUnit"]["asOf"].endswith("+03:30"))
        self.assertIsNone(result["marketPrice"])
        self.assertIsNone(result["premiumDiscountPct"])
        self.assertEqual("rejected_missing_input", result["calculation"]["status"])

    def test_visual_audit_fixture_is_consistent_but_not_treated_as_api_data(self):
        fixture_path = ROOT / "tests" / "fixtures" / "ayar_portal_visual_snapshot.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual("manual_visual_observation", fixture["evidenceType"])
        self.assertIn("not an API response", fixture["limitations"][0])
        for snapshot in (fixture["final"], fixture["instant"]):
            self.assertEqual(
                5_895_000_000,
                snapshot["investmentUnits"] + snapshot["remainingUnits"],
            )
            implied_nav = snapshot["totalNetAssets"] / snapshot["investmentUnits"]
            self.assertLessEqual(abs(implied_nav - snapshot["redemption"]), 0.5)
        self.assertEqual(682881, fixture["final"]["redemption"])
        self.assertEqual(667423, fixture["instant"]["redemption"])
        self.assertEqual("1405/09/28", fixture["instant"]["date"])
        self.assertEqual("17:58:03", fixture["instant"]["time"])

    def test_missing_portal_metadata_fails_closed(self):
        result = MODULE.build_nav_observation(
            home_html="<html>no portal config</html>", nav_payload=nav_payload(), now=NOW
        )
        self.assertEqual("error", result["sourceStatus"])
        self.assertIsNone(result["navRedemptionPerUnit"])

    def test_missing_or_nonpositive_redemption_nav_is_rejected(self):
        bad = nav_payload()
        bad["etfRedemptionNav"] = 0
        result = MODULE.build_nav_observation(
            home_html=portal_html(), nav_payload=bad, now=NOW
        )
        self.assertEqual("error", result["sourceStatus"])
        self.assertIsNone(result["navRedemptionPerUnit"])

    def test_redirects_and_non_https_urls_are_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.require_https("http://api.example.test/nav")
        with self.assertRaises(ValueError):
            MODULE.require_https("https://user:pass@api.example.test/nav")

    def test_flight_parser_requires_expected_metadata(self):
        with self.assertRaises(ValueError):
            MODULE.discover_nav_url("<html><script>not flight data</script></html>")


if __name__ == "__main__":
    unittest.main()

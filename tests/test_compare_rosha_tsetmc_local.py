import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from compare_rosha_tsetmc_local import compare_symbol


DATE = "2026-12-19"


def tsetmc_row(**overrides):
    row = {
        "dEven": "20261219",
        "priceFirst": 100,
        "priceMax": 110,
        "priceMin": 90,
        "pClosing": 105,
        "pDrCotVal": 105,
        "priceYesterday": 100,
        "qTotTran5J": 1000,
        "qTotCap": 105000,
        "zTotTran": 10,
    }
    row.update(overrides)
    return row


def rosha_row(**overrides):
    row = {
        "d": DATE,
        "open": 100,
        "high": 110,
        "low": 90,
        "close": 105,
        "last": 105,
        "prev_close": 100,
        "volume": 1000,
        "value": 105000,
        "trades": 10,
    }
    row.update(overrides)
    return row


class TsetmcZeroPriceClassificationTests(unittest.TestCase):
    def compare(self, rosha, tsetmc):
        with patch(
            "compare_rosha_tsetmc_local.fetch_tsetmc",
            return_value=(1, {DATE: tsetmc}, "mock://tsetmc"),
        ):
            return compare_symbol("نماد", "123", [rosha], timeout=1)

    def test_zero_price_with_activity_is_not_a_numeric_mismatch(self):
        result = self.compare(
            rosha_row(open=692000),
            tsetmc_row(priceFirst=0),
        )
        day = result["comparisons"][0]
        self.assertEqual(day["missing_values"][0]["classification"],
                         "tsetmc_zero_price_with_activity")
        self.assertEqual(result["tsetmc_zero_price_with_activity_fields"], 1)
        self.assertEqual(result["numeric_mismatch_fields"], 0)

    def test_zero_price_on_no_trade_candidate_is_informational(self):
        result = self.compare(
            rosha_row(open=12, high=15, low=10, volume=0, value=0, trades=0),
            tsetmc_row(
                priceFirst=0, priceMax=0, priceMin=0,
                qTotTran5J=0, qTotCap=0, zTotTran=0,
            ),
        )
        day = result["comparisons"][0]
        self.assertTrue(day["tsetmc_no_trade_candidate"])
        self.assertEqual(
            {x["classification"] for x in day["missing_values"]},
            {"no_trade_candidate"},
        )
        self.assertEqual(result["numeric_mismatch_fields"], 0)
        self.assertEqual(result["tsetmc_zero_price_anomaly_fields"], 0)

    def test_zero_price_without_activity_but_not_no_trade_is_separate_anomaly(self):
        result = self.compare(
            rosha_row(open=55, high=50, low=40, volume=0, value=0, trades=0),
            tsetmc_row(
                priceFirst=0, priceMax=50, priceMin=40,
                qTotTran5J=0, qTotCap=0, zTotTran=0,
            ),
        )
        day = result["comparisons"][0]
        self.assertFalse(day["tsetmc_no_trade_candidate"])
        self.assertEqual(day["missing_values"][0]["classification"],
                         "tsetmc_zero_price_anomaly")
        self.assertEqual(result["tsetmc_zero_price_anomaly_fields"], 1)
        self.assertEqual(result["numeric_mismatch_fields"], 0)

    def test_nonzero_numeric_disagreement_remains_a_numeric_mismatch(self):
        result = self.compare(
            rosha_row(open=101),
            tsetmc_row(priceFirst=100),
        )
        day = result["comparisons"][0]
        self.assertEqual(day["mismatches"]["open"]["classification"],
                         "numeric_mismatch")
        self.assertEqual(result["numeric_mismatch_fields"], 1)
        self.assertEqual(result["tsetmc_zero_price_with_activity_fields"], 0)


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classify_rosha_comparison import build_report, classify_symbol


def comparison(symbol="نماد", **overrides):
    item = {
        "symbol": symbol,
        "status": "completed",
        "overlapping_dates": 1,
        "fully_matched_dates": 1,
        "rosha_1000_row_limit_suspected": False,
        "rosha_only_dates": [],
        "tsetmc_only_dates": [],
        "comparisons": [{
            "date": "2026-01-01",
            "status": "matched",
            "mismatches": {},
            "missing_values": [],
        }],
    }
    item.update(overrides)
    return item


class ClassificationTests(unittest.TestCase):
    def test_clean_overlap_passes(self):
        self.assertEqual(classify_symbol(comparison())[0], "pass")

    def test_numeric_mismatch_requires_review(self):
        item = comparison(comparisons=[{
            "date": "2026-01-01", "status": "field_mismatch_or_missing",
            "mismatches": {"close": {"rosha": 101, "tsetmc": 100, "difference": 1,
                                     "classification": "numeric_mismatch"}},
            "missing_values": [],
        }])
        self.assertEqual(classify_symbol(item)[0], "review_required")

    def test_no_trade_candidate_is_informational(self):
        item = comparison(comparisons=[{
            "date": "2026-01-01", "status": "field_mismatch_or_missing",
            "mismatches": {},
            "missing_values": [{"field": "open", "rosha": None, "tsetmc": 0,
                                "classification": "no_trade_candidate"}],
        }])
        self.assertEqual(classify_symbol(item)[0], "pass")

    def test_zero_price_anomaly_is_warning(self):
        item = comparison(comparisons=[{
            "date": "2026-01-01", "status": "field_mismatch_or_missing",
            "mismatches": {},
            "missing_values": [{"field": "high", "rosha": None, "tsetmc": 0,
                                "classification": "tsetmc_zero_price_anomaly"}],
        }])
        self.assertEqual(classify_symbol(item)[0], "warning")

    def test_possible_history_limit_is_warning(self):
        self.assertEqual(
            classify_symbol(comparison(rosha_1000_row_limit_suspected=True))[0],
            "warning",
        )

    def test_unavailable_comparison_requires_review(self):
        self.assertEqual(
            classify_symbol(comparison(status="tsetmc_unavailable"))[0],
            "review_required",
        )

    def test_report_never_selects_or_corrects_source(self):
        report = build_report({"symbols": [comparison()]})
        self.assertFalse(report["summary"]["automatic_source_preference"])
        self.assertFalse(report["summary"]["automatic_value_correction"])
        self.assertFalse(report["safety"]["source_values_overwritten"])


if __name__ == "__main__":
    unittest.main()

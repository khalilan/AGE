import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]


def load_schema(name):
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def source():
    return {"id": "fixture", "name": "synthetic test fixture", "retrievedAt": "2026-12-19T10:00:00Z"}


def quality():
    return {"status": "pass", "checks": ["fixture"], "issues": []}


def nav_fixture():
    return {
        "schemaVersion": "1.0.0",
        "fundSymbol": "عیار",
        "asOf": "2026-12-19T10:00:00Z",
        "navRedemptionPerUnit": {
            "value": 125000,
            "currency": "IRR",
            "unit": "per_unit",
            "asOf": "2026-12-19T09:59:00Z",
            "source": source(),
        },
        "marketPrice": {
            "value": 126000,
            "currency": "IRR",
            "unit": "per_unit",
            "asOf": "2026-12-19T10:00:00Z",
            "source": source(),
        },
        "premiumDiscountPct": 0.8,
        "calculation": {
            "formula": "((marketPrice / navRedemptionPerUnit) - 1) * 100",
            "calculatedAt": "2026-12-19T10:00:01Z",
            "inputTimestamps": {"nav": "2026-12-19T09:59:00Z", "marketPrice": "2026-12-19T10:00:00Z"},
            "maxObservationSkewSeconds": 120,
            "status": "valid",
        },
        "source": source(),
        "sourceStatus": "available",
        "quality": quality(),
    }


def fundamentals_fixture():
    amount_fields = {
        "operatingRevenue": 1000,
        "costOfRevenue": 600,
        "grossProfit": 400,
        "operatingProfit": 250,
        "netProfit": 200,
        "reportedEPS": 120,
    }
    return {
        "schemaVersion": "1.0.0",
        "symbol": "نمادآزمایشی",
        "issuer": {"issuerId": "fixture-issuer", "name": "Synthetic issuer"},
        "filing": {
            "reportId": "fixture-report-1",
            "reportType": "annual",
            "consolidation": "non_consolidated",
            "periodStart": "2025-01-01",
            "periodEnd": "2025-12-31",
            "publishedAt": "2026-03-20T08:00:00Z",
            "version": 1,
            "supersedesReportId": None,
            "restated": False,
        },
        "source": source(),
        "sourceStatus": "available",
        "quality": quality(),
        "financials": {
            "currency": "IRR",
            "unitScale": 1,
            "incomeStatement": amount_fields,
            "balanceSheet": {
                "currentAssets": 900,
                "nonCurrentAssets": 1100,
                "currentLiabilities": 400,
                "nonCurrentLiabilities": 300,
                "equity": 1300,
                "cashAndCashEquivalents": 100,
            },
            "cashFlow": {"operating": 180, "investing": -50, "financing": -20},
        },
        "monthlyActivity": [{
            "month": "2025-12-01",
            "productOrService": "Synthetic product",
            "quantity": 10,
            "quantityUnit": "ton",
            "salesAmount": 500,
            "currency": "IRR",
            "unitScale": 1,
            "unitPrice": 50,
        }],
        "derived": {
            "eps": {
                "value": 120,
                "currency": "IRR",
                "basis": "reported_annual",
                "periodEnd": "2025-12-31",
                "source": "fixture-report-1",
            },
            "pe": {
                "value": 10,
                "price": 1200,
                "priceAsOf": "2026-12-19T10:00:00Z",
                "epsBasis": "reported_annual",
                "calculatedAt": "2026-12-19T10:00:01Z",
                "status": "valid",
            },
        },
    }


class FundamentalSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nav_schema = load_schema("ayar-nav.schema.json")
        cls.fundamentals_schema = load_schema("issuer-fundamentals.schema.json")
        cls.format_checker = FormatChecker()

    def assert_valid(self, schema, instance):
        errors = list(Draft202012Validator(schema, format_checker=self.format_checker).iter_errors(instance))
        self.assertEqual([], [error.message for error in errors])

    def assert_invalid(self, schema, instance):
        errors = list(Draft202012Validator(schema, format_checker=self.format_checker).iter_errors(instance))
        self.assertTrue(errors, "Expected fixture to fail schema validation")

    def test_nav_valid_synthetic_fixture(self):
        self.assert_valid(self.nav_schema, nav_fixture())

    def test_nav_allows_unavailable_values_as_null(self):
        item = nav_fixture()
        item["navRedemptionPerUnit"] = None
        item["marketPrice"] = None
        item["premiumDiscountPct"] = None
        item["calculation"] = None
        item["sourceStatus"] = "unavailable"
        item["quality"] = {"status": "warning", "checks": [], "issues": ["No verified observation"]}
        self.assert_valid(self.nav_schema, item)

    def test_nav_rejects_wrong_fund_symbol_and_currency(self):
        item = nav_fixture()
        item["fundSymbol"] = "NOT-AYAR"
        item["navRedemptionPerUnit"]["currency"] = "IRT"
        self.assert_invalid(self.nav_schema, item)

    def test_nav_rejects_missing_provenance_and_unknown_fields(self):
        item = nav_fixture()
        del item["source"]["retrievedAt"]
        item["untrackedValue"] = 1
        self.assert_invalid(self.nav_schema, item)

    def test_fundamentals_valid_synthetic_fixture(self):
        self.assert_valid(self.fundamentals_schema, fundamentals_fixture())

    def test_fundamentals_allow_unreported_values_as_null(self):
        item = fundamentals_fixture()
        item["financials"]["incomeStatement"]["netProfit"] = None
        item["financials"]["balanceSheet"]["equity"] = None
        item["financials"]["cashFlow"]["operating"] = None
        item["monthlyActivity"] = None
        item["derived"]["eps"] = None
        item["derived"]["pe"] = None
        item["sourceStatus"] = "partial"
        self.assert_valid(self.fundamentals_schema, item)

    def test_fundamentals_reject_unknown_period_type_and_currency(self):
        item = fundamentals_fixture()
        item["filing"]["reportType"] = "guessed"
        item["financials"]["currency"] = "USD"
        self.assert_invalid(self.fundamentals_schema, item)

    def test_fundamentals_require_period_version_and_source(self):
        item = fundamentals_fixture()
        del item["filing"]["publishedAt"]
        del item["source"]["id"]
        self.assert_invalid(self.fundamentals_schema, item)

    def test_fundamentals_reject_untracked_fields(self):
        item = fundamentals_fixture()
        item["derived"]["pe"]["estimated"] = True
        self.assert_invalid(self.fundamentals_schema, item)


if __name__ == "__main__":
    unittest.main()

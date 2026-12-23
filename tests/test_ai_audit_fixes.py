import unittest

import pandas as pd

import analysis_callbacks
from data_fetchers import normalize_dividend_yield_pct


class TestDividendYieldNormalization(unittest.TestCase):
    def test_aapl_sub_one_percent_not_multiplied_by_100(self):
        # yfinance 1.x returns 0.33 meaning 0.33%, NOT 33%
        info = {
            "dividendYield": 0.33,
            "trailingAnnualDividendYield": 0.0033,
            "dividendRate": 1.04,
            "currentPrice": 315.0,
            "currency": "USD",
        }
        self.assertAlmostEqual(normalize_dividend_yield_pct(info), 0.33, places=2)
        # Also verify build_technical_facts omits <3.5% yield instead of emitting 33.0%
        facts = analysis_callbacks.build_technical_facts(
            {"company_info_dict": info, "current_price": 315.0},
            "AAPL",
            include_live_lookups=False,
        )
        self.assertNotIn("dividend_yield", facts)

    def test_msft_and_nvda_without_trailing_field(self):
        self.assertAlmostEqual(normalize_dividend_yield_pct({"dividendYield": 0.89}), 0.89, places=2)
        self.assertAlmostEqual(normalize_dividend_yield_pct({"dividendYield": 0.73}), 0.73, places=2)

    def test_bpl_uk_yield_preserved_and_included(self):
        info = {
            "dividendYield": 4.74,
            "trailingAnnualDividendYield": 0.0474,
            "currency": "GBp",
        }
        self.assertAlmostEqual(normalize_dividend_yield_pct(info), 4.74, places=2)
        facts = analysis_callbacks.build_technical_facts(
            {"company_info_dict": info, "current_price": 6.0},
            "BP.L",
            include_live_lookups=False,
        )
        self.assertEqual(facts.get("dividend_yield"), 4.74)

    def test_legacy_decimal_yield_detected_via_crosscheck(self):
        info = {
            "dividendYield": 0.0033,
            "trailingAnnualDividendYield": 0.0033,
            "currency": "USD",
        }
        self.assertAlmostEqual(normalize_dividend_yield_pct(info), 0.33, places=2)


if __name__ == "__main__":
    unittest.main()

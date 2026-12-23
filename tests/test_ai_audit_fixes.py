import unittest

import pandas as pd

from unittest.mock import MagicMock, patch

import ai_engine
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

    def test_ui_and_valuation_dividend_yield_units_not_100x(self):
        # Verify percentage-point values for AAPL/MSFT/BP.L and decimal conversion in valuation path
        for raw, ref, expected_pct in (
            (0.33, 0.0033, 0.33),
            (0.89, 0.0089, 0.89),
            (4.74, 0.0474, 4.74),
        ):
            pct = normalize_dividend_yield_pct(
                {"dividendYield": raw, "trailingAnnualDividendYield": ref}
            )
            self.assertAlmostEqual(pct, expected_pct, places=2)
            self.assertLess(pct, 10.0)  # never 100x inflated
            dec = pct / 100.0
            self.assertAlmostEqual(dec, ref, places=4)

        # Ensure data_fetchers.py Consumer Defensive PE premium uses normalized pct / 100.0
        src = open("data_fetchers.py", encoding="utf-8").read()
        self.assertIn("div_yield_pct = normalize_dividend_yield_pct(info) or 0.0", src)
        self.assertIn("dividend_yield = div_yield_pct / 100.0", src)


class TestUKCurrencyUnits(unittest.TestCase):
    def test_hsbal_pence_converted_to_gbp_including_ma200_and_target(self):
        idx = pd.date_range("2024-01-01", periods=205, freq="D")
        df = pd.DataFrame({"Close": [1385.35] * 205, "Volume": [1000] * 205}, index=idx)
        info = {
            "currency": "GBp",
            "fiftyTwoWeekHigh": 1610.0,
            "fiftyTwoWeekLow": 1119.0,
        }
        fake_ticker = MagicMock()
        fake_ticker.calendar = {}
        fake_ticker.earnings_dates = None
        fake_ticker.get_analyst_price_targets.return_value = {"mean": 1538.82}
        fake_ticker.get_recommendations.return_value = None
        fake_ticker.insider_transactions = None

        with (
            patch("yfinance.Ticker", return_value=fake_ticker),
            patch("news_feed.fetch_headlines", return_value=[]),
        ):
            facts = analysis_callbacks.build_technical_facts(
                {
                    "data_df": df.to_dict("records"),
                    "data_df_index": idx.strftime("%Y-%m-%d %H:%M:%S").tolist(),
                    "company_info_dict": info,
                    "current_price": 1350.0,
                },
                "HSBA.L",
                include_live_lookups=True,
            )

        self.assertEqual(facts["currency"], "GBP")
        self.assertEqual(facts["price_unit"], "GBP (£)")
        self.assertEqual(facts["week_52_high_price"], 16.10)
        self.assertEqual(facts["week_52_low_price"], 11.19)
        self.assertEqual(facts["ma_200"], 13.85)
        self.assertEqual(facts["analyst_target_mean"], 15.39)

        enriched = ai_engine._enrich_facts(facts)
        self.assertEqual(enriched["week_52_high_price"], "£16.10")
        self.assertEqual(enriched["week_52_low_price"], "£11.19")
        self.assertEqual(enriched["ma_200"], "£13.85")
        self.assertEqual(enriched["analyst_target_mean"], "£15.39")

    def test_bpl_pence_converted_and_gbx_formatted_as_pence(self):
        facts = analysis_callbacks.build_technical_facts(
            {
                "company_info_dict": {
                    "currency": "GBp",
                    "fiftyTwoWeekHigh": 638.54,
                    "fiftyTwoWeekLow": 413.30,
                },
                "current_price": 520.0,
            },
            "BP.L",
            include_live_lookups=False,
        )
        self.assertEqual(facts["week_52_high_price"], 6.39)
        self.assertEqual(facts["week_52_low_price"], 4.13)
        self.assertEqual(facts["currency"], "GBP")

        # Explicit GBX (pence) unit must render with 'p', never '£'
        gbx_enriched = ai_engine._enrich_facts(
            {"currency": "GBX", "price_unit": "GBX (pence)", "ma_200": 638.54}
        )
        self.assertEqual(gbx_enriched["ma_200"], "638.54p")

    def test_hsbal_trailing_nan_and_no_double_conversion_percentages_unchanged(self):
        from data_fetchers import calculate_price_change

        # 1. Trailing NaN bar must not make calculate_price_change return NaN
        idx = pd.date_range("2024-01-01", periods=206, freq="D")
        closes = [1385.35] * 204 + [1350.0, float("nan")]
        df = pd.DataFrame({"Close": closes, "Volume": [1000] * 206}, index=idx)
        px, chg, _ = calculate_price_change(df)
        self.assertEqual(px, 1350.0)
        self.assertFalse(pd.isna(chg))

        # 2. build_technical_facts recovers current_price if caller passed NaN,
        # converts pence -> GBP once, includes 52w high/low & upside %
        info_pence = {
            "currency": "GBp",
            "fiftyTwoWeekHigh": 1610.0,
            "fiftyTwoWeekLow": 1119.0,
        }
        fake_ticker = MagicMock()
        fake_ticker.calendar = {}
        fake_ticker.earnings_dates = None
        fake_ticker.get_analyst_price_targets.return_value = {"mean": 1538.82}
        fake_ticker.get_recommendations.return_value = None
        fake_ticker.insider_transactions = None

        with (
            patch("yfinance.Ticker", return_value=fake_ticker),
            patch("news_feed.fetch_headlines", return_value=[]),
        ):
            facts_from_pence = analysis_callbacks.build_technical_facts(
                {
                    "data_df": df.to_dict("records"),
                    "data_df_index": idx.strftime("%Y-%m-%d %H:%M:%S").tolist(),
                    "company_info_dict": info_pence,
                    "current_price": float("nan"),
                },
                "HSBA.L",
                include_live_lookups=True,
            )

        self.assertEqual(facts_from_pence["price_unit"], "GBP (£)")
        self.assertEqual(facts_from_pence["week_52_high_price"], 16.10)
        self.assertEqual(facts_from_pence["week_52_low_price"], 11.19)
        self.assertEqual(facts_from_pence["ma_200"], 13.85)
        self.assertEqual(facts_from_pence["analyst_target_mean"], 15.39)
        self.assertIn("pct_from_52w_high", facts_from_pence)
        self.assertIn("pct_from_52w_low", facts_from_pence)
        self.assertIn("analyst_target_upside_pct", facts_from_pence)

        # 3. Already-GBP values with _prices_in_gbp=True MUST NOT be divided again,
        # and percentages must be unit-independent (identical to pence computation)
        df_gbp = pd.DataFrame({"Close": [c / 100.0 if pd.notna(c) else float("nan") for c in closes], "Volume": [1000] * 206}, index=idx)
        info_gbp = {
            "currency": "GBP",
            "fiftyTwoWeekHigh": 16.10,
            "fiftyTwoWeekLow": 11.19,
            "_prices_in_gbp": True,
        }
        fake_ticker.get_analyst_price_targets.return_value = {"mean": 15.3882}
        with (
            patch("yfinance.Ticker", return_value=fake_ticker),
            patch("news_feed.fetch_headlines", return_value=[]),
        ):
            facts_from_gbp = analysis_callbacks.build_technical_facts(
                {
                    "data_df": df_gbp.to_dict("records"),
                    "data_df_index": idx.strftime("%Y-%m-%d %H:%M:%S").tolist(),
                    "company_info_dict": info_gbp,
                    "current_price": 13.50,
                },
                "HSBA.L",
                include_live_lookups=True,
            )

        self.assertEqual(facts_from_gbp["week_52_high_price"], 16.10)
        self.assertEqual(facts_from_gbp["week_52_low_price"], 11.19)
        self.assertEqual(facts_from_gbp["pct_from_52w_high"], facts_from_pence["pct_from_52w_high"])
        self.assertEqual(facts_from_gbp["pct_from_52w_low"], facts_from_pence["pct_from_52w_low"])
        self.assertEqual(facts_from_gbp["analyst_target_upside_pct"], facts_from_pence["analyst_target_upside_pct"])


class TestFieldLabelsAndNewsFiltering(unittest.TestCase):
    def test_volume_and_volatility_have_distinct_unambiguous_labels(self):
        import numpy as np
        idx = pd.date_range("2024-01-01", periods=60, freq="D")
        closes = [100.0 + (i % 2) * (0.2 if i < 50 else 3.0) for i in range(60)]
        volumes = [1000] * 59 + [2500]
        df = pd.DataFrame({"Close": closes, "Volume": volumes}, index=idx)
        facts = analysis_callbacks.build_technical_facts(
            {
                "data_df": df.to_dict("records"),
                "data_df_index": idx.strftime("%Y-%m-%d %H:%M:%S").tolist(),
                "company_info_dict": {"currency": "USD"},
                "current_price": closes[-1],
            },
            "TEST",
            include_live_lookups=False,
        )
        self.assertIn("daily_trading_volume_change_pct", facts)
        self.assertIn("short_term_price_volatility_change_pct", facts)
        self.assertNotIn("volume_change_pct", facts)
        self.assertNotIn("volatility_change_pct", facts)
        self.assertNotEqual(
            facts["daily_trading_volume_change_pct"],
            facts["short_term_price_volatility_change_pct"],
        )

    def test_news_filter_keeps_stock_matches_and_omits_unrelated_headlines(self):
        headlines = [
            {"title": "Wealthy Asian buyers spend millions on homes in the Swiss Alps"},
            {"title": "JPMorgan Chase reports higher net interest income"},
            {"title": "Crypto market swings ahead of macro data"},
        ]
        matched = analysis_callbacks.filter_stock_headlines(headlines, "JPM", company_name="JPMorgan Chase & Co.")
        self.assertEqual(matched, ["JPMorgan Chase reports higher net interest income"])

        none_matched = analysis_callbacks.filter_stock_headlines(headlines, "JNJ", company_name="Johnson & Johnson")
        self.assertEqual(none_matched, [])

        fake_ticker = MagicMock()
        fake_ticker.calendar = {}
        fake_ticker.earnings_dates = None
        fake_ticker.get_analyst_price_targets.return_value = {}
        fake_ticker.get_recommendations.return_value = None
        fake_ticker.insider_transactions = None
        with (
            patch("yfinance.Ticker", return_value=fake_ticker),
            patch("news_feed.fetch_headlines", return_value=headlines),
        ):
            facts = analysis_callbacks.build_technical_facts(
                {"company_info_dict": {"currency": "USD", "shortName": "Johnson & Johnson"}, "current_price": 160.0},
                "JNJ",
                include_live_lookups=True,
            )
        self.assertNotIn("recent_headlines", facts)


if __name__ == "__main__":
    unittest.main()

import unittest
import numpy as np
import pandas as pd
from unittest.mock import patch

import correlation_analysis
import data_fetchers
import data_processors


class TestDataProcessors(unittest.TestCase):
    def test_price_change_zero_prev_price(self):
        df = pd.DataFrame({"Close": [0.0, 10.0]})
        price, pct, market_open = data_processors.calculate_price_change(df)
        self.assertEqual(price, 10.0)
        self.assertEqual(pct, 0.0)
        self.assertFalse(market_open)

    def test_assign_float_column_in_place(self):
        df = pd.DataFrame({"Close": [1.0, 2.0, 3.0]})
        out = data_processors.assign_float_column(df, "X", pd.Series([10, 20, 30]))
        self.assertIs(out, df)
        self.assertIn("X", df.columns)
        self.assertEqual(str(df["X"].dtype), "float64")


class TestDataFetchers(unittest.TestCase):
    def test_safe_float_filters_nan_and_inf(self):
        self.assertEqual(data_fetchers._safe_float(float("nan"), 0.0), 0.0)
        self.assertEqual(data_fetchers._safe_float(float("inf"), 0.0), 0.0)
        self.assertEqual(data_fetchers._safe_float(None, -1.0), -1.0)
        self.assertEqual(data_fetchers._safe_float("12.5", 0.0), 12.5)

    def test_yoy_change_negative_previous(self):
        data = {
            "years": ["2023", "2024"],
            "revenue": [100, 120],
            "operating_income": [-100, -50],
            "net_income": [-10, 10],
            "eps": [-1.0, 1.0],
            "operating_cash_flow": [50, 75],
            "free_cash_flow": [20, 10],
        }
        res = data_fetchers.calculate_yoy_changes_any_period(data, "annual")
        # From -100 to -50 is a +50% improvement
        self.assertEqual(res["operating_income_yoy_changes"][1], 50.0)
        self.assertEqual(res["net_income_yoy_changes"][1], 200.0)

    def test_fetch_financial_data_no_debt_double_count(self):
        dates = pd.to_datetime(["2024-12-31", "2023-12-31"])
        income_stmt = pd.DataFrame(
            {
                dates[0]: [1000.0, 200.0, 100.0, 500.0],
                dates[1]: [900.0, 180.0, 90.0, 450.0],
            },
            index=["Total Revenue", "Operating Income", "Net Income", "Gross Profit"],
        )
        balance_sheet = pd.DataFrame(
            {
                dates[0]: [2000.0, 800.0, 300.0, 250.0, 100.0],
                dates[1]: [1800.0, 750.0, 280.0, 200.0, 80.0],
            },
            index=["Total Assets", "Total Stockholder Equity", "Total Debt", "Long Term Debt", "Net Debt"],
        )
        cashflow = pd.DataFrame(
            {dates[0]: [150.0, 120.0], dates[1]: [140.0, 110.0]},
            index=["Operating Cash Flow", "Free Cash Flow"],
        )

        class FakeTicker:
            pass

        FakeTicker.financials = income_stmt
        FakeTicker.balance_sheet = balance_sheet
        FakeTicker.cashflow = cashflow
        FakeTicker.info = {"sharesOutstanding": 100.0}

        with patch("data_fetchers.yf.Ticker", return_value=FakeTicker()):
            out = data_fetchers.fetch_financial_data("FAKE", period="annual")
        # Sorted oldest-to-newest: 2023 then 2024; debt should be single value (280, 300), not sum (560, 650)
        self.assertEqual(out["total_debt"], [280.0, 300.0])


class TestCorrelationAnalysis(unittest.TestCase):
    def test_generate_correlation_insights_missing_columns(self):
        corr = pd.DataFrame(
            [[1.0, 0.5], [0.5, 1.0]], index=["AAPL", "OTHER"], columns=["AAPL", "OTHER"]
        )
        insights = correlation_analysis.generate_correlation_insights(corr, "AAPL")
        self.assertIn("spy", insights)
        self.assertIn("vix", insights)
        self.assertIn("gold", insights)

    def test_generate_correlation_insights_vix_sign_not_inverted(self):
        corr = pd.DataFrame(
            [[1.0, 0.7, -0.5, 0.1], [0.7, 1.0, -0.8, 0.0], [-0.5, -0.8, 1.0, 0.0], [0.1, 0.0, 0.0, 1.0]],
            index=["AAPL", "SPY", "^VIX", "GC=F"],
            columns=["AAPL", "SPY", "^VIX", "GC=F"],
        )
        insights = correlation_analysis.generate_correlation_insights(
            corr, "AAPL", gauge_breakdown={"VIX_Corr": -0.5, "Rolling_Beta": 1.1, "Market_Beta_%": 49.0}
        )
        joined = " ".join(insights["spy"]["details"])
        self.assertIn("crisis sensitivity", joined)

    def test_diversification_impact_handles_zero_vol(self):
        idx = pd.date_range("2025-01-01", periods=10, freq="B")
        df = pd.DataFrame({"AAPL": 100.0, "SPY": 400.0, "GC=F": 2000.0}, index=idx)
        res = correlation_analysis.calculate_diversification_impact(df, "AAPL")
        self.assertEqual(res[2], 0.0)

    def test_safe_haven_mild_defensive_details_not_overwritten(self):
        breakdown = {
            "Market_Beta_%": 20.0,
            "Idiosyncratic_%": 80.0,
            "Safe_Haven_%": 10.0,
            "Rolling_Beta": 0.4,
            "Volatility": 0.2,
            "VIX_Corr": 0.0,
            "Gold_Corr": 0.1,
            "SPY_Corr": 0.3,
        }
        res = correlation_analysis.generate_macro_risk_insights(breakdown, overall_score=55)
        details_text = " ".join(res["safe_haven"]["details"])
        self.assertIn("Modest Protection", details_text)
        self.assertNotIn("No Crisis Protection", details_text)

    def test_macro_risk_gauge_primary_symbol_none(self):
        idx = pd.date_range("2025-01-01", periods=80, freq="B")
        rng = np.random.default_rng(42)
        df = pd.DataFrame(
            {
                "TEST": 100 * np.cumprod(1 + rng.normal(0.001, 0.01, 80)),
                "SPY": 400 * np.cumprod(1 + rng.normal(0.0005, 0.01, 80)),
                "^VIX": 20 + rng.normal(0, 1, 80),
                "GC=F": 2000 + rng.normal(0, 5, 80),
            },
            index=idx,
        )
        score, color, text, breakdown = correlation_analysis.get_macro_risk_gauge_enhanced(df, None)
        self.assertIsInstance(score, (int, float))
        self.assertNotIn("Data Error", text)


if __name__ == "__main__":
    unittest.main()

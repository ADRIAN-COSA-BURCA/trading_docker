import unittest
import numpy as np
import pandas as pd

import correlation_analysis


class TestCorrelationMetrics(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(123)
        idx = pd.date_range("2025-01-01", periods=120, freq="B")
        spy_ret = rng.normal(0.0005, 0.01, 120)
        stock_ret = 0.8 * spy_ret + rng.normal(0.0, 0.012, 120)
        self.prices = pd.DataFrame(
            {
                "BP.L": 100 * np.exp(np.cumsum(stock_ret)),
                "SPY": 400 * np.exp(np.cumsum(spy_ret)),
                "^VIX": 20 + rng.normal(0, 1, 120),
                "GC=F": 2000 * np.exp(np.cumsum(rng.normal(0.0002, 0.008, 120))),
            },
            index=idx,
        )

    def test_matrix_symmetric_and_diagonal_one(self):
        corr = correlation_analysis.calculate_correlation_matrix(self.prices)
        np.testing.assert_allclose(corr.values, corr.values.T, atol=1e-12)
        np.testing.assert_allclose(np.diag(corr.values), np.ones(len(corr)), atol=1e-12)

    def test_market_risk_plus_residual_equals_100_and_matches_r_squared(self):
        score, color, text, breakdown = correlation_analysis.get_macro_risk_gauge_enhanced(self.prices, "BP.L")
        self.assertIn("Market_Beta_%", breakdown)
        self.assertIn("Idiosyncratic_%", breakdown)
        total = breakdown["Market_Beta_%"] + breakdown["Idiosyncratic_%"]
        self.assertAlmostEqual(total, 100.0, places=1)
        if "Beta_R2" in breakdown:
            self.assertAlmostEqual(breakdown["Beta_R2"] * 100.0, breakdown["Market_Beta_%"], places=1)

    def test_no_financial_advice_phrases_in_correlation_module(self):
        with open("correlation_analysis.py", encoding="utf-8") as f:
            src = f.read()
        forbidden = [
            "Limit to 5-10%",
            "Limit to 5-8%",
            "Set tighter stops",
            "Buy the Dip Strategy",
            "Consider buying",
            "Allocate 10-20%",
            "Consider 10-15% allocation",
            "Consider increasing allocation",
            "buying market dips and selling market peaks",
        ]
        for phrase in forbidden:
            self.assertNotIn(phrase, src, f"Advice-like phrase remains: {phrase}")


if __name__ == "__main__":
    unittest.main()

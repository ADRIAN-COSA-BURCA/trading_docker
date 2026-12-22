import unittest
import numpy as np
import pandas as pd

import analysis_engine
import data_processors


def _make_ohlcv(n=250, start=100.0, drift=0.001, vol=0.012, seed=42):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    close = start * np.exp(np.cumsum(rng.normal(drift, vol, n)))
    open_ = close * (1 + rng.normal(0, 0.002, n))
    spread = np.abs(rng.normal(0, 0.005, n)) * close
    return pd.DataFrame(
        {
            "Open": open_,
            "High": np.maximum(open_, close) + spread,
            "Low": np.minimum(open_, close) - spread,
            "Close": close,
            "Volume": rng.integers(100_000, 1_000_000, n).astype(float),
        },
        index=idx,
    )


class TestScoringAndIndicators(unittest.TestCase):
    def test_all_indicators_computed_and_scores_bounded_1_to_10(self):
        df = _make_ohlcv(250)
        ind = data_processors.calculate_all_indicators(df)
        for col in ("RSI_14", "MACD", "MACDs", "EMA_short", "EMA_long", "ATR", "CHOP", "BBL", "BBU", "MFI"):
            self.assertIn(col, ind.columns)

        scores = [
            analysis_engine.analyze_golden_death_cross(df)[0],
            analysis_engine.analyze_ema(ind, df)[0],
            analysis_engine.analyze_ichimoku(ind, df)[0],
            analysis_engine.analyze_bollinger_bands(df, ind)[0],
            analysis_engine.analyze_rsi(ind, df)[0],
            analysis_engine.analyze_macd(ind)[0],
            analysis_engine.analyze_price_trend(df)[0],
            analysis_engine.analyze_aroon(ind)[0],
            analysis_engine.analyze_mfi(ind)[0],
            analysis_engine.analyze_stochastic(ind)[0],
            analysis_engine.analyze_support_resistance(df)[0],
            analysis_engine.analyze_atr(ind)[0],
            analysis_engine.analyze_choppiness(ind)[0],
        ]
        for s in scores:
            self.assertGreaterEqual(s, 1)
            self.assertLessEqual(s, 10)

    def test_neutral_midpoint_when_data_missing(self):
        empty = pd.DataFrame()
        self.assertEqual(analysis_engine.analyze_rsi(empty, empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_macd(empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_bollinger_bands(empty, empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_aroon(empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_mfi(empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_stochastic(empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_choppiness(empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_atr(empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_ichimoku(empty, empty)[0], 5)
        self.assertEqual(analysis_engine.analyze_support_resistance(empty)[0], 5)

    def test_rsi_exact_neutral_midpoint_boundary(self):
        ind = pd.DataFrame({"RSI_14": [50.0]})
        self.assertEqual(analysis_engine.analyze_rsi(ind, pd.DataFrame())[0], 5)
        ind_low = pd.DataFrame({"RSI_14": [25.0]})
        self.assertEqual(analysis_engine.analyze_rsi(ind_low, pd.DataFrame())[0], 10)
        ind_high = pd.DataFrame({"RSI_14": [75.0]})
        self.assertEqual(analysis_engine.analyze_rsi(ind_high, pd.DataFrame())[0], 2)

    def test_shared_scoring_and_no_lookahead_causality(self):
        import backtest_rq1
        daily = backtest_rq1.synthetic("SYN", "2022-01-01", "2024-06-30", seed=7)
        frames = backtest_rq1.build_frames(daily)
        dates = backtest_rq1.decision_dates(daily, pd.Timestamp("2023-06-01"), pd.Timestamp("2024-05-01"))
        self.assertTrue(backtest_rq1.verify_causality("SYN", daily, frames, dates, n=2))


if __name__ == "__main__":
    unittest.main()

import unittest
import numpy as np
import pandas as pd

import analysis_engine
import candlestick_logic
import divergence
import uk_stock_utils


def _make_ohlcv(n=60, start=100.0, step=0.5, volume=100000.0):
    idx = pd.date_range("2025-01-01", periods=n, freq="B")
    close = np.array([start + i * step for i in range(n)], dtype=float)
    return pd.DataFrame(
        {
            "Open": close - 0.2,
            "High": close + 1.0,
            "Low": close - 1.0,
            "Close": close,
            "Volume": np.full(n, volume, dtype=float),
        },
        index=idx,
    )


class TestAnalysisEngine(unittest.TestCase):
    def test_choppiness_flat_prices_returns_nan_not_inf(self):
        idx = pd.date_range("2025-01-01", periods=30, freq="B")
        flat = pd.DataFrame(
            {"Open": 100.0, "High": 100.0, "Low": 100.0, "Close": 100.0, "Volume": 1000.0},
            index=idx,
        )
        chop = analysis_engine.calculate_choppiness_index(flat, period=14)
        self.assertFalse(np.isinf(chop.dropna().values).any())

    def test_choppiness_period_one_returns_nan(self):
        df = _make_ohlcv(20)
        chop = analysis_engine.calculate_choppiness_index(df, period=1)
        self.assertTrue(chop.isna().all())

    def test_analyze_choppiness_inf_handled(self):
        ind = pd.DataFrame({"CHOP": [np.inf]})
        score, msg = analysis_engine.analyze_choppiness(ind)
        self.assertEqual(score, 5)
        self.assertIn("NaN", msg)

    def test_analyze_atr_empty_and_nan(self):
        self.assertEqual(analysis_engine.analyze_atr(pd.DataFrame())[0], 5)
        self.assertEqual(analysis_engine.analyze_atr(pd.DataFrame({"ATR": [np.nan, np.inf]}))[0], 5)

    def test_analyze_support_resistance_empty(self):
        score, _, _ = analysis_engine.analyze_support_resistance(pd.DataFrame())
        self.assertEqual(score, 5)

    def test_adaptive_scoring_does_not_mutate_and_normalizes(self):
        weights = {
            "EMA": 0.2,
            "MACD": 0.2,
            "Ichimoku": 0.2,
            "RSI": 0.2,
            "Stochastic": 0.1,
            "Bollinger Bands": 0.1,
        }
        original = dict(weights)
        ind = pd.DataFrame({"CHOP": [25.0]})
        adapted = analysis_engine.adaptive_scoring_with_chop(ind, [], weights)
        self.assertEqual(weights, original)
        self.assertAlmostEqual(sum(adapted.values()), 1.0, places=6)
        self.assertGreater(adapted["EMA"], original["EMA"])


class TestCandlestickLogic(unittest.TestCase):
    def test_evening_star_fixed_condition(self):
        # prev2 bullish (100 -> 110), prev small gap-up star (112 -> 111), curr bearish engulfing mid (111 -> 102)
        self.assertTrue(
            candlestick_logic.is_enhanced_evening_star(100, 110, 112, 111, 111, 102)
        )

    def test_generate_pattern_table_empty_data(self):
        empty = pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
        self.assertEqual(candlestick_logic.generate_enhanced_pattern_table([], empty), [])

    def test_generate_pattern_table_morning_and_evening_star_validation(self):
        df = _make_ohlcv(5, start=100.0, step=2.0)
        d0 = df.index[1]
        patterns = [
            (d0, candlestick_logic.Pattern("Morning Star", "desc")),
            (d0, candlestick_logic.Pattern("Evening Star", "desc")),
        ]
        table = candlestick_logic.generate_enhanced_pattern_table(patterns, df)
        by_name = {r["Pattern"]: r["Status"] for r in table}
        self.assertEqual(by_name["Morning Star"], "✅ Confirmed")
        self.assertEqual(by_name["Evening Star"], "❌ Failed")

    def test_generate_pattern_table_duplicate_index(self):
        idx = pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-02"])
        df = pd.DataFrame(
            {
                "Open": [100.0, 101.0, 102.0],
                "High": [102.0, 103.0, 104.0],
                "Low": [99.0, 100.0, 101.0],
                "Close": [101.0, 102.0, 103.0],
                "Volume": [1000, 1000, 1000],
            },
            index=idx,
        )
        patterns = [(idx[1], candlestick_logic.Pattern("Hammer", "desc"))]
        table = candlestick_logic.generate_enhanced_pattern_table(patterns, df)
        self.assertTrue(len(table) >= 2)


class TestDivergence(unittest.TestCase):
    def test_divergences_sorted_chronologically(self):
        idx = pd.date_range("2025-01-01", periods=60, freq="B")
        close = np.sin(np.linspace(0, 6 * np.pi, 60)) * 5 + 100
        # Trend highs up slightly, RSI highs down slightly
        close += np.linspace(0, 4, 60)
        rsi = np.sin(np.linspace(0, 6 * np.pi, 60)) * 20 + 50 - np.linspace(0, 10, 60)
        df = pd.DataFrame({"Close": close, "RSI_14": rsi}, index=idx)
        divs = divergence.detect_all_divergences(df, order=3)
        end_dates = [d["divergence_points"][1] for d in divs]
        self.assertEqual(end_dates, sorted(end_dates))


class TestUKStockUtils(unittest.TestCase):
    def test_is_uk_stock_handles_non_strings(self):
        self.assertFalse(uk_stock_utils.is_uk_stock(None))
        self.assertFalse(uk_stock_utils.is_uk_stock(123))
        self.assertTrue(uk_stock_utils.is_uk_stock("VOD.L"))

    def test_validate_uk_stock_data_divides_pence_not_multiplies(self):
        info = {
            "currentPrice": 10000.0,  # pence (£100)
            "previousClose": 9900.0,
            "marketCap": 1_000_000_000.0,  # GBP
            "sharesOutstanding": 10_000_000.0,  # implied = £100 -> ratio = 0.01
        }
        fixed = uk_stock_utils.validate_uk_stock_data(info, "TEST.L")
        self.assertAlmostEqual(fixed["currentPrice"], 100.0, places=2)
        self.assertAlmostEqual(fixed["previousClose"], 99.0, places=2)

    def test_calculate_uk_price_change_handles_nan(self):
        df = pd.DataFrame({"Close": [100.0, np.nan]})
        self.assertEqual(uk_stock_utils.calculate_uk_price_change(df), (0.0, 0.0, False))

    def test_uk_volume_formatted_without_pound_sign(self):
        info = {
            "marketCap": 5_000_000_000,
            "volume": 1_234_567,
            "averageVolume": 2_000_000,
            "fiftyTwoWeekHigh": 500,
            "fiftyTwoWeekLow": 300,
            "dayHigh": 450,
            "dayLow": 440,
        }
        stats = uk_stock_utils.create_uk_stats_card_grid(info, None)
        vol_card = next(s for s in stats if s["title"] == "Volume")
        self.assertNotIn("£", vol_card["value"][0])
        self.assertIn("1,234,567", vol_card["value"][0])


class TestIchimokuWarningAndEquivalence(unittest.TestCase):
    def test_ichimoku_rangeindex_workaround_matches_datetimeindex_and_no_d_warning(self):
        import warnings
        import pandas_ta as ta
        import data_processors

        idx = pd.date_range("2024-01-01", periods=100, freq="B")
        rng = np.random.default_rng(42)
        close = 100.0 + np.cumsum(rng.normal(0.05, 1.0, size=100))
        df = pd.DataFrame(
            {
                "Open": close - 0.2,
                "High": close + 1.0,
                "Low": close - 1.0,
                "Close": close,
                "Volume": rng.integers(100_000, 500_000, size=100).astype(float),
            },
            index=idx,
        )

        # Reference computed directly on DatetimeIndex (expected to trigger pandas 'd' deprecation)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ref_ich = ta.ichimoku(df["High"], df["Low"], df["Close"])[0]

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            ind = data_processors.calculate_all_indicators(df.copy())

        d_deprecations = [
            w for w in caught
            if "'d' is deprecated" in str(w.message)
        ]
        self.assertEqual(d_deprecations, [], f"Unexpected 'd' deprecation warning(s): {d_deprecations}")

        # Bit-for-bit numerical equivalence for all Ichimoku columns
        pd.testing.assert_series_equal(ind["ICHIMOKU_CONV"], ref_ich["ITS_9"], check_names=False)
        pd.testing.assert_series_equal(ind["ICHIMOKU_BASE"], ref_ich["IKS_26"], check_names=False)
        pd.testing.assert_series_equal(ind["ICHIMOKU_SPANA"], ref_ich["ISA_9"], check_names=False)
        pd.testing.assert_series_equal(ind["ICHIMOKU_SPANB"], ref_ich["ISB_26"], check_names=False)
        pd.testing.assert_series_equal(ind["ICHIMOKU_CHIKOU"], df["Close"].shift(-26), check_names=False)

    def test_6mo_trailing_nan_row_does_not_break_indicators(self):
        import analysis_engine
        import data_processors

        idx = pd.date_range("2024-06-01", periods=127, freq="B")
        rng = np.random.default_rng(7)
        close = 100.0 + np.cumsum(rng.normal(0.05, 1.0, size=127))
        df = pd.DataFrame(
            {
                "Open": close - 0.2,
                "High": close + 1.0,
                "Low": close - 1.0,
                "Close": close,
                "Volume": rng.integers(100_000, 500_000, size=127).astype(float),
            },
            index=idx,
        )
        # Inject trailing unsettled NaN bar typical of London .L feeds
        df.iloc[-1] = np.nan

        clean = data_processors.ensure_float_columns(df)
        self.assertEqual(len(clean), 126)
        ind = data_processors.calculate_all_indicators(clean)

        _, ema_expl = analysis_engine.analyze_ema(ind, clean)
        _, ich_expl = analysis_engine.analyze_ichimoku(ind, clean)
        _, bb_expl = analysis_engine.analyze_bollinger_bands(clean, ind)
        _, mfi_expl = analysis_engine.analyze_mfi(ind)
        _, _, sr_expl = analysis_engine.analyze_support_resistance(clean)
        _, gd_expl = analysis_engine.analyze_golden_death_cross(clean)

        for label, expl in (
            ("EMA", ema_expl),
            ("Ichimoku", ich_expl),
            ("BB", bb_expl),
            ("MFI", mfi_expl),
            ("SR", sr_expl),
        ):
            self.assertNotIn("NaN", expl, f"{label} returned NaN: {expl}")
            self.assertNotIn("data invalid", expl, f"{label} returned invalid: {expl}")
        # Golden/Death cross genuinely requires 200 bars
        self.assertIn("Insufficient data for Golden/Death cross", gd_expl)


if __name__ == "__main__":
    unittest.main()

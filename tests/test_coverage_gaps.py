import math
import os
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

import analysis_callbacks
import analysis_controller
import data_fetchers
import db


def _make_ohlcv(n=120, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    close = 100.0 + np.cumsum(rng.normal(0.1, 1.0, size=n))
    close = np.maximum(close, 10.0)
    return pd.DataFrame(
        {
            "Open": close - 0.3,
            "High": close + 1.1,
            "Low": close - 1.1,
            "Close": close,
            "Volume": rng.integers(500_000, 1_500_000, size=n).astype(float),
        },
        index=idx,
    )


class TestAnalysisControllerCoverage(unittest.TestCase):
    def test_perform_analysis_valid_fixture_returns_13_tuple(self):
        df = _make_ohlcv(120)
        fake_ticker = MagicMock()
        fake_ticker.info = {
            "regularMarketPrice": float(df["Close"].iloc[-1]),
            "currentPrice": float(df["Close"].iloc[-1]),
            "previousClose": float(df["Close"].iloc[-2]),
            "longName": "Fixture Corp",
            "sector": "Technology",
            "currency": "USD",
        }
        fake_ticker.history.return_value = df.tail(5)

        with (
            patch("analysis_controller.yf.Ticker", return_value=fake_ticker),
            patch("analysis_controller.fetch_data", return_value=df.copy()),
        ):
            res = analysis_controller.perform_analysis("AAPL", "6mo")

        self.assertIsInstance(res, tuple)
        self.assertEqual(len(res), 13)
        data, indicators, summary_data, explanations_data, name, score = res[:6]
        self.assertFalse(data.empty)
        self.assertFalse(indicators.empty)
        self.assertEqual(name, "Fixture Corp")
        self.assertTrue(0.0 <= float(score) <= 10.0)
        self.assertTrue(len(summary_data) >= 14)
        self.assertTrue(any(r["Indicator"] == "Fibonacci Levels" for r in explanations_data))

    def test_perform_analysis_handles_missing_close_and_short_data(self):
        fake_ticker = MagicMock()
        fake_ticker.info = {
            "currentPrice": 100.0,
            "regularMarketPrice": 100.0,
            "previousClose": 99.0,
            "longName": "Bad Corp",
            "currency": "USD",
        }

        no_close = pd.DataFrame({"Open": [100.0] * 20, "High": [101.0] * 20})
        with (
            patch("analysis_controller.yf.Ticker", return_value=fake_ticker),
            patch("analysis_controller.fetch_data", return_value=no_close),
        ):
            res = analysis_controller.perform_analysis("BAD", "6mo")
        self.assertIsNone(res[0])
        self.assertIn("Incomplete Data", str(res[-1]))

        too_short = _make_ohlcv(5)
        with (
            patch("analysis_controller.yf.Ticker", return_value=fake_ticker),
            patch("analysis_controller.fetch_data", return_value=too_short),
        ):
            res2 = analysis_controller.perform_analysis("SHORT", "1mo")
        self.assertIsNone(res2[0])

    def test_perform_analysis_symbol_not_found_and_info_exception(self):
        empty_ticker = MagicMock()
        empty_ticker.info = {"symbol": "NOPE"}
        with patch("analysis_controller.yf.Ticker", return_value=empty_ticker):
            res = analysis_controller.perform_analysis("NOPE", "6mo")
        self.assertIsNone(res[0])
        self.assertIn("Symbol Not Found", str(res[-1]))

        err_ticker = MagicMock()
        type(err_ticker).info = property(lambda self: (_ for _ in ()).throw(RuntimeError("net down")))
        with patch("analysis_controller.yf.Ticker", return_value=err_ticker):
            res2 = analysis_controller.perform_analysis("ERR", "6mo")
        self.assertIsNone(res2[0])
        self.assertIn("Data Retrieval Error", str(res2[-1]))

    def test_multi_timeframe_analysis_collects_daily_weekly_monthly(self):
        summary = [
            {"Indicator": "RSI", "Score": 6.0},
            {"Indicator": "MACD", "Score": 5.5},
            {"Indicator": "TOTAL", "Score": 5.8},
        ]
        scores_by_period = {"1mo": 5.2, "6mo": 4.7, "2y": 6.1}

        def fake_perf(sym, period):
            sc = scores_by_period[period]
            return (pd.DataFrame(), pd.DataFrame(), summary, [], sym, sc, [], None, 100.0, 0.5, True, {}, None)

        with patch("analysis_controller.perform_analysis", side_effect=fake_perf):
            out = analysis_controller.multi_timeframe_analysis("AAPL")

        self.assertEqual(set(out.keys()), {"Daily", "Weekly", "Monthly"})
        self.assertEqual(out["Daily"]["Score"], 5.2)
        self.assertEqual(out["Weekly"]["Score"], 4.7)
        self.assertEqual(out["Monthly"]["Score"], 6.1)
        self.assertNotIn("TOTAL", out["Daily"]["Summary"])


class TestBuildTechnicalFactsCoverage(unittest.TestCase):
    def test_streaks_rebound_rsi_labels_mtfa_and_valuation_gap(self):
        idx = pd.date_range("2024-01-01", periods=60, freq="D")
        closes = [100.0] * 55 + [101.0, 102.0, 103.0, 104.0, 105.0]
        volumes = [1000.0] * 59 + [2200.0]
        df = pd.DataFrame({"Close": closes, "Volume": volumes}, index=idx)
        stored = {
            "data_df": df.to_dict("records"),
            "data_df_index": idx.strftime("%Y-%m-%d %H:%M:%S").tolist(),
            "indicators_df": [{"RSI_14": 74.2}],
            "company_info_dict": {
                "currency": "USD",
                "sector": "Technology",
                "fiftyTwoWeekHigh": 120.0,
                "fiftyTwoWeekLow": 30.0,  # >150% rebound
                "shortPercentOfFloat": 0.064,
            },
            "current_price": 105.0,
            "mtfa_data": {
                "Daily": {"Score": 6.0},
                "Weekly": {"Score": 6.2},
                "Monthly": {"Score": 6.5},
            },
            "intrinsic_value": {"intrinsic": 126.0},
        }
        facts = analysis_callbacks.build_technical_facts(stored, "TEST", include_live_lookups=False)
        self.assertEqual(facts["streak_direction"], "up")
        self.assertGreaterEqual(facts["streak_days"], 4)
        self.assertEqual(facts["daily_trading_volume_change_pct"], 120.0)
        self.assertTrue(facts["rebound_from_depressed_low"])
        self.assertAlmostEqual(facts["short_percent_of_float"], 6.4, places=2)
        self.assertEqual(facts["rsi"], 74.2)
        self.assertEqual(facts["rsi_label"], "overbought")
        self.assertEqual(facts["mtfa_alignment"], "aligned")
        self.assertAlmostEqual(facts["valuation_gap_pct"], 20.0, places=1)

    def test_filter_stock_headlines_edge_cases(self):
        self.assertEqual(analysis_callbacks.filter_stock_headlines([], "AAPL"), [])
        self.assertEqual(analysis_callbacks.filter_stock_headlines([{"title": "Test"}], ""), [])
        # Short 2-letter ticker must match on word boundary only, not inside words
        headlines = [
            {"title": "High-definition TVs gain share"},
            {"title": "HD reports quarterly revenue"},
            {"title": "Home Depot raises outlook"},
        ]
        matched = analysis_callbacks.filter_stock_headlines(headlines, "HD", company_name="The Home Depot, Inc.")
        self.assertEqual(matched, ["HD reports quarterly revenue", "Home Depot raises outlook"])


class TestDataFetchersCacheAndEdgeCases(unittest.TestCase):
    def test_normalize_dividend_yield_edge_cases(self):
        self.assertIsNone(data_fetchers.normalize_dividend_yield_pct(None))
        self.assertIsNone(data_fetchers.normalize_dividend_yield_pct({}))
        self.assertIsNone(data_fetchers.normalize_dividend_yield_pct({"dividendYield": 0}))
        self.assertIsNone(data_fetchers.normalize_dividend_yield_pct({"dividendYield": -1.5}))
        self.assertIsNone(data_fetchers.normalize_dividend_yield_pct({"dividendYield": float("nan")}))
        self.assertIsNone(data_fetchers.normalize_dividend_yield_pct({"dividendYield": True}))
        # Fallback to dividendRate / currentPrice when trailingAnnualDividendYield absent
        val = data_fetchers.normalize_dividend_yield_pct(
            {"dividendYield": 0.025, "dividendRate": 2.5, "currentPrice": 100.0, "currency": "USD"}
        )
        self.assertAlmostEqual(val, 2.5, places=2)

    def test_with_rate_limit_backoff_retries_429_and_fails_fast_on_other_error(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] < 2:
                raise RuntimeError("HTTP 429 Too Many Requests")
            return "ok"

        with patch("data_fetchers.time.sleep") as mock_sleep:
            self.assertEqual(data_fetchers._with_rate_limit_backoff(flaky, max_retries=3, base_delay=0.01), "ok")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(mock_sleep.call_count, 1)

        with self.assertRaises(ValueError):
            data_fetchers._with_rate_limit_backoff(lambda: (_ for _ in ()).throw(ValueError("bad input")))

    def test_fetch_data_ttl_cache_hit_and_expiry(self):
        df = _make_ohlcv(20)
        key = ("CACHE_TEST", "1mo")
        with data_fetchers._yf_cache_lock:
            data_fetchers._yf_ttl_cache.pop(key, None)

        try:
            with patch("data_fetchers.yf.download", return_value=df) as mock_dl:
                out1 = data_fetchers.fetch_data("CACHE_TEST", "1mo")
                out2 = data_fetchers.fetch_data("CACHE_TEST", "1mo")
                self.assertEqual(mock_dl.call_count, 1)
                self.assertEqual(len(out1), 20)
                self.assertEqual(len(out2), 20)

                # Expire entry and confirm fresh download
                with data_fetchers._yf_cache_lock:
                    ts, cached_df = data_fetchers._yf_ttl_cache[key]
                    data_fetchers._yf_ttl_cache[key] = (ts - data_fetchers._YF_CACHE_TTL - 1, cached_df)
                out3 = data_fetchers.fetch_data("CACHE_TEST", "1mo")
                self.assertEqual(mock_dl.call_count, 2)
                self.assertEqual(len(out3), 20)
        finally:
            with data_fetchers._yf_cache_lock:
                data_fetchers._yf_ttl_cache.pop(key, None)


class TestDBPersistenceCoverage(unittest.TestCase):
    def test_db_roundtrip_and_restart_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "cov.db")
            db.init_db(path)

            sid = db.upsert_stock(
                "AAPL",
                name="Apple Inc.",
                exchange="NASDAQ",
                sector="Technology",
                latest_price=200.0,
                fifty_two_week_high=220.0,
                fifty_two_week_low=160.0,
                db_path=path,
            )
            inserted_px = db.bulk_insert_price_series(
                sid,
                [
                    {"dt": "2024-01-01", "open": 198.0, "high": 201.0, "low": 197.0, "close": 199.0, "adj_close": 199.0, "volume": 1000000},
                    {"dt": "2024-01-02", "open": 199.0, "high": 202.0, "low": 198.5, "close": 200.0, "adj_close": 200.0, "volume": 1200000},
                ],
                db_path=path,
            )
            self.assertEqual(inserted_px, 2)

            inserted_ind = db.bulk_insert_indicators(
                sid,
                [{"dt": "2024-01-02", "rsi_14": 55.5, "macd": 1.2, "macd_signal": 0.9}],
                db_path=path,
            )
            self.assertEqual(inserted_ind, 1)

            aid = db.insert_analysis_result(
                sid,
                run_ts="2024-01-02T12:00:00Z",
                score=6.4,
                summary=[{"Indicator": "RSI", "Score": 6.0}],
                db_path=path,
            )
            self.assertIsInstance(aid, int)

            lid = db.create_favorites_list("Watch", description="Test list", db_path=path)
            fid = db.add_to_favorites(lid, sid, snapshot_analysis_id=aid, note="snapshot", db_path=path)
            self.assertIsInstance(fid, int)

            # Re-open from disk and confirm persistence (default list is also seeded by init_db)
            lists = db.get_favorite_lists(db_path=path)
            self.assertIn("Watch", {l["name"] for l in lists})

            items = db.get_favorites_for_list(lid, db_path=path)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["symbol"], "AAPL")
            self.assertAlmostEqual(items[0]["ai_score"], 6.4, places=2)

            db.remove_from_favorites(fid, db_path=path)
            self.assertEqual(db.get_favorites_for_list(lid, db_path=path), [])


if __name__ == "__main__":
    unittest.main()

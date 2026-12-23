import unittest
from unittest.mock import MagicMock, patch
import numpy as np
import pandas as pd

import charts
import market_ticker
import news_feed


class TestCharts(unittest.TestCase):
    def test_multi_asset_chart_insufficient_assets_no_unbound_local(self):
        df = pd.DataFrame({"AAPL": [100.0, 101.0]}, index=pd.date_range("2025-01-01", periods=2))
        fig = charts.create_multi_asset_comparison_chart(df, "AAPL")
        self.assertIn("Insufficient data", fig.layout.title.text)

    def test_correlation_price_chart_empty_or_zero(self):
        df = pd.DataFrame(
            {"AAPL": [0.0, 10.0], "SPY": [100.0, 101.0]},
            index=pd.date_range("2025-01-01", periods=2),
        )
        fig = charts.create_correlation_price_chart(df, "AAPL", "SPY")
        self.assertIn("Insufficient data", fig.layout.title.text)

    def test_price_and_indicator_charts_handle_all_nan_indicators(self):
        idx = pd.date_range("2025-01-01", periods=10, freq="B")
        data = pd.DataFrame(
            {"Open": 100.0, "High": 102.0, "Low": 98.0, "Close": 101.0, "Volume": 1000.0},
            index=idx,
        )
        ind = pd.DataFrame(
            {
                "SMA_50": np.nan,
                "SMA_200": np.nan,
                "MACD": np.nan,
                "MACDs": np.nan,
                "MACDh": np.nan,
                "BBL": np.nan,
                "BBM": np.nan,
                "BBU": np.nan,
                "EMA_short": np.nan,
                "EMA_long": np.nan,
                "ICHIMOKU_CONV": np.nan,
                "ICHIMOKU_BASE": np.nan,
                "ICHIMOKU_SPANA": np.nan,
                "ICHIMOKU_SPANB": np.nan,
                "ATR": np.nan,
            },
            index=idx,
        )
        for fn in (
            lambda: charts.create_price_chart(data, ind),
            lambda: charts.create_macd_chart(ind),
            lambda: charts.create_bollinger_bands_chart(data, ind),
            lambda: charts.create_ema_chart(data, ind),
            lambda: charts.create_ichimoku_chart(data, ind),
            lambda: charts.create_atr_chart(ind),
        ):
            fig = fn()
            self.assertIsNotNone(fig)

    def test_charts_handle_object_dtype_none_columns_from_dcc_store(self):
        idx = pd.date_range("2025-01-01", periods=10, freq="B")
        data = pd.DataFrame(
            {"Open": 100.0, "High": 102.0, "Low": 98.0, "Close": 101.0, "Volume": 1000.0},
            index=idx,
        )
        # Simulate dcc.Store JSON round-trip where all-NaN SMA_200 arrives as object-dtype None
        ind = pd.DataFrame(
            {
                "SMA_50": pd.Series([None] * 10, index=idx, dtype=object),
                "SMA_200": pd.Series([None] * 10, index=idx, dtype=object),
                "MACD": pd.Series([None] * 10, index=idx, dtype=object),
                "MACDs": pd.Series([None] * 10, index=idx, dtype=object),
                "MACDh": pd.Series([None] * 10, index=idx, dtype=object),
                "BBL": pd.Series([None] * 10, index=idx, dtype=object),
                "BBM": pd.Series([None] * 10, index=idx, dtype=object),
                "BBU": pd.Series([None] * 10, index=idx, dtype=object),
                "EMA_short": pd.Series([None] * 10, index=idx, dtype=object),
                "EMA_long": pd.Series([None] * 10, index=idx, dtype=object),
                "ICHIMOKU_CONV": pd.Series([None] * 10, index=idx, dtype=object),
                "ICHIMOKU_BASE": pd.Series([None] * 10, index=idx, dtype=object),
                "ICHIMOKU_SPANA": pd.Series([None] * 10, index=idx, dtype=object),
                "ICHIMOKU_SPANB": pd.Series([None] * 10, index=idx, dtype=object),
                "ATR": pd.Series([None] * 10, index=idx, dtype=object),
            },
            index=idx,
        )
        for fn in (
            lambda: charts.create_price_chart(data, ind),
            lambda: charts.create_macd_chart(ind),
            lambda: charts.create_bollinger_bands_chart(data, ind),
            lambda: charts.create_ema_chart(data, ind),
            lambda: charts.create_ichimoku_chart(data, ind),
            lambda: charts.create_atr_chart(ind),
        ):
            fig = fn()
            self.assertIsNotNone(fig)

    def test_macro_risk_gauge_wraps_long_text_and_shows_zero_threshold(self):
        long_text = "High-Beta Regime | Score: 0/100 | β=2.84, σ=66.2% | Risk: Mkt 55%, Idio 45%, Safe score 0"
        fig = charts.create_macro_risk_gauge(0, "#FF4444", long_text)
        indicator = fig.data[0]
        self.assertIn("<br>", indicator.title.text)
        self.assertEqual(indicator.gauge.threshold.value, 0)


class TestMarketTicker(unittest.TestCase):
    def test_neutral_ticker_item_has_readable_color(self):
        comp = market_ticker.create_ticker_item(
            {"name": "S&P 500", "symbol": "SPX", "price": "N/A", "change": 0, "change_pct": 0, "direction": "neutral"}
        )
        price_span = comp.children[2]
        self.assertNotEqual(price_span.style["color"].upper(), "#FFFFFF")

    def test_create_market_ticker_non_blocking_by_default(self):
        with patch.object(market_ticker, "fetch_market_data") as mock_fetch:
            comp = market_ticker.create_market_ticker()
            mock_fetch.assert_not_called()
            self.assertIsNotNone(comp)


class TestNewsFeed(unittest.TestCase):
    def test_fetch_single_feed_uses_requests_not_global_socket_timeout(self):
        rss_xml = b"""<?xml version="1.0"?>
        <rss version="2.0"><channel><title>Test</title>
        <item><title>Market rallies strongly today</title><link>https://example.com/1</link></item>
        </channel></rss>"""
        mock_resp = MagicMock()
        mock_resp.content = rss_xml
        mock_resp.raise_for_status.return_value = None

        with patch("news_feed.load_cached_feed", return_value=None), \
             patch("news_feed.save_feed_to_cache"), \
             patch("news_feed.requests.get", return_value=mock_resp) as mock_get:
            src, headlines, from_cache = news_feed.fetch_single_feed("TestSrc", "https://example.com/rss")

        mock_get.assert_called_once()
        self.assertEqual(src, "TestSrc")
        self.assertFalse(from_cache)
        self.assertEqual(len(headlines), 1)
        self.assertEqual(headlines[0]["title"], "Market rallies strongly today")


if __name__ == "__main__":
    unittest.main()

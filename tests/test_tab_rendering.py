import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder

import tab_layouts
import ui_components


def _make_sample_payload():
    idx = pd.date_range("2025-01-01", periods=60, freq="B")
    close = np.linspace(100.0, 120.0, 60)
    data = pd.DataFrame(
        {
            "Open": close - 0.5,
            "High": close + 1.0,
            "Low": close - 1.0,
            "Close": close,
            "Volume": np.full(60, 1_000_000.0),
        },
        index=idx,
    )
    indicators = pd.DataFrame(
        {
            "Close": close,
            "RSI_14": np.full(60, 55.0),
            "MACD": np.full(60, 1.2),
            "MACDs": np.full(60, 1.0),
            "MACDh": np.full(60, 0.2),
            "AROONU_25": np.full(60, 75.0),
            "AROOND_25": np.full(60, 20.0),
            "MFI": np.full(60, 60.0),
            "BBL": close - 2.0,
            "BBM": close,
            "BBU": close + 2.0,
            "STOCHK": np.full(60, 65.0),
            "STOCHD": np.full(60, 60.0),
            "EMA_short": close - 0.2,
            "EMA_long": close - 1.0,
            "ICHIMOKU_CONV": close,
            "ICHIMOKU_BASE": close - 0.5,
            "ICHIMOKU_SPANA": close - 0.3,
            "ICHIMOKU_SPANB": close - 0.8,
            "SMA_50": close - 2.0,
            "SMA_200": close - 5.0,
            "ATR": np.full(60, 1.5),
            "CHOP": np.full(60, 45.0),
        },
        index=idx,
    )
    company_info = {
        "shortName": "Apple Inc.",
        "currentPrice": 120.0,
        "previousClose": 119.0,
        "marketCap": 2_000_000_000_000,
        "volume": 50_000_000,
        "averageVolume": 45_000_000,
        "fiftyTwoWeekHigh": 130.0,
        "fiftyTwoWeekLow": 90.0,
        "dayHigh": 121.0,
        "dayLow": 118.5,
        "sector": "Technology",
        "currency": "USD",
    }
    financial_data = {
        "years": ["2021", "2022", "2023", "2024"],
        "revenue": [300e9, 320e9, 350e9, 380e9],
        "operating_income": [90e9, 95e9, 105e9, 115e9],
        "net_income": [70e9, 75e9, 82e9, 90e9],
        "eps": [4.5, 4.9, 5.4, 6.0],
        "operating_cash_flow": [85e9, 90e9, 98e9, 108e9],
        "free_cash_flow": [75e9, 80e9, 88e9, 96e9],
        "revenue_yoy_changes": [0, 6.7, 9.4, 8.6],
        "operating_income_yoy_changes": [0, 5.6, 10.5, 9.5],
        "net_income_yoy_changes": [0, 7.1, 9.3, 9.8],
        "eps_yoy_changes": [0, 8.9, 10.2, 11.1],
        "operating_cash_flow_yoy_changes": [0, 5.9, 8.9, 10.2],
        "free_cash_flow_yoy_changes": [0, 6.7, 10.0, 9.1],
        "total_assets": [350e9, 360e9, 370e9, 380e9],
        "total_equity": [60e9, 65e9, 70e9, 75e9],
        "current_assets": [120e9, 125e9, 130e9, 135e9],
        "current_liabilities": [100e9, 102e9, 104e9, 106e9],
        "total_debt": [90e9, 88e9, 85e9, 82e9],
        "gross_profit": [130e9, 140e9, 155e9, 170e9],
        "dividends_per_share": [0.8, 0.85, 0.9, 0.95],
    }
    summary_data = [
        {"Indicator": "EMA", "Score": 8, "Weight (%)": 19, "Contribution": 1.52},
        {"Indicator": "TOTAL", "Score": "", "Weight (%)": 100, "Contribution": 7.5},
    ]
    explanations_data = [{"Indicator": "EMA", "Explanation": "Bullish trend."}]
    mtfa_data = {
        "Daily": {"Score": 7.0, "Summary": {"EMA": 8}},
        "Weekly": {"Score": 6.5, "Summary": {"EMA": 7}},
        "Monthly": {"Score": 6.0, "Summary": {"EMA": 6}},
    }
    candlestick_data = [
        {
            "Date": "2025-03-20",
            "Pattern": "Hammer",
            "Price": "$120.00",
            "Status": "✅ Confirmed",
            "Description": "Bullish reversal pattern.",
        }
    ]
    corr_prices = pd.DataFrame(
        {"AAPL": close, "SPY": close * 3, "^VIX": np.linspace(20, 15, 60), "GC=F": np.linspace(1900, 2000, 60)},
        index=idx,
    )
    corr_matrix = corr_prices.pct_change().dropna().corr()
    rsi_fig = go.Figure()
    stored_data = {
        "is_uk_stock": False,
        "symbol": "AAPL",
        "period": "1y",
        "company_name": "Apple Inc.",
        "total_score": 7.5,
        "current_price": 120.0,
        "change_percent": 0.84,
        "market_open": True,
        "company_info_dict": company_info,
        "summary_data": summary_data,
        "explanations_data": explanations_data,
        "candlestick_data": candlestick_data,
        "mtfa_data": mtfa_data,
        "financial_data": financial_data,
        "data_df": data.to_dict("records"),
        "data_df_index": data.index.strftime("%Y-%m-%d %H:%M:%S").tolist(),
        "indicators_df": indicators.to_dict("records"),
        "indicators_df_index": indicators.index.strftime("%Y-%m-%d %H:%M:%S").tolist(),
        "rsi_fig_json": rsi_fig.to_json(),
        "correlation_price_data_json": corr_prices.to_json(orient="split"),
        "correlation_matrix_json": corr_matrix.to_json(orient="split"),
        "correlation_insights": {},
        "gauge_val": 60,
        "gauge_color": "#00FF88",
        "gauge_text": "Neutral-Positive",
        "gauge_breakdown": {},
        "macro_risk_details": "**Risk Decomposition:**\n- Market Risk: 40%",
    }
    return data, indicators, company_info, financial_data, summary_data, explanations_data, mtfa_data, candlestick_data, rsi_fig, stored_data


class TestTabRendering(unittest.TestCase):
    def setUp(self):
        (
            self.data,
            self.indicators,
            self.company_info,
            self.financial_data,
            self.summary_data,
            self.explanations_data,
            self.mtfa_data,
            self.candlestick_data,
            self.rsi_fig,
            self.stored_data,
        ) = _make_sample_payload()

    def _assert_clean_render(self, component, label):
        self.assertIsNotNone(component, f"{label} returned None")
        serialized = json.dumps(component, cls=PlotlyJSONEncoder)
        for bad in ("Error loading", "Tab Error", "unexpected keyword argument"):
            self.assertNotIn(bad, serialized, f"{label} rendered error marker: {bad}")

    def test_render_summary_tab(self):
        comp = tab_layouts.render_summary_tab(self.company_info, self.data, "1y", "AAPL")
        self._assert_clean_render(comp, "render_summary_tab")

    def test_render_financials_tab(self):
        comp = tab_layouts.render_financials_tab(self.stored_data, "AAPL", self.company_info)
        self._assert_clean_render(comp, "render_financials_tab")

    def test_render_analysis_tab(self):
        comp = tab_layouts.render_analysis_tab(self.mtfa_data, self.summary_data, self.explanations_data)
        self._assert_clean_render(comp, "render_analysis_tab")

    def test_render_charts_tab_optimized(self):
        comp = tab_layouts.render_charts_tab_optimized(self.data, self.indicators, self.rsi_fig)
        self._assert_clean_render(comp, "render_charts_tab_optimized")

    def test_render_candlestick_tab(self):
        comp = tab_layouts.render_candlestick_tab(self.candlestick_data)
        self._assert_clean_render(comp, "render_candlestick_tab")

    def test_render_correlation_tab(self):
        comp = tab_layouts.render_correlation_tab(self.stored_data, "AAPL")
        self._assert_clean_render(comp, "render_correlation_tab")

    def test_render_news_tab(self):
        fake_headlines = [
            {
                "title": "Market opens higher on strong earnings",
                "link": "https://example.com/news/1",
                "source": "TestWire",
                "published": "2025-03-20",
            }
        ]
        with patch("ui_components.fetch_headlines", return_value=fake_headlines):
            comp = tab_layouts.render_news_tab()
        self._assert_clean_render(comp, "render_news_tab")

    def test_financial_ui_builders(self):
        self._assert_clean_render(
            ui_components.create_financial_cards_section(self.financial_data, period_type="annual"),
            "create_financial_cards_section",
        )
        self._assert_clean_render(
            ui_components.create_financial_modal(),
            "create_financial_modal",
        )
        self._assert_clean_render(
            ui_components.create_high_contrast_metrics_summary({}, {}),
            "create_high_contrast_metrics_summary",
        )


if __name__ == "__main__":
    unittest.main()

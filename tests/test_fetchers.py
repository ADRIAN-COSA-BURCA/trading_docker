import unittest
from unittest.mock import patch
import pandas as pd

import data_fetchers


class TestFetchers(unittest.TestCase):
    def test_fetch_data_empty_dataframe(self):
        with patch("data_fetchers.yf.download", return_value=pd.DataFrame()):
            df = data_fetchers.fetch_data("FAKE", "1y")
        self.assertTrue(df.empty)

    def test_fetch_data_missing_columns_does_not_crash(self):
        bad_df = pd.DataFrame({"Adj Close": [100.0, 101.0]})
        with patch("data_fetchers.yf.download", return_value=bad_df):
            df = data_fetchers.fetch_data("FAKE", "1y")
        self.assertIsNotNone(df)

    def test_fetch_financial_data_http_429_returns_empty_structure(self):
        with patch("data_fetchers.yf.Ticker", side_effect=Exception("HTTP 429 Too Many Requests")):
            res = data_fetchers.fetch_financial_data("FAKE", period="annual")
        self.assertIsInstance(res, dict)
        self.assertIn("revenue", res)


if __name__ == "__main__":
    unittest.main()

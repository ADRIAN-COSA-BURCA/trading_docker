import unittest
from unittest.mock import MagicMock, patch

import analysis_controller
import uk_stock_utils


class TestSymbolValidation(unittest.TestCase):
    def test_valid_us_uk_and_index_symbols_pass_format_check(self):
        for sym in ("AAPL", "HSBA.L", "BRK-B", "^GSPC"):
            mock_ticker = MagicMock()
            mock_ticker.info = {}
            with patch("analysis_controller.yf.Ticker", return_value=mock_ticker):
                resp = analysis_controller.perform_analysis(sym, "1y")
            # Should NOT fail with Invalid Symbol Format (reaches Symbol Not Found lookup)
            self.assertNotIn("Invalid Symbol Format", str(resp[-1].to_plotly_json()))

    def test_empty_and_whitespace_rejected(self):
        for sym in ("", "   ", None):
            resp = analysis_controller.perform_analysis(sym, "1y")
            self.assertIn("Invalid Symbol", str(resp[-1].to_plotly_json()))

    def test_sql_injection_and_oversized_symbols_rejected(self):
        for bad in (
            "AAPL'; DROP TABLE stocks;--",
            "' OR '1'='1",
            "A" * 50,
            "<script>alert(1)</script>",
            "../../etc/passwd",
        ):
            resp = analysis_controller.perform_analysis(bad, "1y")
            self.assertIn("Invalid Symbol Format", str(resp[-1].to_plotly_json()))

    def test_invalid_symbol_not_found_handled_gracefully(self):
        mock_ticker = MagicMock()
        mock_ticker.info = {}
        with patch("analysis_controller.yf.Ticker", return_value=mock_ticker):
            resp = analysis_controller.perform_analysis("ZZZZINVAL", "1y")
        self.assertIsNone(resp[0])
        self.assertIn("Symbol Not Found", str(resp[-1].to_plotly_json()))

    def test_uk_symbol_detection(self):
        self.assertTrue(uk_stock_utils.is_uk_stock("HSBA.L"))
        self.assertTrue(uk_stock_utils.is_uk_stock("bp.l"))
        self.assertFalse(uk_stock_utils.is_uk_stock("AAPL"))
        self.assertFalse(uk_stock_utils.is_uk_stock(None))


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import MagicMock, patch

import ai_engine


class TestAIEngineContract(unittest.TestCase):
    def test_missing_api_key_returns_fallback(self):
        with patch.object(ai_engine, "_client", None), patch.dict("os.environ", {}, clear=True):
            bullets = ai_engine.generate_stock_insights("AAPL", {"sector": "Technology"})
        self.assertTrue(bullets)
        self.assertIn("missing API key", bullets[0])

    def test_api_error_returns_sanitized_fallback(self):
        fake_client = MagicMock()
        fake_client.chat.completions.create.side_effect = RuntimeError("internal-boom")
        with patch.object(ai_engine, "_get_client", return_value=fake_client):
            bullets = ai_engine.generate_stock_insights("AAPL", {"sector": "Technology"})
        self.assertTrue(bullets)
        self.assertNotIn("internal-boom", bullets[0])
        self.assertIn("unavailable", bullets[0].lower())

    def test_prompt_contains_only_supplied_fact_keys(self):
        facts = {"sector": "Energy", "pct_from_52w_high": -12.3, "ma_200": 85.0, "currency": "USD"}
        prompt = ai_engine._build_prompt("BP.L", facts)
        self.assertIn("Energy", prompt)
        self.assertIn("-12.3", prompt)
        self.assertIn("$85.00", prompt)
        self.assertNotIn("mtfa_scores", prompt)
        self.assertNotIn("dividend_yield:", prompt)


if __name__ == "__main__":
    unittest.main()

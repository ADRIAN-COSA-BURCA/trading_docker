import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import ai_audit
from scoring import compute_timeframe_alignment


class TestAIAuditAndAlignment(unittest.TestCase):
    def test_aapl_490_508_533_is_mixed_not_aligned(self):
        scores = {"Daily": 4.90, "Weekly": 5.08, "Monthly": 5.33}
        res = compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)
        self.assertNotEqual(res["alignment"], "aligned")
        self.assertEqual(res["labels"]["Daily"], "neutral")
        self.assertEqual(res["labels"]["Weekly"], "neutral")
        self.assertEqual(res["labels"]["Monthly"], "bullish")

    def test_all_bullish_is_aligned(self):
        scores = {"Daily": 6.5, "Weekly": 7.0, "Monthly": 6.2}
        res = compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)
        self.assertEqual(res["alignment"], "aligned")

    def test_audit_claim_consistent_inconsistent_unverifiable(self):
        facts = {"pct_from_52w_high": -12.34, "mtfa_alignment": "diverging"}
        self.assertEqual(
            ai_audit.audit_claim({"type": "price_range", "numbers": [-12.34], "text": "x"}, facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "price_range", "numbers": [-12.50], "text": "x"}, facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "news", "numbers": [], "text": "News item"}, facts),
            "unverifiable",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "All signals agree."}, facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Signals are mixed."}, facts),
            "consistent",
        )

    def test_alignment_bidirectional_contradictions_and_negation(self):
        aligned_facts = {"mtfa_alignment": "aligned"}
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Signals are mixed."}, aligned_facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Signals do not agree."}, aligned_facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Daily, weekly and monthly signals agree."}, aligned_facts),
            "consistent",
        )

        diverging_facts = {"mtfa_alignment": "diverging"}
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Signals do not agree."}, diverging_facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Daily, weekly and monthly signals agree."}, diverging_facts),
            "inconsistent",
        )

    def test_ma200_value_and_direction_checks(self):
        facts = {"ma_200": 185.42, "price_vs_200ma": "above"}
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "moving_average", "numbers": [200, 185.42], "text": "AAPL is trading above its 200-day average of $185.42."},
                facts,
            ),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "indicator_value", "numbers": [], "text": "Trading above its SMA200 at $185.42."},
                facts,
            ),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "moving_average", "numbers": [180.00], "text": "Trading above its 200-day average of $180.00."},
                facts,
            ),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "moving_average", "numbers": [185.42], "text": "Trading below its 200-day average of $185.42."},
                facts,
            ),
            "inconsistent",
        )

    def test_rsi_extraction_ignores_window_14(self):
        facts = {"rsi": 58.3}
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "indicator_value", "numbers": [14, 58.3], "text": "RSI(14) stands at 58.3."},
                facts,
            ),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "indicator_value", "numbers": [], "text": "RSI(14) stands at 58.3."},
                facts,
            ),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "indicator_value", "numbers": [], "text": "RSI(14) stands at 62.1."},
                facts,
            ),
            "inconsistent",
        )

    def test_live_mode_uses_real_pipeline_never_demo_facts(self):
        idx = pd.date_range("2024-01-01", periods=5, freq="D")
        fake_df = pd.DataFrame({"Close": [100.0, 101.0, 102.0, 103.0, 104.0], "Volume": [1000] * 5}, index=idx)
        fake_ind = pd.DataFrame({"RSI_14": [50.0, 51.0, 52.0, 53.0, 54.0]}, index=idx)
        fake_tuple = (
            fake_df, fake_ind, [], [], "Apple Inc.", 6.1, [], None, 104.0, 1.0, True,
            {"sector": "Technology", "currency": "USD", "fiftyTwoWeekHigh": 120.0, "fiftyTwoWeekLow": 80.0},
            None,
        )
        fake_facts = {
            "pct_from_52w_high": -13.33,
            "rsi": 54.0,
            "ma_200": 98.5,
            "price_vs_200ma": "above",
            "mtfa_alignment": "aligned",
        }
        fake_ai_resp = {
            "claims": [
                {"type": "moving_average", "numbers": [98.5], "text": "Trading above its 200-day average of $98.50."},
                {"type": "indicator_value", "numbers": [54.0], "text": "RSI(14) stands at 54.0."},
                {"type": "alignment", "numbers": [], "text": "Daily, weekly and monthly signals agree."},
            ]
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(ai_audit, "_demo_facts", side_effect=AssertionError("_demo_facts must not be called in live mode")),
                patch("analysis_controller.multi_timeframe_analysis", return_value={"Daily": {"Score": 6.1}, "Weekly": {"Score": 6.3}, "Monthly": {"Score": 6.5}}) as mock_mtfa,
                patch("analysis_controller.perform_analysis", return_value=fake_tuple) as mock_perf,
                patch("analysis_callbacks.build_technical_facts", return_value=dict(fake_facts)) as mock_facts,
                patch.object(ai_audit.ai_engine, "generate_structured_insights", return_value=fake_ai_resp) as mock_ai,
            ):
                res = ai_audit.run_audit(mode="live", outdir=tmpdir, stocks=["AAPL"])

            self.assertEqual(mock_mtfa.call_count, 1)
            self.assertEqual(mock_perf.call_count, len(ai_audit.TIMEFRAME_PERIODS))
            self.assertEqual(mock_facts.call_count, len(ai_audit.TIMEFRAME_PERIODS))
            self.assertEqual(mock_ai.call_count, len(ai_audit.TIMEFRAME_PERIODS))
            self.assertEqual(res["completed_outputs"], 3)
            self.assertEqual(res["failed_outputs"], 0)
            self.assertEqual(res["counts"]["consistent"], 9)

            summary_text = Path(res["summary"]).read_text(encoding="utf-8")
            self.assertIn("1 symbols x 3 timeframes = 3 outputs", summary_text)
            self.assertIn("Run Date (UTC):", summary_text)
            self.assertIn(ai_audit.LIVE_DATA_SOURCE, summary_text)

    def test_offline_demo_clearly_labeled_synthetic(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            res = ai_audit.run_audit(mode="offline-demo", outdir=tmpdir, stocks=["AAPL"])
            summary_text = Path(res["summary"]).read_text(encoding="utf-8")
            self.assertIn("SYNTHETIC PIPELINE CHECK ONLY", summary_text)
            self.assertIn("1 symbols x 3 timeframes = 3 outputs", summary_text)
            self.assertIn("Run Date (UTC):", summary_text)


if __name__ == "__main__":
    unittest.main()

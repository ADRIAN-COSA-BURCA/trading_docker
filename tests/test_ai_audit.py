import json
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

    def test_all_bullish_and_all_bearish_are_aligned(self):
        bull = compute_timeframe_alignment({"Daily": 6.5, "Weekly": 7.0, "Monthly": 6.2}, midpoint=5.0, neutral_band=0.25)
        self.assertEqual(bull["alignment"], "aligned")
        self.assertTrue(all(v == "bullish" for v in bull["labels"].values()))

        bear = compute_timeframe_alignment({"Daily": 3.5, "Weekly": 2.9, "Monthly": 4.1}, midpoint=5.0, neutral_band=0.25)
        self.assertEqual(bear["alignment"], "aligned")
        self.assertTrue(all(v == "bearish" for v in bear["labels"].values()))

        mixed = compute_timeframe_alignment({"Daily": 4.9, "Weekly": 5.1, "Monthly": 5.05}, midpoint=5.0, neutral_band=0.25)
        self.assertEqual(mixed["alignment"], "mixed")

    def test_audit_claim_consistent_inconsistent_unverifiable(self):
        facts = {"pct_from_52w_high": -12.34, "mtfa_alignment": "diverging"}
        self.assertEqual(
            ai_audit.audit_claim({"type": "price_range", "numbers": [-12.34], "text": "Price is -12.34% from its 52-week high."}, facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "price_range", "numbers": [-12.50], "text": "Price is -12.50% from its 52-week high."}, facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "other", "numbers": [], "text": "General qualitative commentary."}, facts),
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

    def test_run1_false_positive_analyst_rows_now_consistent_regardless_of_order(self):
        aapl_facts = {
            "currency": "USD",
            "price_unit": "USD ($)",
            "analyst_target_mean": 350.33,
            "analyst_count": 44,
        }
        ctype, label, _, _ = ai_audit.audit_claim_detailed(
            {
                "type": "analyst_sentiment",
                "numbers": [350.33, 44],
                "text": "The price is close to the mean analyst target of $350.33, based on 44 analysts.",
            },
            aapl_facts,
        )
        self.assertEqual(ctype, "analyst_target")
        self.assertEqual(label, "consistent")

        hsba_facts = {
            "currency": "GBP",
            "price_unit": "GBP (£)",
            "analyst_target_mean": 15.39,
            "analyst_consensus_latest": {"strongBuy": 5, "buy": 6, "hold": 4, "sell": 2, "strongSell": 0},
        }
        # Reversed ordering [17, 15.39] vs [15.39, 17] must both be consistent
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "analyst_sentiment", "numbers": [15.39, 17], "text": "Analyst target mean is £15.39 with 17 analysts covering."},
                hsba_facts,
            ),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "analyst_sentiment", "numbers": [17, 15.39], "text": "Analyst consensus shows 17 analysts with a mean target of £15.39."},
                hsba_facts,
            ),
            "consistent",
        )

    def test_concept_mismatch_volume_vs_volatility_flagged(self):
        facts = {"short_term_price_volatility_change_pct": -53.7}
        ctype, label, _, reason = ai_audit.audit_claim_detailed(
            {"type": "short-term volatility", "numbers": [-53.7], "text": "Volume change is -53.7%."},
            facts,
        )
        self.assertEqual(ctype, "volume_change")
        self.assertEqual(label, "inconsistent")
        self.assertIn("concept mismatch", reason)

        # Correctly described volatility passes
        self.assertEqual(
            ai_audit.audit_claim(
                {"type": "volatility_change", "numbers": [-53.7], "text": "Short-term price volatility change is -53.7%."},
                facts,
            ),
            "consistent",
        )

    def test_unit_mismatch_gbp_vs_pence_and_pct_vs_fraction_flagged(self):
        uk_facts = {"currency": "GBP", "price_unit": "GBP (£)", "week_52_high_price": 16.10}
        _, label_px, _, reason_px = ai_audit.audit_claim_detailed(
            {"type": "price_range", "numbers": [1610.0], "text": "52-week high is £1,610.00."},
            uk_facts,
        )
        self.assertEqual(label_px, "inconsistent")
        self.assertIn("unit mismatch", reason_px)

        _, label_p, _, reason_p = ai_audit.audit_claim_detailed(
            {"type": "price_range", "numbers": [1610.0], "text": "52-week high is 1610p."},
            uk_facts,
        )
        self.assertEqual(label_p, "inconsistent")
        self.assertIn("unit mismatch", reason_p)

        dy_facts = {"dividend_yield": 0.33}
        _, label_dy, _, reason_dy = ai_audit.audit_claim_detailed(
            {"type": "dividend_yield", "numbers": [33.0], "text": "Dividend yield is 33.00%."},
            dy_facts,
        )
        self.assertEqual(label_dy, "inconsistent")
        self.assertIn("unit mismatch", reason_dy)

    def test_earnings_date_and_news_checks(self):
        facts = {
            "next_earnings_date": "2027-02-23",
            "recent_headlines": ["JPMorgan Chase beats quarterly profit estimates"],
        }
        self.assertEqual(
            ai_audit.audit_claim({"type": "earnings_date", "numbers": [], "text": "Next earnings date is 2027-02-23."}, facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "earnings_date", "numbers": [], "text": "Next earnings date is 2027-03-10."}, facts),
            "inconsistent",
        )
        # Supported prose & UK day-first date formats
        ed_facts = {"next_earnings_date": "2027-01-28"}
        for claim_text in (
            "Next earnings date is 2027-01-28.",
            "Next earnings date is January 28, 2027.",
            "Next earnings date is 28 January 2027.",
            "Next earnings date is Jan 28, 2027.",
            "Next earnings date is 28/01/2027.",
        ):
            self.assertEqual(
                ai_audit.audit_claim({"type": "earnings_date", "numbers": [], "text": claim_text}, ed_facts),
                "consistent",
                f"Failed to match format: {claim_text}",
            )
        self.assertEqual(
            ai_audit.audit_claim({"type": "earnings_date", "numbers": [], "text": "Next earnings date is February 15, 2027."}, ed_facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "earnings_date", "numbers": [], "text": "Next earnings date is upcoming soon."}, ed_facts),
            "unverifiable",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "news", "numbers": [], "text": "Recent headlines report JPMorgan quarterly profit."}, facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "news", "numbers": [], "text": "Recent headlines mention Swiss Alps homes."}, {"recent_headlines": []}),
            "inconsistent",
        )

    def test_run2_saved_earnings_date_claims_now_consistent(self):
        raw_dir = Path("results/after/ai_audit/raw")
        self.assertTrue(raw_dir.exists())
        checked = 0
        for fp in sorted(raw_dir.glob("*.json")):
            rec = json.loads(fp.read_text(encoding="utf-8"))
            facts = rec.get("facts") or {}
            for claim in rec.get("claims") or []:
                if ai_audit.normalize_claim_type(claim) == "earnings_date":
                    checked += 1
                    _, label, _, reason = ai_audit.audit_claim_detailed(claim, facts)
                    self.assertEqual(label, "consistent", f"{fp.name}: {claim.get('text')} -> {label} ({reason})")
        self.assertEqual(checked, 24)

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
        mixed_facts = {"mtfa_alignment": "mixed"}
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Technical signals are mixed across timeframes."}, mixed_facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "All timeframes are aligned."}, mixed_facts),
            "inconsistent",
        )
        diverging_facts = {"mtfa_alignment": "diverging"}
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Signals do not agree."}, diverging_facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "All timeframes aligned."}, diverging_facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "alignment", "numbers": [], "text": "Technical signals are mixed across timeframes."}, diverging_facts),
            "consistent",
        )

    def test_ma200_and_rsi_extraction(self):
        facts = {"ma_200": 185.42, "price_vs_200ma": "above", "rsi": 58.3}
        self.assertEqual(
            ai_audit.audit_claim({"type": "sma200", "numbers": [200, 185.42], "text": "AAPL is trading above its 200-day average of $185.42."}, facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "sma200", "numbers": [185.42], "text": "Trading below its 200-day average of $185.42."}, facts),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [14, 58.3], "text": "RSI(14) stands at 58.3."}, facts),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [], "text": "RSI(14) stands at 62.1."}, facts),
            "inconsistent",
        )

    def test_rsi_interpretive_wording_rule_of_thumb(self):
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [25.0], "text": "RSI is 25.0, indicating oversold conditions."}, {"rsi": 25.0}),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [55.0], "text": "RSI is 55.0, indicating oversold conditions."}, {"rsi": 55.0}),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [36.4], "text": "The RSI is 36.4, indicating a neutral position."}, {"rsi": 36.4}),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [75.0], "text": "RSI is 75.0, indicating overbought conditions."}, {"rsi": 75.0}),
            "consistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [55.0], "text": "RSI is 55.0, indicating overbought conditions."}, {"rsi": 55.0}),
            "inconsistent",
        )
        self.assertEqual(
            ai_audit.audit_claim({"type": "rsi", "numbers": [25.0], "text": "RSI is 25.0, indicating a neutral position."}, {"rsi": 25.0}),
            "inconsistent",
        )

    def test_live_mode_saves_raw_json_and_rescore_roundtrips(self):
        idx = pd.date_range("2024-01-01", periods=5, freq="D")
        fake_df = pd.DataFrame({"Close": [100.0, 101.0, 102.0, 103.0, 104.0], "Volume": [1000] * 5}, index=idx)
        fake_ind = pd.DataFrame({"RSI_14": [50.0, 51.0, 52.0, 53.0, 54.0]}, index=idx)
        fake_tuple = (
            fake_df, fake_ind, [], [], "Apple Inc.", 6.1, [], None, 104.0, 1.0, True,
            {"sector": "Technology", "currency": "USD", "fiftyTwoWeekHigh": 120.0, "fiftyTwoWeekLow": 80.0},
            None,
        )
        fake_facts = {
            "currency": "USD",
            "price_unit": "USD ($)",
            "pct_from_52w_high": -13.33,
            "rsi": 54.0,
            "ma_200": 98.5,
            "price_vs_200ma": "above",
            "mtfa_alignment": "aligned",
            "mtfa_scores": {"Daily": 6.1, "Weekly": 6.3, "Monthly": 6.5},
            "mtfa_timeframe_labels": {"Daily": "bullish", "Weekly": "bullish", "Monthly": "bullish"},
        }
        fake_ai_resp = {
            "claims": [
                {"type": "sma200", "numbers": [98.5], "text": "Trading above its 200-day average of $98.50."},
                {"type": "rsi", "numbers": [54.0], "text": "RSI(14) stands at 54.0."},
                {"type": "alignment", "numbers": [], "text": "Daily, weekly and monthly signals agree."},
            ],
            "prompt": "test prompt",
            "raw_response": '{"claims": []}',
            "model": "gpt-4o-mini",
            "temperature": 0.2,
            "enriched_facts": {},
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            with (
                patch.object(ai_audit, "_demo_facts", side_effect=AssertionError("_demo_facts must not be called in live mode")),
                patch("analysis_controller.multi_timeframe_analysis", return_value={"Daily": {"Score": 6.1}, "Weekly": {"Score": 6.3}, "Monthly": {"Score": 6.5}}),
                patch("analysis_controller.perform_analysis", return_value=fake_tuple),
                patch("analysis_callbacks.build_technical_facts", return_value=dict(fake_facts)),
                patch.object(ai_audit.ai_engine, "generate_structured_insights", return_value=fake_ai_resp),
            ):
                res = ai_audit.run_audit(mode="live", outdir=tmpdir, stocks=["AAPL"])

            raw_files = sorted((Path(tmpdir) / "raw").glob("*.json"))
            self.assertEqual(len(raw_files), 3)
            saved = json.loads(raw_files[0].read_text(encoding="utf-8"))
            self.assertEqual(saved["prompt"], "test prompt")
            self.assertEqual(res["counts"]["consistent"], 9)

            rescored_dir = Path(tmpdir) / "rescored"
            res2 = ai_audit.rescore_from_raw(str(Path(tmpdir) / "raw"), str(rescored_dir))
            self.assertEqual(res2["counts"], res["counts"])
            summary_text = Path(res2["summary"]).read_text(encoding="utf-8")
            self.assertIn("Distinct stocks: 1", summary_text)
            self.assertIn("Breakdown by Claim Type:", summary_text)
            self.assertIn("Alignment Distribution", summary_text)


if __name__ == "__main__":
    unittest.main()

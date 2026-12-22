import unittest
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


if __name__ == "__main__":
    unittest.main()

import unittest
import candlestick_logic


class TestCandlesticks(unittest.TestCase):
    def test_doji_detected(self):
        # Small body, symmetric long upper and lower shadows
        pat = candlestick_logic.detect_enhanced_patterns(
            o=100.0, h=110.0, l=90.0, c=100.2,
            prev_o=99.0, prev_h=102.0, prev_l=98.0, prev_c=100.0,
            prev2_o=98.0, prev2_h=100.0, prev2_l=97.0, prev2_c=99.0,
            volume_ok=True,
        )
        self.assertIsNotNone(pat)
        self.assertEqual(pat.name, "Doji")

    def test_hammer_detected(self):
        # Small body near high, long lower shadow >= 2.5x body, tiny upper shadow
        pat = candlestick_logic.detect_enhanced_patterns(
            o=100.0, h=100.4, l=90.0, c=100.2,
            prev_o=103.0, prev_h=104.0, prev_l=100.0, prev_c=101.0,
            prev2_o=105.0, prev2_h=106.0, prev2_l=102.0, prev2_c=103.0,
            volume_ok=True,
        )
        # Body = 0.2 (< 10% range). Use body=2.0, range=10.0, lower=7.5, upper=0.5
        pat = candlestick_logic.detect_enhanced_patterns(
            o=97.5, h=100.0, l=90.0, c=99.5,
            prev_o=103.0, prev_h=104.0, prev_l=100.0, prev_c=101.0,
            prev2_o=105.0, prev2_h=106.0, prev2_l=102.0, prev2_c=103.0,
            volume_ok=True,
        )
        self.assertIsNotNone(pat)
        self.assertEqual(pat.name, "Hammer")

    def test_bullish_engulfing_detected(self):
        pat = candlestick_logic.detect_enhanced_patterns(
            o=98.0, h=105.0, l=97.5, c=104.0,
            prev_o=102.0, prev_h=103.0, prev_l=99.0, prev_c=99.5,
            prev2_o=104.0, prev2_h=105.0, prev2_l=101.0, prev2_c=102.0,
            volume_ok=True,
        )
        self.assertIsNotNone(pat)
        self.assertEqual(pat.name, "Bullish Engulfing")

    def test_bearish_engulfing_detected(self):
        pat = candlestick_logic.detect_enhanced_patterns(
            o=104.0, h=104.5, l=97.0, c=98.0,
            prev_o=99.5, prev_h=103.0, prev_l=99.0, prev_c=102.0,
            prev2_o=97.0, prev2_h=100.0, prev2_l=96.0, prev2_c=99.0,
            volume_ok=True,
        )
        self.assertIsNotNone(pat)
        self.assertEqual(pat.name, "Bearish Engulfing")


if __name__ == "__main__":
    unittest.main()

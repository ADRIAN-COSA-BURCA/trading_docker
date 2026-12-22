# trading_modular/candlestick_logic.py

from collections import namedtuple
import pandas as pd

Pattern = namedtuple('Pattern', ['name', 'description'])


def enhanced_candlestick_detection(data):
    """
    Enhanced candlestick pattern detection focused on the provided trading data.
    This function now analyzes the entire DataFrame it receives.
    """
    patterns = []
    recent_data = data  # Analyze the entire dataset passed to the function

    if len(recent_data) < 3:
        return []  # Not enough data to check for 3-candle patterns

    for i in range(2, len(recent_data)):
        date = recent_data.index[i]
        o, h, l, c = (recent_data['Open'].iloc[i], recent_data['High'].iloc[i],
                      recent_data['Low'].iloc[i], recent_data['Close'].iloc[i])
        prev_o, prev_h, prev_l, prev_c = (recent_data['Open'].iloc[i - 1], recent_data['High'].iloc[i - 1],
                                          recent_data['Low'].iloc[i - 1], recent_data['Close'].iloc[i - 1])
        prev2_o, prev2_h, prev2_l, prev2_c = (recent_data['Open'].iloc[i - 2], recent_data['High'].iloc[i - 2],
                                              recent_data['Low'].iloc[i - 2], recent_data['Close'].iloc[i - 2])

        volume_validation = True
        if 'Volume' in recent_data.columns and len(recent_data) > 10:
            current_vol = recent_data['Volume'].iloc[i]
            avg_vol = recent_data['Volume'].iloc[max(0, i - 10):i].mean()
            volume_validation = current_vol > avg_vol * 0.25

        pattern_detected = detect_enhanced_patterns(o, h, l, c, prev_o, prev_h, prev_l, prev_c,
                                                    prev2_o, prev2_h, prev2_l, prev2_c, volume_validation)

        if pattern_detected:
            patterns.append((date, pattern_detected))

    print(f"🔍 Scanned {len(recent_data)} candles → Found {len(patterns)} raw patterns")
    return patterns


def generate_enhanced_pattern_table(patterns, data):
    """
    Generate pattern table with market context validation,
    and prepend an analysis of the most recent candle.
    """
    pattern_data = []

    # --- NEW: Analyze the latest candle and add it as the first row ---
    if not data.empty:
        latest = data.iloc[-1]
        o, h, l, c = latest['Open'], latest['High'], latest['Low'], latest['Close']
        date = data.index[-1]
        range_val = h - l

        if range_val > 0:
            body = abs(c - o)
            description_parts = []

            if c > o:
                description_parts.append("Green candle (bullish sentiment).")
            else:
                description_parts.append("Red candle (bearish sentiment).")

            body_ratio = body / range_val
            if body_ratio < 0.3:
                description_parts.append("Small body indicates indecision.")
            elif body_ratio > 0.7:
                description_parts.append("Large body indicates strong conviction.")

            upper_shadow = h - max(o, c)
            lower_shadow = min(o, c) - l
            if upper_shadow / range_val > 0.3:
                description_parts.append("Notable upper shadow (selling pressure).")
            if lower_shadow / range_val > 0.3:
                description_parts.append("Notable lower shadow (buying pressure).")

            latest_candle_analysis = {
                'Date': date.strftime('%Y-%m-%d'),
                'Pattern': 'Latest Candle',
                'Price': f"${c:.2f}",
                'Status': '⚪ Info',
                'Description': ' '.join(description_parts)
            }
            pattern_data.append(latest_candle_analysis)

    # Process the other detected named patterns
    if data.empty:
        return pattern_data

    sorted_patterns = sorted(patterns, key=lambda x: x[0], reverse=True)
    current_price = float(data['Close'].iloc[-1])

    for date, pattern in sorted_patterns:
        try:
            raw_price = data.loc[date, 'Close']
            if isinstance(raw_price, pd.Series):
                raw_price = raw_price.iloc[-1]
            pattern_price = float(raw_price)
            validation = "⚪ Neutral"
            if any(k in pattern.name for k in ('Bullish', 'Hammer', 'Morning Star')):
                if current_price >= pattern_price * 1.005:
                    validation = "✅ Confirmed"
                elif current_price >= pattern_price * 0.995:
                    validation = "⏳ Pending"
                else:
                    validation = "❌ Failed"
            elif any(k in pattern.name for k in ('Bearish', 'Shooting Star', 'Evening Star')):
                if current_price <= pattern_price * 0.995:
                    validation = "✅ Confirmed"
                elif current_price <= pattern_price * 1.005:
                    validation = "⏳ Pending"
                else:
                    validation = "❌ Failed"

            pattern_data.append({
                'Date': date.strftime('%Y-%m-%d'),
                'Pattern': pattern.name,
                'Price': f"${pattern_price:.2f}",
                'Status': validation,
                'Description': pattern.description
            })
        except (KeyError, IndexError, TypeError, ValueError):
            continue

    return pattern_data


def identify_candlestick_patterns(data):
    """Wrapper function - calls enhanced detection"""
    return enhanced_candlestick_detection(data)


# --- All other functions (detect_enhanced_patterns, is_enhanced_doji, etc.) remain the same ---
# (The provided code block contains the full logic needed for the file)

def detect_enhanced_patterns(o, h, l, c, prev_o, prev_h, prev_l, prev_c, prev2_o, prev2_h, prev2_l, prev2_c, volume_ok):
    body = abs(c - o);
    range_val = h - l;
    upper_shadow = h - max(o, c);
    lower_shadow = min(o, c) - l
    prev_body = abs(prev_c - prev_o);
    prev_range = prev_h - prev_l
    if range_val == 0 or prev_range == 0: return None
    if is_enhanced_doji(o, h, l, c, body, range_val, upper_shadow, lower_shadow): return Pattern('Doji',
                                                                                                 'Strong indecision pattern.')
    if is_enhanced_hammer(o, h, l, c, body, range_val, lower_shadow, upper_shadow): return Pattern('Hammer',
                                                                                                   'Bullish reversal pattern.')
    if is_enhanced_shooting_star(o, h, l, c, body, range_val, lower_shadow, upper_shadow): return Pattern(
        'Shooting Star', 'Bearish reversal pattern.')
    if volume_ok and is_enhanced_bullish_engulfing(prev_o, prev_c, o, c, prev_body, body): return Pattern(
        'Bullish Engulfing', 'Strong bullish reversal.')
    if volume_ok and is_enhanced_bearish_engulfing(prev_o, prev_c, o, c, prev_body, body): return Pattern(
        'Bearish Engulfing', 'Strong bearish reversal.')
    if volume_ok and is_enhanced_morning_star(prev2_o, prev2_c, prev_o, prev_c, o, c): return Pattern('Morning Star',
                                                                                                      'Strong bullish reversal: 3-candle pattern.')
    if volume_ok and is_enhanced_evening_star(prev2_o, prev2_c, prev_o, prev_c, o, c): return Pattern('Evening Star',
                                                                                                      'Strong bearish reversal: 3-candle pattern.')
    return None


def is_enhanced_doji(o, h, l, c, body, range_val, upper_shadow, lower_shadow):
    body_ratio = body / range_val if range_val > 0 else 0
    shadow_ratio = min(upper_shadow, lower_shadow) / max(upper_shadow, lower_shadow) if max(upper_shadow,
                                                                                            lower_shadow) > 0 else 0
    return (body_ratio <= 0.03 and shadow_ratio >= 0.6 and upper_shadow > body * 3 and lower_shadow > body * 3)


def is_enhanced_hammer(o, h, l, c, body, range_val, lower_shadow, upper_shadow):
    if range_val == 0 or body == 0: return False
    return (
                lower_shadow >= body * 2.5 and upper_shadow <= body * 0.3 and body >= range_val * 0.1 and body <= range_val * 0.4 and lower_shadow >= range_val * 0.6)


def is_enhanced_shooting_star(o, h, l, c, body, range_val, lower_shadow, upper_shadow):
    if range_val == 0 or body == 0: return False
    return (
                upper_shadow >= body * 2.5 and lower_shadow <= body * 0.3 and body >= range_val * 0.1 and body <= range_val * 0.4 and upper_shadow >= range_val * 0.6)


def is_enhanced_bullish_engulfing(prev_o, prev_c, o, c, prev_body, body):
    return (prev_c < prev_o and c > o and c > prev_o and o < prev_c and body > prev_body * 1.2 and prev_body > 0)


def is_enhanced_bearish_engulfing(prev_o, prev_c, o, c, prev_body, body):
    return (prev_c > prev_o and c < o and c < prev_o and o > prev_c and body > prev_body * 1.2 and prev_body > 0)


def is_enhanced_morning_star(prev2_o, prev2_c, prev_o, prev_c, o, c):
    prev2_body = abs(prev2_c - prev2_o);
    prev_body = abs(prev_c - prev_o);
    current_body = abs(c - o)
    if prev2_body == 0 or current_body == 0: return False
    return (prev2_c < prev2_o and prev_body < prev2_body * 0.4 and c > o and current_body > prev2_body * 0.6 and c > (
                prev2_o + prev2_c) / 2 and min(prev_o, prev_c) < prev2_c)


def is_enhanced_evening_star(prev2_o, prev2_c, prev_o, prev_c, o, c):
    prev2_body = abs(prev2_c - prev2_o);
    prev_body = abs(prev_c - prev_o);
    current_body = abs(c - o)
    if prev2_body == 0 or current_body == 0: return False
    return (prev2_c > prev2_o and prev_body < prev2_body * 0.4 and c < o and current_body > prev2_body * 0.6 and c < (
                prev2_o + prev2_c) / 2 and max(prev_o, prev_c) > prev2_c)


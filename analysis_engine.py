# trading_modular/analysis_engine.py

import pandas as pd
import numpy as np


# --- Helper functions for analysis ---

def swing_levels(data, window=5, tolerance=0.002):
    closes = data['Close'].values
    supports, resistances = [], []
    for i in range(window, len(closes) - window):
        val = closes[i]
        if all(val <= closes[j] for j in range(i - window, i + window + 1) if j != i):
            if any(val < closes[j] for j in range(i - window, i + window + 1) if j != i):
                supports.append(val)
        if all(val >= closes[j] for j in range(i - window, i + window + 1) if j != i):
            if any(val > closes[j] for j in range(i - window, i + window + 1) if j != i):
                resistances.append(val)

    def filter_levels(levels):
        if not levels:
            return []
        filtered = []
        for level in sorted(set(levels)):
            if not filtered or abs(level - filtered[-1]) / max(filtered[-1], 0.01) > tolerance:
                filtered.append(level)
        return filtered

    return filter_levels(supports), filter_levels(resistances)


def calculate_choppiness_index(data, period=14):
    """
    Calculate Choppiness Index (CHOP)
    """
    try:
        if period <= 1 or len(data) < period + 1:
            return pd.Series(np.nan, index=data.index)
        high = data['High']
        low = data['Low']
        close = data['Close']
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        sum_tr = true_range.rolling(window=period).sum()
        highest_high = high.rolling(window=period).max()
        lowest_low = low.rolling(window=period).min()
        price_range = (highest_high - lowest_low).replace(0, np.nan)
        ratio = (sum_tr / price_range).replace([np.inf, -np.inf], np.nan)
        ratio = ratio.where(ratio > 0, np.nan)
        chop = 100 * np.log10(ratio) / np.log10(period)
        return chop.replace([np.inf, -np.inf], np.nan)
    except Exception as e:
        print(f"Choppiness Index calculation error: {e}")
        return pd.Series(np.nan, index=data.index)


def get_fibonacci_table_row(data, lookback=60):
    """
    Returns a dictionary representing Fibonacci retracement levels for display in a table row.
    """
    recent_data = data.tail(lookback)
    max_price = recent_data['High'].max()
    min_price = recent_data['Low'].min()
    diff = max_price - min_price
    levels = {
        'Fib 0%': round(max_price, 2),
        'Fib 23.6%': round(max_price - 0.236 * diff, 2),
        'Fib 38.2%': round(max_price - 0.382 * diff, 2),
        'Fib 50%': round(max_price - 0.5 * diff, 2),
        'Fib 61.8%': round(max_price - 0.618 * diff, 2),
        'Fib 78.6%': round(max_price - 0.786 * diff, 2),
        'Fib 100%': round(min_price, 2),
    }
    return levels


# --- Core Indicator Analysis Functions ---

def analyze_support_resistance(data):
    if data is None or data.empty or 'Close' not in data.columns:
        return 5, "Close: n/a, Sup: n/a, Res: n/a", "Support/Resistance data not available."
    close = data['Close'].iloc[-1]
    if pd.isna(close) or not np.isfinite(close):
        return 5, "Close: n/a, Sup: n/a, Res: n/a", "Support/Resistance data invalid."
    supports, resistances = swing_levels(data)
    supports = [s for s in supports if s > close * 0.5 and s < close]
    resistances = [r for r in resistances if r > close and r < close * 1.5]
    nearest_support = max(supports) if supports else None
    nearest_resistance = min(resistances) if resistances else None
    explanation = ""
    score = 5
    if nearest_resistance and close > nearest_resistance:
        explanation = "Price broke out above resistance ⬆️ (momentum breakout)"
        score = 9
    elif nearest_support and close < nearest_support:
        explanation = "Price fell below support ⬇️ (momentum breakdown)"
        score = 1
    elif nearest_resistance and abs(close - nearest_resistance) < 0.003 * nearest_resistance:
        explanation = "Price is testing resistance."
        score = 7
    elif nearest_support and abs(close - nearest_support) < 0.003 * nearest_support:
        explanation = "Price is testing support."
        score = 3
    else:
        explanation = "Price is between major support and resistance."
        score = 5
    support_text = ', '.join(f'{s:.2f}' for s in supports[-3:]) if supports else 'n/a'
    resistance_text = ', '.join(f'{r:.2f}' for r in resistances[:3]) if resistances else 'n/a'
    levels = f"Nearby Supports: {support_text} | Nearby Resistances: {resistance_text}"
    support_str = f"{nearest_support:.2f}" if nearest_support else 'n/a'
    resistance_str = f"{nearest_resistance:.2f}" if nearest_resistance else 'n/a'
    return score, f"Close: {close:.2f}, Sup: {support_str}, Res: {resistance_str}", explanation + " " + levels





def analyze_choppiness(indicators):
    try:
        if 'CHOP' not in indicators.columns or indicators['CHOP'].empty:
            return 5, "Choppiness Index data not available"
        chop = indicators['CHOP'].iloc[-1]
        if pd.isna(chop) or not np.isfinite(chop):
            return 5, "Choppiness Index calculation returned NaN"
        if chop >= 61.8:
            explanation = f"CHOP {chop:.1f}: Choppy/sideways market. Trend indicators less reliable."
            score = 3
        elif chop <= 38.2:
            explanation = f"CHOP {chop:.1f}: Strong trending market. Trend indicators highly reliable."
            score = 8
        else:
            explanation = f"CHOP {chop:.1f}: Transitional market. Mixed signals expected."
            score = 5
        return score, explanation
    except Exception as e:
        return 5, f"Choppiness analysis error: {str(e)}"


def analyze_atr(indicators):
    try:
        if 'ATR' not in indicators.columns or indicators['ATR'].empty:
            return 5, "ATR data not available."
        atr_series = indicators['ATR'].replace([np.inf, -np.inf], np.nan).dropna()
        if atr_series.empty:
            return 5, "ATR calculation returned NaN."
        atr = atr_series.iloc[-1]
        mean_atr = atr_series.mean()
        if pd.isna(atr) or pd.isna(mean_atr) or not np.isfinite(atr) or not np.isfinite(mean_atr):
            return 5, "ATR calculation returned invalid values."
        if atr > mean_atr * 1.3:
            explanation = f"ATR is high ({atr:.2f}): market volatile."
            score = 4
        elif atr < mean_atr * 0.7:
            explanation = f"ATR is low ({atr:.2f}): market calm."
            score = 6
        else:
            explanation = f"ATR is normal ({atr:.2f})."
            score = 5
        return score, explanation
    except Exception as e:
        return 5, f"ATR analysis error: {str(e)}"


def analyze_rsi(indicators, data):
    try:
        if 'RSI_14' not in indicators.columns or indicators['RSI_14'].empty:
            return 5, "RSI data not available"
        rsi = indicators['RSI_14'].iloc[-1]
        if pd.isna(rsi):
            return 5, "RSI calculation returned NaN"
        if rsi > 70:
            explanation = f"RSI overbought ({rsi:.2f}). Possible caution"
            score = 2
        elif rsi < 30:
            explanation = f"RSI oversold ({rsi:.2f}). Possible bounce"
            score = 10
        else:
            explanation = f"RSI neutral ({rsi:.2f})"
            score = 5
        return score, explanation
    except Exception as e:
        return 5, f"RSI analysis error: {str(e)}"


def analyze_macd(indicators):
    try:
        required_cols = ['MACD', 'MACDs']
        for col in required_cols:
            if col not in indicators.columns or indicators[col].empty:
                return 5, f"MACD data not available ({col} missing)"
        macd = indicators['MACD'].iloc[-1]
        signal = indicators['MACDs'].iloc[-1]
        if pd.isna(macd) or pd.isna(signal):
            return 5, "MACD calculation returned NaN values"
        hist = macd - signal
        if macd > signal:
            explanation = f"MACD bullish ({macd:.2f} > {signal:.2f}), histogram: {hist:.2f} (momentum up)"
            score = 7
        elif macd < signal:
            explanation = f"MACD bearish ({macd:.2f} < {signal:.2f}), histogram: {hist:.2f} (momentum down)"
            score = 3
        else:
            explanation = f"MACD neutral ({macd:.2f} = {signal:.2f}), histogram: {hist:.2f}"
            score = 5
        return score, explanation
    except Exception as e:
        return 5, f"MACD analysis error: {str(e)}"


def analyze_price_trend(data):
    closes = data['Close'].iloc[-7:]
    up_days = (closes.diff() > 0).sum()
    down_days = (closes.diff() < 0).sum()
    if up_days > 5:
        explain = "Strong uptrend (most last 7 days up)."
        score = 10
    elif down_days > 5:
        explain = "Strong downtrend (most last 7 days down)."
        score = 1
    else:
        explain = "Mixed or weak trend."
        score = 5
    return score, explain


def analyze_bollinger_bands(data, indicators):
    try:
        if data.empty or 'Close' not in data.columns:
            return 5, "Price data not available for Bollinger Bands"
        required_cols = ['BBL', 'BBU']
        for col in required_cols:
            if col not in indicators.columns or indicators[col].empty:
                return 5, f"Bollinger Bands data not available ({col} missing)"
        close = data['Close'].iloc[-1]
        lower = indicators['BBL'].iloc[-1]
        upper = indicators['BBU'].iloc[-1]
        if pd.isna(close) or pd.isna(lower) or pd.isna(upper):
            return 5, "Bollinger Bands calculation returned NaN values"
        if close < lower:
            explain = f"Close {close:.2f} below lower BB ({lower:.2f}): possible bounce"
            score = 8
        elif close > upper:
            explain = f"Close {close:.2f} above upper BB ({upper:.2f}): risk of pullback"
            score = 2
        else:
            explain = f"Close within BBs (L {lower:.2f}, U {upper:.2f})"
            score = 5
        return score, explain
    except Exception as e:
        return 5, f"Bollinger Bands analysis error: {str(e)}"


def analyze_golden_death_cross(data):
    try:
        if len(data) < 200:
            return 5, "Insufficient data for Golden/Death cross analysis"
        sma50 = data['Close'].rolling(50).mean()
        sma200 = data['Close'].rolling(200).mean()
        if sma50.empty or sma200.empty:
            return 5, "Unable to calculate moving averages"
        sma50v = sma50.iloc[-1]
        sma200v = sma200.iloc[-1]
        if pd.isna(sma50v) or pd.isna(sma200v):
            return 5, "Not enough data for Golden/Death cross"
        if sma50v > sma200v:
            explain = f"SMA50 ({sma50v:.2f}) above SMA200 ({sma200v:.2f}): bull trend"
            score = 9
        elif sma50v < sma200v:
            explain = f"SMA50 ({sma50v:.2f}) below SMA200 ({sma200v:.2f}): bear trend"
            score = 1
        else:
            explain = "SMA50 and SMA200 equal"
            score = 5
        return score, explain
    except Exception as e:
        return 5, f"Golden/Death cross error: {str(e)}"


def analyze_aroon(indicators):
    try:
        required_cols = ['AROONU_25', 'AROOND_25']
        for col in required_cols:
            if col not in indicators.columns or indicators[col].empty:
                return 5, f"Aroon data not available ({col} missing)"
        up = indicators['AROONU_25'].iloc[-1]
        down = indicators['AROOND_25'].iloc[-1]
        if pd.isna(up) or pd.isna(down):
            return 5, "Aroon calculation returned NaN values"
        if up > 70 and down < 30:
            explain = f"Aroon Up {up:.0f}>70, Down {down:.0f}<30: uptrend"
            score = 8
        elif down > 70 and up < 30:
            explain = f"Aroon Down {down:.0f}>70, Up {up:.0f}<30: downtrend"
            score = 2
        else:
            explain = f"Aroon neutral (Up {up:.0f}, Down {down:.0f})"
            score = 5
        return score, explain
    except Exception as e:
        return 5, f"Aroon analysis error: {str(e)}"


def analyze_mfi(indicators):
    try:
        if 'MFI' not in indicators.columns or indicators['MFI'].empty:
            return 5, "MFI data not available"
        mfi = indicators['MFI'].iloc[-1]
        if pd.isna(mfi):
            return 5, "MFI calculation returned NaN"
        if mfi > 80:
            explanation = f"MFI overbought ({mfi:.2f})"
            score = 2
        elif mfi < 20:
            explanation = f"MFI oversold ({mfi:.2f})"
            score = 10
        else:
            explanation = f"MFI neutral ({mfi:.2f})"
            score = 5
        return score, explanation
    except Exception as e:
        return 5, f"MFI analysis error: {str(e)}"


def analyze_stochastic(indicators):
    try:
        required_cols = ['STOCHK', 'STOCHD']
        for col in required_cols:
            if col not in indicators.columns or indicators[col].empty:
                return 5, f"Stochastic data not available ({col} missing)"
        k = indicators['STOCHK'].iloc[-1]
        d = indicators['STOCHD'].iloc[-1]
        if pd.isna(k) or pd.isna(d):
            return 5, "Stochastic calculation returned NaN values"
        if k < 20 and d < 20:
            explain = f"Stochastic oversold (%K {k:.2f}, %D {d:.2f}): possible reversal up"
            score = 8
        elif k > 80 and d > 80:
            explain = f"Stochastic overbought (%K {k:.2f}, %D {d:.2f}): reversal risk"
            score = 2
        else:
            explain = f"Stochastic neutral (%K {k:.2f}, %D {d:.2f})"
            score = 5
        return score, explain
    except Exception as e:
        return 5, f"Stochastic analysis error: {str(e)}"


def adaptive_scoring_with_chop(indicators, base_scores, weights):
    weights = dict(weights)
    chop = 50.0
    if 'CHOP' in indicators.columns and not indicators['CHOP'].empty:
        raw_chop = indicators['CHOP'].iloc[-1]
        if pd.notna(raw_chop) and np.isfinite(raw_chop):
            chop = float(raw_chop)
    is_trending = chop <= 38.2
    is_choppy = chop >= 61.8
    if is_trending:
        for key, factor in (('EMA', 1.15), ('MACD', 1.15), ('Ichimoku', 1.10), ('RSI', 0.90), ('Stochastic', 0.85)):
            if key in weights:
                weights[key] *= factor
    elif is_choppy:
        for key, factor in (('RSI', 1.15), ('Stochastic', 1.15), ('Bollinger Bands', 1.10), ('EMA', 0.85), ('MACD', 0.85)):
            if key in weights:
                weights[key] *= factor
    total_weight = sum(weights.values())
    if total_weight <= 0 or not np.isfinite(total_weight):
        return weights
    return {k: v / total_weight for k, v in weights.items()}


def analyze_ema(indicators, data):
    try:
        required_cols = ['EMA_short', 'EMA_long']
        for col in required_cols:
            if col not in indicators.columns or indicators[col].empty:
                return 5, f"EMA data not available ({col} missing)"
        if len(indicators) < 8:
            return 5, "Insufficient data for EMA angle calculation"
        ema_short = indicators['EMA_short'].iloc[-1]
        ema_long = indicators['EMA_long'].iloc[-1]
        close = data['Close'].iloc[-1]
        if pd.isna(ema_short) or pd.isna(ema_long) or pd.isna(close):
            return 5, "EMA calculation returned NaN values"
        ema_short_prev = indicators['EMA_short'].iloc[-8]
        ema_long_prev = indicators['EMA_long'].iloc[-8]
        if pd.isna(ema_short_prev) or pd.isna(ema_long_prev):
            return 5, "Insufficient EMA history for angle calculation"
        angle_short = ema_short - ema_short_prev
        angle_long = ema_long - ema_long_prev
        explain = f"EMA_short: {ema_short:.2f} (angle {angle_short:+.2f}), EMA_long: {ema_long:.2f} (angle {angle_long:+.2f})"
        if close > ema_short > ema_long and angle_short > 0 and angle_long > 0:
            explain += " - strong rising trend"
            score = 9
        elif close < ema_short < ema_long and angle_short < 0 and angle_long < 0:
            explain += " - strong falling trend"
            score = 1
        else:
            explain += " - sideways/weak trend"
            score = 5
        return score, explain
    except Exception as e:
        return 5, f"EMA analysis error: {str(e)}"


def analyze_ichimoku(indicators, data):
    try:
        if data.empty or 'Close' not in data.columns:
            return 5, "Price data not available for Ichimoku"
        required_cols = ['ICHIMOKU_SPANA', 'ICHIMOKU_SPANB']
        for col in required_cols:
            if col not in indicators.columns or indicators[col].empty:
                return 5, f"Ichimoku data not available ({col} missing)"
        close = data['Close'].iloc[-1]
        span_a = indicators['ICHIMOKU_SPANA'].iloc[-1]
        span_b = indicators['ICHIMOKU_SPANB'].iloc[-1]
        if pd.isna(close) or pd.isna(span_a) or pd.isna(span_b):
            return 5, "Ichimoku calculation returned NaN values"
        if close > max(span_a, span_b):
            explanation = "Price above cloud: bullish regime"
            score = 8
        elif close < min(span_a, span_b):
            explanation = "Price below cloud: bearish regime"
            score = 2
        else:
            explanation = "Price in cloud: unclear trend"
            score = 5
        return score, explanation
    except Exception as e:
        return 5, f"Ichimoku analysis error: {str(e)}"


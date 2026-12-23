"""
scoring.py — Shared single source of truth for technical scoring and
multi-timeframe alignment, imported by both analysis_controller.py and
backtest_rq1.py so live and evaluated scoring cannot drift apart.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from analysis_engine import (
    adaptive_scoring_with_chop,
    analyze_aroon,
    analyze_atr,
    analyze_bollinger_bands,
    analyze_choppiness,
    analyze_ema,
    analyze_golden_death_cross,
    analyze_ichimoku,
    analyze_macd,
    analyze_mfi,
    analyze_price_trend,
    analyze_rsi,
    analyze_stochastic,
    analyze_support_resistance,
)
from divergence import detect_all_divergences

WEIGHTS: Dict[str, float] = {
    "Golden/Death Cross": 0.052,
    "EMA": 0.190,
    "Ichimoku": 0.147,
    "MACD": 0.113,
    "Support/Resistance": 0.103,
    "Bollinger Bands": 0.079,
    "RSI": 0.061,
    "Price Trend": 0.052,
    "Choppiness Index": 0.065,
    "Aroon": 0.035,
    "MFI": 0.017,
    "Stochastic": 0.017,
    "ATR": 0.045,
    "RSI Divergence": 0.036,
}

INDICATOR_NAMES: List[str] = [
    "Golden/Death Cross",
    "EMA",
    "Ichimoku",
    "Bollinger Bands",
    "RSI",
    "MACD",
    "Price Trend",
    "Aroon",
    "MFI",
    "Stochastic",
    "Support/Resistance",
    "ATR",
    "RSI Divergence",
    "Choppiness Index",
]


def compute_divergence_score(data: pd.DataFrame, indicators: pd.DataFrame) -> Tuple[int, str, list]:
    """Compute RSI divergence score (-1, 0, +1), explanation, and chronological list."""
    try:
        dv = pd.DataFrame(index=data.index)
        dv["Close"] = data["Close"]
        dv["RSI_14"] = indicators["RSI_14"]
        dv = dv.dropna()
        all_divergences = detect_all_divergences(dv, lookback=0, order=5)
        if not all_divergences:
            return 0, f"No RSI divergence detected in the last {len(data)} bars.", []
        latest = all_divergences[-1]
        explain = f"{len(all_divergences)} divergences found. Latest is {latest['divergence_type']}."
        score = 1 if latest["divergence_type"] == "Bullish" else (-1 if latest["divergence_type"] == "Bearish" else 0)
        return score, explain, all_divergences
    except Exception:
        return 0, "Divergence analysis unavailable.", []


def apply_group_amplification(total_score: float, data: pd.DataFrame, indicators: pd.DataFrame) -> float:
    """Apply bull/bear trend-agreement multiplier and clamp to [0.0, 10.0]."""
    try:
        bull_flags = sum([
            indicators["EMA_short"].iloc[-1] > indicators["EMA_long"].iloc[-1]
            and indicators["EMA_short"].iloc[-1] - indicators["EMA_short"].iloc[-8] > 0,
            indicators["MACD"].iloc[-1] > indicators["MACDs"].iloc[-1],
            data["Close"].iloc[-1] > max(indicators["ICHIMOKU_SPANA"].iloc[-1], indicators["ICHIMOKU_SPANB"].iloc[-1]),
            indicators["AROONU_25"].iloc[-1] > 70 and indicators["AROOND_25"].iloc[-1] < 30,
        ])
        bear_flags = sum([
            indicators["EMA_short"].iloc[-1] < indicators["EMA_long"].iloc[-1]
            and indicators["EMA_short"].iloc[-1] - indicators["EMA_short"].iloc[-8] < 0,
            indicators["MACD"].iloc[-1] < indicators["MACDs"].iloc[-1],
            data["Close"].iloc[-1] < min(indicators["ICHIMOKU_SPANA"].iloc[-1], indicators["ICHIMOKU_SPANB"].iloc[-1]),
            indicators["AROONU_25"].iloc[-1] < 30 and indicators["AROOND_25"].iloc[-1] > 70,
        ])
        if bull_flags >= 3:
            total_score = min(10.0, round(total_score * 1.15, 2))
        elif bear_flags >= 3:
            total_score = max(0.0, round(total_score * 0.85, 2))
    except Exception:
        pass
    return total_score


def compute_technical_scores(
    data: pd.DataFrame,
    indicators: pd.DataFrame,
    use_adaptive: bool = True,
) -> Dict:
    """Evaluate all 13 indicators plus RSI divergence and compute weighted score."""
    gd_score, gd_explain = analyze_golden_death_cross(data)
    ema_score, ema_explain = analyze_ema(indicators, data)
    ich_score, ich_explain = analyze_ichimoku(indicators, data)
    bb_score, bb_explain = analyze_bollinger_bands(data, indicators)
    rsi_score, rsi_explain = analyze_rsi(indicators, data)
    macd_score, macd_explain = analyze_macd(indicators)
    trend_score, trend_explain = analyze_price_trend(data)
    aroon_score, aroon_explain = analyze_aroon(indicators)
    mfi_score, mfi_explain = analyze_mfi(indicators)
    stoch_score, stoch_explain = analyze_stochastic(indicators)
    sr_score, sr_val, sr_explain = analyze_support_resistance(data)
    atr_score, atr_explain = analyze_atr(indicators)
    chop_score, chop_explain = analyze_choppiness(indicators)
    div_score, div_explain, all_divergences = compute_divergence_score(data, indicators)

    scores = [
        gd_score, ema_score, ich_score, bb_score,
        rsi_score, macd_score, trend_score, aroon_score,
        mfi_score, stoch_score, sr_score, atr_score,
        div_score, chop_score,
    ]

    weights_dict = dict(WEIGHTS)
    if use_adaptive:
        weights_dict = adaptive_scoring_with_chop(indicators, scores, weights_dict)

    weights = [weights_dict[k] for k in INDICATOR_NAMES]
    contributions = [round(s * w, 2) for s, w in zip(scores, weights)]
    total_score = round(sum(contributions), 2)
    total_score = apply_group_amplification(total_score, data, indicators)

    return {
        "indicator_names": INDICATOR_NAMES,
        "scores": scores,
        "weights": weights,
        "contributions": contributions,
        "total_score": total_score,
        "all_divergences": all_divergences,
        "explanations": {
            "Golden/Death Cross": gd_explain,
            "EMA": ema_explain,
            "Ichimoku": ich_explain,
            "Bollinger Bands": bb_explain,
            "RSI": rsi_explain,
            "MACD": macd_explain,
            "Price Trend": trend_explain,
            "Aroon": aroon_explain,
            "MFI": mfi_explain,
            "Stochastic": stoch_explain,
            "Support/Resistance": sr_explain,
            "ATR": atr_explain,
            "RSI Divergence": div_explain,
            "Choppiness Index": chop_explain,
        },
        "supres_val": sr_val,
    }


def classify_score(score: Optional[float], midpoint: float = 5.0, neutral_band: float = 0.25) -> str:
    """Classify a 1-10 score relative to the neutral midpoint."""
    if score is None or (isinstance(score, float) and not np.isfinite(score)):
        return "unavailable"
    if score > midpoint + neutral_band:
        return "bullish"
    if score < midpoint - neutral_band:
        return "bearish"
    return "neutral"


def compute_timeframe_alignment(
    mtfa_scores: Dict[str, Optional[float]],
    midpoint: float = 5.0,
    neutral_band: float = 0.25,
) -> Dict:
    """
    Deterministically compute timeframe alignment relative to the 5.0 midpoint
    so AI commentary cannot misdescribe mixed signals as aligned.

    Exact state definitions (default ``midpoint=5.0``, ``neutral_band=0.25``):
    - Per-timeframe label via ``classify_score``:
      * ``bullish`` if score > 5.25
      * ``bearish`` if score < 4.75
      * ``neutral`` if 4.75 <= score <= 5.25
    - Side of midpoint: ``above_5`` (>5.0), ``below_5`` (<5.0), or ``at_5`` (==5.0).
    - Aggregate alignment state:
      * ``aligned``: all timeframes share the SAME label AND lie on the SAME side
        of the 5.0 midpoint (e.g. all bullish >5.25, or all bearish <4.75).
      * ``mixed``: all timeframes share the same label (typically all ``neutral``)
        but fall on DIFFERENT sides of 5.0 (e.g. 4.90, 5.05, 5.10).
      * ``diverging``: timeframes fall into at least two different labels
        (e.g. one ``neutral`` and two ``bearish``, or ``bullish`` and ``bearish``).
      * ``unavailable``: no finite timeframe scores supplied.
    """
    labels = {
        tf: classify_score(sc, midpoint=midpoint, neutral_band=neutral_band)
        for tf, sc in (mtfa_scores or {}).items()
        if sc is not None
    }
    if not labels:
        return {"alignment": "unavailable", "labels": {}, "summary": "Insufficient timeframe data."}

    unique_dirs = set(labels.values())
    # Also check strict side-of-midpoint (above 5 vs below 5) to catch e.g. 4.90 vs 5.08 vs 5.33
    sides = {"above_5" if sc > midpoint else ("below_5" if sc < midpoint else "at_5")
             for sc in (mtfa_scores or {}).values() if sc is not None}

    if len(unique_dirs) == 1 and len(sides) == 1:
        only_dir = next(iter(unique_dirs))
        alignment = "aligned"
        summary = f"All timeframes are {only_dir} (on the same side of the {midpoint:.1f} neutral midpoint)."
    elif len(unique_dirs) == 1:
        alignment = "mixed"
        summary = f"Scores fall near the {midpoint:.1f} midpoint on different sides; signals are mixed."
    else:
        alignment = "diverging"
        parts = [f"{tf}: {lbl}" for tf, lbl in labels.items()]
        summary = f"Timeframes show mixed/diverging signals ({', '.join(parts)}) relative to {midpoint:.1f}."

    return {"alignment": alignment, "labels": labels, "summary": summary}

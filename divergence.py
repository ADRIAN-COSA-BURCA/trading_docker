# trading_modular/divergence.py

import numpy as np
import pandas as pd
from scipy.signal import argrelextrema

def detect_all_divergences(data: pd.DataFrame, lookback: int = 0, order: int = 5) -> list:
    """
    Detects all bullish and bearish RSI divergences over a given period.

    Args:
        data (pd.DataFrame): DataFrame with 'Close' and 'RSI_14' columns.
        lookback (int): The number of recent bars to analyze. If 0, analyzes the entire DataFrame.
        order (int): The number of bars on each side to determine a peak or trough.

    Returns:
        list: A list of dictionaries, where each dictionary represents a detected divergence.
    """
    if 'RSI_14' not in data.columns or 'Close' not in data.columns:
        return []

    df = data.iloc[-lookback:] if lookback > 0 else data

    if len(df) < order * 2:
        return []

    # Find all local min/max for price and RSI
    price_max_idx = argrelextrema(df['Close'].values, np.greater_equal, order=order)[0]
    price_min_idx = argrelextrema(df['Close'].values, np.less_equal, order=order)[0]
    rsi_max_idx = argrelextrema(df['RSI_14'].values, np.greater_equal, order=order)[0]
    rsi_min_idx = argrelextrema(df['RSI_14'].values, np.less_equal, order=order)[0]

    all_divergences = []

    # --- Find all Bearish Divergences ---
    # Condition: Higher Highs in Price, Lower Highs in RSI
    for i in range(len(price_max_idx) - 1):
        for j in range(i + 1, len(price_max_idx)):
            p_idx1, p_idx2 = price_max_idx[i], price_max_idx[j]
            price1, price2 = df['Close'].iloc[p_idx1], df['Close'].iloc[p_idx2]

            if price2 > price1: # Higher high in price
                # Find corresponding RSI highs within a small window to ensure they match
                r_idx1_candidates = [r for r in rsi_max_idx if abs(r - p_idx1) < order]
                r_idx2_candidates = [r for r in rsi_max_idx if abs(r - p_idx2) < order]

                if r_idx1_candidates and r_idx2_candidates:
                    r_idx1 = r_idx1_candidates[0]
                    r_idx2 = r_idx2_candidates[0]
                    rsi1, rsi2 = df['RSI_14'].iloc[r_idx1], df['RSI_14'].iloc[r_idx2]

                    if rsi2 < rsi1: # Lower high in RSI
                        all_divergences.append({
                            'divergence_type': 'Bearish',
                            'divergence_points': [df.index[p_idx1], df.index[p_idx2]]
                        })

    # --- Find all Bullish Divergences ---
    # Condition: Lower Lows in Price, Higher Lows in RSI
    for i in range(len(price_min_idx) - 1):
        for j in range(i + 1, len(price_min_idx)):
            p_idx1, p_idx2 = price_min_idx[i], price_min_idx[j]
            price1, price2 = df['Close'].iloc[p_idx1], df['Close'].iloc[p_idx2]

            if price2 < price1: # Lower low in price
                r_idx1_candidates = [r for r in rsi_min_idx if abs(r - p_idx1) < order]
                r_idx2_candidates = [r for r in rsi_min_idx if abs(r - p_idx2) < order]

                if r_idx1_candidates and r_idx2_candidates:
                    r_idx1 = r_idx1_candidates[0]
                    r_idx2 = r_idx2_candidates[0]
                    rsi1, rsi2 = df['RSI_14'].iloc[r_idx1], df['RSI_14'].iloc[r_idx2]

                    if rsi2 > rsi1: # Higher low in RSI
                        all_divergences.append({
                            'divergence_type': 'Bullish',
                            'divergence_points': [df.index[p_idx1], df.index[p_idx2]]
                        })

    # Sort chronologically by the second (most recent) divergence point
    all_divergences.sort(key=lambda d: (d['divergence_points'][1], d['divergence_points'][0]))
    return all_divergences


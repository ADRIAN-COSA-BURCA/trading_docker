# trading_modular/data_processors.py

import pandas as pd
import pandas_ta as ta
import numpy as np
import plotly.graph_objects as go
from datetime import datetime


def ensure_float_columns(data):
    """
    Ensure float data types for required columns in OHLCV data.
    Args:
        data (pd.DataFrame): OHLCV data with columns ['Open', 'High', 'Low', 'Close', 'Volume']
    Returns:
        pd.DataFrame: Data with corrected column types
    """
    data = data.copy()

    # Handle OHLC columns
    for col in ['Open', 'High', 'Low', 'Close']:
        if col in data.columns:
            data[col] = pd.to_numeric(data[col], errors='coerce').astype('float64')

    # Drop rows with missing Close (e.g. trailing unsettled NaN bar on London .L feeds)
    # and fill partial missing O/H/L entries on valid-Close rows from Close.
    if 'Close' in data.columns:
        data = data.dropna(subset=['Close'])
        for col in ['Open', 'High', 'Low']:
            if col in data.columns:
                data[col] = data[col].fillna(data['Close'])

    # Handle Volume column - keep as float64 since volume can be fractional
    if 'Volume' in data.columns:
        data['Volume'] = pd.to_numeric(data['Volume'], errors='coerce').fillna(0).astype('float64')

    return data


def assign_float_column(df, name, series):
    """
    Helper function to assign float column safely to dataframe in-place
    (avoiding repeated full-DataFrame copies).
    """
    if isinstance(series, pd.Series):
        df[name] = pd.to_numeric(series, errors='coerce').astype('float64')
    else:
        numeric_values = pd.to_numeric(series, errors='coerce')
        df[name] = pd.Series(numeric_values, index=df.index, dtype='float64')
    return df


def _find_col(df, prefix):
    """Find first column matching prefix to handle pandas_ta naming differences across versions."""
    matches = [c for c in df.columns if c.startswith(prefix)]
    return matches[0] if matches else None


def calculate_price_change(data):
    """
    Calculate current price, change percentage, and market status.
    """
    if data.empty or len(data) < 2:
        return 0.0, 0.0, False

    current_price = float(data['Close'].iloc[-1])
    prev_price = float(data['Close'].iloc[-2])

    if not np.isfinite(current_price) or not np.isfinite(prev_price) or prev_price == 0:
        return (current_price if np.isfinite(current_price) else 0.0), 0.0, False

    change_percent = ((current_price - prev_price) / prev_price) * 100

    # Simple market open check (weekdays, basic US hours)
    now = datetime.now()
    market_open = now.weekday() < 5 and 9 <= now.hour < 16

    return current_price, change_percent, market_open


def calculate_all_indicators(data):
    """
    Calculate all technical indicators with comprehensive error handling.

    Args:
        data (pd.DataFrame): OHLCV data

    Returns:
        pd.DataFrame: DataFrame with all calculated indicators
    """
    try:
        indicators = pd.DataFrame(index=data.index)
        indicators['Close'] = data['Close']

        # Choppiness Index with error handling
        try:
            from analysis_engine import calculate_choppiness_index
            chop_result = calculate_choppiness_index(data, period=14)
            if chop_result is not None and not chop_result.empty:
                indicators = assign_float_column(indicators, 'CHOP', chop_result)
            else:
                indicators['CHOP'] = np.nan
        except Exception as e:
            print(f"Choppiness Index calculation error: {e}")
            indicators['CHOP'] = np.nan

        # RSI with error handling
        try:
            rsi_values = ta.rsi(data['Close'], length=14)
            if rsi_values is not None and not rsi_values.empty:
                indicators = assign_float_column(indicators, 'RSI_14', rsi_values)
                print("✅ RSI_14 calculated successfully")
            else:
                indicators['RSI_14'] = np.nan
        except Exception as e:
            print(f"RSI calculation error: {e}")
            indicators['RSI_14'] = np.nan

        # MACD with error handling
        try:
            macd = ta.macd(data['Close'], fast=12, slow=26, signal=9)
            if macd is not None and not macd.empty:
                m_col = _find_col(macd, 'MACD_')
                ms_col = _find_col(macd, 'MACDs_')
                mh_col = _find_col(macd, 'MACDh_')
                if m_col and ms_col and mh_col:
                    indicators = assign_float_column(indicators, 'MACD', macd[m_col])
                    indicators = assign_float_column(indicators, 'MACDs', macd[ms_col])
                    indicators = assign_float_column(indicators, 'MACDh', macd[mh_col])
                else:
                    indicators['MACD'] = np.nan
                    indicators['MACDs'] = np.nan
                    indicators['MACDh'] = np.nan
            else:
                indicators['MACD'] = np.nan
                indicators['MACDs'] = np.nan
                indicators['MACDh'] = np.nan
        except Exception as e:
            print(f"MACD calculation error: {e}")
            indicators['MACD'] = np.nan
            indicators['MACDs'] = np.nan
            indicators['MACDh'] = np.nan

        # Aroon with error handling
        try:
            aroon = ta.aroon(data['High'], data['Low'], length=25)
            if aroon is not None and not aroon.empty:
                indicators = assign_float_column(indicators, 'AROONU_25', aroon['AROONU_25'])
                indicators = assign_float_column(indicators, 'AROOND_25', aroon['AROOND_25'])
            else:
                indicators['AROONU_25'] = np.nan
                indicators['AROOND_25'] = np.nan
        except Exception as e:
            print(f"Aroon calculation error: {e}")
            indicators['AROONU_25'] = np.nan
            indicators['AROOND_25'] = np.nan

        # MFI with error handling
        try:
            volume_float = data['Volume'].astype('float64')
            mfi_result = ta.mfi(data['High'], data['Low'], data['Close'], volume_float, length=14)
            if mfi_result is not None and not mfi_result.empty:
                indicators = assign_float_column(indicators, 'MFI', mfi_result)
            else:
                indicators['MFI'] = np.nan
        except Exception as e:
            print(f"MFI calculation error: {e}")
            indicators['MFI'] = np.nan

        # Bollinger Bands with error handling
        try:
            bb = ta.bbands(data['Close'], length=20, std=2)
            if bb is not None and not bb.empty:
                indicators = assign_float_column(indicators, 'BBL', bb[[c for c in bb.columns if c.startswith('BBL_')][0]])
                indicators = assign_float_column(indicators, 'BBM', bb[[c for c in bb.columns if c.startswith('BBM_')][0]])
                indicators = assign_float_column(indicators, 'BBU', bb[[c for c in bb.columns if c.startswith('BBU_')][0]])
            else:
                indicators['BBL'] = np.nan
                indicators['BBM'] = np.nan
                indicators['BBU'] = np.nan
        except Exception as e:
            print(f"Bollinger Bands calculation error: {e}")
            indicators['BBL'] = np.nan
            indicators['BBM'] = np.nan
            indicators['BBU'] = np.nan

        # Stochastic with error handling
        try:
            stoch = ta.stoch(data['High'], data['Low'], data['Close'], k=14, d=3)
            if stoch is not None and not stoch.empty:
                k_col = _find_col(stoch, 'STOCHk_')
                d_col = _find_col(stoch, 'STOCHd_')
                if k_col and d_col:
                    indicators = assign_float_column(indicators, 'STOCHK', stoch[k_col])
                    indicators = assign_float_column(indicators, 'STOCHD', stoch[d_col])
                else:
                    indicators['STOCHK'] = np.nan
                    indicators['STOCHD'] = np.nan
            else:
                indicators['STOCHK'] = np.nan
                indicators['STOCHD'] = np.nan
        except Exception as e:
            print(f"Stochastic calculation error: {e}")
            indicators['STOCHK'] = np.nan
            indicators['STOCHD'] = np.nan

        # EMA with error handling
        try:
            ema_short = ta.ema(data['Close'], length=12)
            ema_long = ta.ema(data['Close'], length=26)
            if ema_short is not None and not ema_short.empty:
                indicators = assign_float_column(indicators, 'EMA_short', ema_short)
            else:
                indicators['EMA_short'] = np.nan
            if ema_long is not None and not ema_long.empty:
                indicators = assign_float_column(indicators, 'EMA_long', ema_long)
            else:
                indicators['EMA_long'] = np.nan
        except Exception as e:
            print(f"EMA calculation error: {e}")
            indicators['EMA_short'] = np.nan
            indicators['EMA_long'] = np.nan

        # Ichimoku with error handling
        # Pass RangeIndex copies to avoid pandas_ta's deprecated Timedelta(..., unit="d")
        # branch on DatetimeIndex; values are identical and index is restored immediately.
        try:
            ichimoku = ta.ichimoku(
                data['High'].reset_index(drop=True),
                data['Low'].reset_index(drop=True),
                data['Close'].reset_index(drop=True),
            )
            if ichimoku is not None and len(ichimoku) > 0 and not ichimoku[0].empty:
                ich_df = ichimoku[0].copy()
                ich_df.index = data.index
                conv_col = _find_col(ich_df, 'ITS_')
                base_col = _find_col(ich_df, 'IKS_')
                spana_col = _find_col(ich_df, 'ISA_')
                spanb_col = _find_col(ich_df, 'ISB_')
                if conv_col and base_col and spana_col and spanb_col:
                    indicators = assign_float_column(indicators, 'ICHIMOKU_CONV', ich_df[conv_col])
                    indicators = assign_float_column(indicators, 'ICHIMOKU_BASE', ich_df[base_col])
                    indicators = assign_float_column(indicators, 'ICHIMOKU_SPANA', ich_df[spana_col])
                    indicators = assign_float_column(indicators, 'ICHIMOKU_SPANB', ich_df[spanb_col])
                    indicators = assign_float_column(indicators, 'ICHIMOKU_CHIKOU', data['Close'].shift(-26))
                else:
                    indicators['ICHIMOKU_CONV'] = np.nan
                    indicators['ICHIMOKU_BASE'] = np.nan
                    indicators['ICHIMOKU_SPANA'] = np.nan
                    indicators['ICHIMOKU_SPANB'] = np.nan
                    indicators['ICHIMOKU_CHIKOU'] = np.nan
            else:
                indicators['ICHIMOKU_CONV'] = np.nan
                indicators['ICHIMOKU_BASE'] = np.nan
                indicators['ICHIMOKU_SPANA'] = np.nan
                indicators['ICHIMOKU_SPANB'] = np.nan
                indicators['ICHIMOKU_CHIKOU'] = np.nan
        except Exception as e:
            print(f"Ichimoku calculation error: {e}")
            indicators['ICHIMOKU_CONV'] = np.nan
            indicators['ICHIMOKU_BASE'] = np.nan
            indicators['ICHIMOKU_SPANA'] = np.nan
            indicators['ICHIMOKU_SPANB'] = np.nan
            indicators['ICHIMOKU_CHIKOU'] = np.nan

        # Moving Averages
        try:
            indicators['SMA_50'] = data['Close'].rolling(50).mean()
            indicators['SMA_200'] = data['Close'].rolling(200).mean()
        except Exception as e:
            print(f"SMA calculation error: {e}")
            indicators['SMA_50'] = np.nan
            indicators['SMA_200'] = np.nan

        # ATR with error handling
        try:
            atr_result = ta.atr(data['High'], data['Low'], data['Close'], length=14)
            if atr_result is not None and not atr_result.empty:
                indicators = assign_float_column(indicators, 'ATR', atr_result)
            else:
                indicators['ATR'] = np.nan
        except Exception as e:
            print(f"ATR calculation error: {e}")
            indicators['ATR'] = np.nan

        return indicators

    except Exception as e:
        print(f"Critical error in calculate_all_indicators: {e}")
        # Return empty DataFrame with expected columns
        empty_indicators = pd.DataFrame(index=data.index)
        if 'Close' in data.columns:
            empty_indicators['Close'] = data['Close']
        expected_columns = [
            'RSI_14', 'MACD', 'MACDs', 'MACDh', 'AROONU_25', 'AROOND_25', 'MFI',
            'BBL', 'BBM', 'BBU', 'STOCHK', 'STOCHD', 'EMA_short', 'EMA_long',
            'ICHIMOKU_CONV', 'ICHIMOKU_BASE', 'ICHIMOKU_SPANA', 'ICHIMOKU_SPANB',
            'ICHIMOKU_CHIKOU', 'SMA_50', 'SMA_200', 'ATR', 'CHOP'
        ]
        for col in expected_columns:
            empty_indicators[col] = np.nan
        return empty_indicators


def calculate_fibonacci_levels(data, lookback=60):
    """
    Calculate Fibonacci retracement levels from recent high/low.

    Args:
        data (pd.DataFrame): OHLCV data
        lookback (int): Number of periods to look back for high/low

    Returns:
        tuple: (fib_levels_dict, max_price, min_price)
    """
    recent = data.tail(lookback)
    high = recent['High'].max()
    low = recent['Low'].min()
    diff = high - low

    levels = {
        '0%': high,
        '23.6%': high - 0.236 * diff,
        '38.2%': high - 0.382 * diff,
        '50%': high - 0.5 * diff,
        '61.8%': high - 0.618 * diff,
        '78.6%': high - 0.786 * diff,
        '100%': low
    }

    return levels, high, low


def get_fibonacci_table_row(data, lookback=60):
    """
    Returns a dictionary representing Fibonacci retracement levels for display in a table row.

    Args:
        data (pd.DataFrame): OHLCV data
        lookback (int): Number of periods to look back

    Returns:
        dict: Fibonacci levels formatted for table display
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


def create_fibonacci_chart(data, lookback=60):
    """
    Create a Plotly chart with Fibonacci retracement levels and price.

    Args:
        data (pd.DataFrame): OHLCV data
        lookback (int): Number of periods to look back

    Returns:
        plotly.graph_objects.Figure: Fibonacci chart
    """
    fib_levels, max_price, min_price = calculate_fibonacci_levels(data, lookback)

    fig = go.Figure()

    # Plot closing price
    fig.add_trace(go.Scatter(
        x=data.index,
        y=data['Close'],
        name='Close',
        line=dict(color='white', width=2)
    ))

    # Add horizontal Fibonacci lines
    for level, price in fib_levels.items():
        fig.add_hline(
            y=price,
            line_dash='dot',
            line_color='gold',
            opacity=0.7,
            annotation_text=f"{level}: {price:.2f}",
            annotation_position="right"
        )

    fig.update_layout(
        title='Fibonacci Retracement Levels',
        yaxis_title='Price',
        template='plotly_dark',
        height=400,
        margin=dict(l=40, r=40, t=40, b=40),
        showlegend=False
    )

    return fig


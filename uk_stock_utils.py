# uk_stock_utils.py

import yfinance as yf
import pandas as pd
import numpy as np


def is_uk_stock(symbol):
    """Check if a stock symbol is from UK exchange"""
    if not isinstance(symbol, str):
        return False
    return symbol.upper().endswith('.L')


def convert_uk_price(price_in_pence):
    """Convert UK price from pence to pounds"""
    if price_in_pence is None or pd.isna(price_in_pence):
        return None
    return float(price_in_pence) / 100.0


def format_uk_price(price_in_pounds):
    """Format UK price with pound symbol"""
    if price_in_pounds is None or pd.isna(price_in_pounds):
        return "N/A"
    return f"£{price_in_pounds:.4f}"


def get_uk_company_info(symbol):
    """UK-specific company info fetcher"""
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info

        # Convert all price fields from pence to pounds
        price_fields = [
            'currentPrice', 'previousClose', 'open', 'dayHigh', 'dayLow',
            'fiftyTwoWeekHigh', 'fiftyTwoWeekLow', 'bid', 'ask'
        ]

        uk_info = info.copy()
        for field in price_fields:
            if field in uk_info and uk_info[field] is not None:
                uk_info[field] = convert_uk_price(uk_info[field])

        # Add UK-specific formatting
        uk_info['currency'] = 'GBP'
        uk_info['exchange_suffix'] = '.L'
        uk_info['_prices_in_gbp'] = True

        return uk_info
    except Exception as e:
        print(f"Error fetching UK company info for {symbol}: {e}")
        return None


def calculate_uk_price_change(data):
    """UK-specific price change calculation"""
    if data.empty or len(data) < 2:
        return 0.0, 0.0, False

    # Convert prices from pence to pounds
    current_price_pounds = convert_uk_price(data['Close'].iloc[-1])
    previous_close_pounds = convert_uk_price(data['Close'].iloc[-2])

    if current_price_pounds is None or previous_close_pounds is None:
        return 0.0, 0.0, False

    if previous_close_pounds == 0:
        change_percent = 0.0
    else:
        change_percent = ((current_price_pounds - previous_close_pounds) / previous_close_pounds) * 100

    return round(current_price_pounds, 4), round(change_percent, 2), True


def format_uk_financial_value(value, value_type='currency'):
    """UK-specific financial value formatting"""
    if value is None or pd.isna(value) or value == 0:
        return "£0"

    try:
        # Convert from pence to pounds if it's a price
        if value_type == 'currency':
            value_pounds = convert_uk_price(value) if value > 100 else value  # Assume already in pounds if < 100

            if abs(value_pounds) >= 1_000_000_000:
                return f"£{value_pounds / 1_000_000_000:.1f}B"
            elif abs(value_pounds) >= 1_000_000:
                return f"£{value_pounds / 1_000_000:.1f}M"
            elif abs(value_pounds) >= 1_000:
                return f"£{value_pounds / 1_000:.1f}K"
            else:
                return f"£{value_pounds:.4f}"
        elif value_type == 'percentage':
            return f"{value:.1f}%"
        else:
            return f"£{value:.2f}"
    except (ValueError, TypeError):
        return "N/A"


def create_uk_stats_card_grid(info, data):
    """UK-specific stats card grid with proper pound formatting"""

    def safe_stat(d, key):
        val = d.get(key)
        if val is None or val == "" or (
                isinstance(val, (int, float)) and (val == 0 or (isinstance(val, float) and np.isnan(val)))):
            return "N/A"
        return val

    def format_uk_value(value, value_type='number'):
        if value in [None, "N/A"]:
            return "N/A"

        try:
            if value_type == 'market_cap':
                # Market cap is usually already in correct currency
                value = float(value)
                if value >= 1_000_000_000:
                    return f"£{value / 1_000_000_000:.2f}B"
                elif value >= 1_000_000:
                    return f"£{value / 1_000_000:.2f}M"
                else:
                    return f"£{int(value):,}"
            elif value_type == 'price':
                # Convert from pence to pounds
                pounds_value = convert_uk_price(float(value)) if float(value) > 50 else float(value)
                return f"£{pounds_value:.4f}"
            else:
                return f"{int(round(float(value))):,}"
        except Exception:
            return "N/A"

    # Extract data safely and convert prices
    market_cap = safe_stat(info, 'marketCap')
    day_volume = safe_stat(info, 'volume')
    avg_volume = safe_stat(info, 'averageVolume')
    week_52_high = safe_stat(info, 'fiftyTwoWeekHigh')
    week_52_low = safe_stat(info, 'fiftyTwoWeekLow')
    day_high = safe_stat(info, 'dayHigh')
    day_low = safe_stat(info, 'dayLow')

    stats = [
        {"title": "52 Week High", "value": format_uk_value(week_52_high, "price")},
        {"title": "Market Cap", "value": format_uk_value(market_cap, "market_cap")},
        {"title": "Day High", "value": format_uk_value(day_high, "price")},
        {"title": "Day Low", "value": format_uk_value(day_low, "price")},
        {"title": "Volume", "value": [
            f"{format_uk_value(day_volume)}",
            f"(Avg: {format_uk_value(avg_volume)})" if avg_volume != "N/A" else ""
        ]},
        {"title": "52 Week Low", "value": format_uk_value(week_52_low, "price")},
    ]

    return stats


def validate_uk_stock_data(info, symbol):
    """
    Validate and correct UK stock data inconsistencies
    """
    if not is_uk_stock(symbol):
        return info

    info_corrected = info.copy()
    current_price = info_corrected.get('currentPrice') or info_corrected.get('previousClose') or 0
    market_cap = info_corrected.get('marketCap') or 0
    shares = info_corrected.get('sharesOutstanding') or 0

    print(f"🔍 Validating UK stock data for {symbol}")
    print(f"   Price: {current_price}, Market Cap: {market_cap}, Shares: {shares}")

    # Check if data is consistent
    if current_price > 0 and market_cap > 0 and shares > 0:
        implied_price_from_mcap = market_cap / shares
        price_ratio = implied_price_from_mcap / current_price if current_price > 0 else 0

        print(f"   Implied price from MC/Shares: {implied_price_from_mcap:.4f}")
        print(f"   Price ratio: {price_ratio:.2f}")

        # If ratio is around 100, likely pence/pounds mismatch
        if 90 < price_ratio < 110:
            print("⚠️ Detected pence/pounds mismatch - converting market cap")
            info_corrected['marketCap'] = market_cap / 100
        elif 0.009 < price_ratio < 0.011:  # Price in pence while marketCap is in pounds
            print("⚠️ Detected pence/pounds mismatch - converting price fields from pence to pounds")
            price_fields = ['currentPrice', 'previousClose', 'dayHigh', 'dayLow',
                            'fiftyTwoWeekHigh', 'fiftyTwoWeekLow']
            for field in price_fields:
                if field in info_corrected and info_corrected[field] is not None:
                    info_corrected[field] = info_corrected[field] / 100.0

    return info_corrected

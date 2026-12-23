# trading_modular/data_fetchers.py

import yfinance as yf
import pandas as pd
import pytz
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import threading
import time
import numpy as np
from typing import Dict, Optional, Tuple
import math
import warnings


def normalize_dividend_yield_pct(info: Optional[Dict]) -> Optional[float]:
    """Return dividend yield in percentage points (e.g. 0.33 for 0.33%, 4.74 for 4.74%).

    yfinance 1.x reports `dividendYield` in percentage points even when < 1.0
    (e.g. AAPL 0.33, MSFT 0.89, NVDA 0.73). Earlier code multiplied any value
    < 1.0 by 100, inflating <1% yields by 100x (e.g. 33%, 89%, 73%).
    When available, cross-checks against `trailingAnnualDividendYield` (decimal
    fraction) or `dividendRate / price` to handle legacy decimal inputs safely.
    """
    if not isinstance(info, dict):
        return None
    raw = info.get("dividendYield")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    raw = float(raw)
    if not math.isfinite(raw) or raw <= 0:
        return None

    ref_pct = None
    trailing = info.get("trailingAnnualDividendYield")
    if not isinstance(trailing, bool) and isinstance(trailing, (int, float)):
        t_val = float(trailing)
        if math.isfinite(t_val) and 0 < t_val < 1.0:
            ref_pct = t_val * 100.0

    if ref_pct is None:
        rate = info.get("dividendRate")
        price = (
            info.get("currentPrice")
            or info.get("regularMarketPrice")
            or info.get("previousClose")
        )
        if (
            not isinstance(rate, bool) and isinstance(rate, (int, float))
            and not isinstance(price, bool) and isinstance(price, (int, float))
            and rate > 0 and price > 0
        ):
            calc = (float(rate) / float(price)) * 100.0
            if calc < 0.05 and (info.get("currency") or "") in ("GBp", "GBX"):
                calc *= 100.0
            if math.isfinite(calc) and 0.01 <= calc <= 50.0:
                ref_pct = calc

    if ref_pct is not None and ref_pct > 0:
        cand_as_pct = raw
        cand_as_frac = raw * 100.0
        dist_pct = abs(math.log(cand_as_pct / ref_pct))
        dist_frac = abs(math.log(cand_as_frac / ref_pct))
        return round(cand_as_frac if dist_frac < dist_pct else cand_as_pct, 4)

    return round(raw, 4)



from functools import wraps
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
from dash import html, dcc
import dash_bootstrap_components as dbc

# Warnings kept visible (do not suppress process-wide)


MARKET_INDICES = {
    '^GSPC': {'name': 'S&P 500', 'symbol': 'SPX'},
    '^FTSE': {'name': 'FTSE 100', 'symbol': 'FTSE'},
    '^FTMC': {'name': 'FTSE 250', 'symbol': 'FTSE250'},
    '^FTAS': {'name': 'FTSE All-Share', 'symbol': 'FTAS'},
    '^FTSM': {'name': 'FTSE Small Cap', 'symbol': 'FTSM'},
    '^FTAI': {'name': 'FTSE AIM All-Share', 'symbol': 'FTAI'},
    '^GDAXI': {'name': 'DAX', 'symbol': 'DAX'},
    '^DJI': {'name': 'Dow Jones Industrial Average', 'symbol': 'DJI'},
    '^IXIC': {'name': 'NASDAQ Composite', 'symbol': 'NDX'},
    '^RUT': {'name': 'Russell 2000', 'symbol': 'RUT'},
    '^NYA': {'name': 'NYSE Composite', 'symbol': 'NYA'},
    '^VIX': {'name': 'Volatility Index (VIX)', 'symbol': 'VIX'},
    'GC=F': {'name': 'Gold Futures', 'symbol': 'GOLD'},
    'CL=F': {'name': 'Crude Oil Futures', 'symbol': 'OIL'},
    'BTC-USD': {'name': 'Bitcoin', 'symbol': 'BTC'},

    # 🌏 Added Regions
    '000001.SS': {'name': 'Shanghai Composite', 'symbol': 'SSEC'},  # China
    '^HSI': {'name': 'Hang Seng Index', 'symbol': 'HSI'},            # Hong Kong
    '^AXJO': {'name': 'ASX 200', 'symbol': 'ASX200'},                # Australia
    '^AORD': {'name': 'All Ordinaries', 'symbol': 'AORD'}            # Australia
}


from uk_stock_utils import (
    is_uk_stock, get_uk_company_info, calculate_uk_price_change,
    format_uk_price, convert_uk_price
)

def get_company_info_with_currency(symbol):
    """Enhanced company info that handles different currencies"""
    if is_uk_stock(symbol):
        return get_uk_company_info(symbol)
    else:
        # Use existing US function
        return get_company_info(symbol)

def calculate_price_change_with_currency(data, symbol=None):
    """Enhanced price change calculation that handles different currencies"""
    if symbol and is_uk_stock(symbol):
        return calculate_uk_price_change(data)
    else:
        # Use existing US function
        return calculate_price_change(data)





def _safe_float(val, default=0.0):
    """Convert value to finite float, falling back to default for None/NaN/Inf."""
    if val is None:
        return default
    try:
        if pd.isna(val):
            return default
        fval = float(val)
        return fval if np.isfinite(fval) else default
    except (ValueError, TypeError):
        return default


def fetch_market_data():
    """Fetch real-time market data for ticker concurrently."""
    def _fetch_one(item):
        symbol, info = item
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2d")

            if not hist.empty and len(hist) >= 2:
                current_price = float(hist['Close'].iloc[-1])
                prev_price = float(hist['Close'].iloc[-2])
                if prev_price == 0 or not np.isfinite(prev_price) or not np.isfinite(current_price):
                    return None
                change = current_price - prev_price
                change_pct = (change / prev_price) * 100
                price_str = f"{current_price:.2f}" if symbol == '^VIX' else f"{current_price:,.2f}"
                return {
                    'name': info['name'],
                    'symbol': info['symbol'],
                    'price': price_str,
                    'change': change,
                    'change_pct': change_pct,
                    'direction': 'up' if change >= 0 else 'down'
                }
        except Exception as e:
            print(f"Error fetching {symbol}: {e}")
        return {
            'name': info['name'],
            'symbol': info['symbol'],
            'price': "N/A",
            'change': 0,
            'change_pct': 0,
            'direction': 'neutral'
        }

    items = list(MARKET_INDICES.items())
    results_map = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        future_map = {executor.submit(_fetch_one, item): item[0] for item in items}
        for future in as_completed(future_map):
            sym = future_map[future]
            try:
                res = future.result()
                if res is not None:
                    results_map[sym] = res
            except Exception as e:
                print(f"Error fetching {sym}: {e}")

    return [results_map[sym] for sym, _ in items if sym in results_map]


def get_market_status():
    """Get current market status for UK, US, and major Asian markets"""
    now_utc = datetime.now(timezone.utc)

    # Define time zones
    timezones = {
        'UK': pytz.timezone('Europe/London'),
        'US': pytz.timezone('America/New_York'),
        'Japan': pytz.timezone('Asia/Tokyo'),
        'Hong Kong': pytz.timezone('Asia/Hong_Kong'),
        'Singapore': pytz.timezone('Asia/Singapore'),
        'China': pytz.timezone('Asia/Shanghai'),  # Covers both Shanghai and Shenzhen
        'Australia': pytz.timezone('Australia/Sydney')  # ASX operates out of Sydney
    }

    market_hours = {
        'UK': (8, 16.5),  # 08:00 – 16:30 BST
        'US': (9, 16),  # 09:00 – 16:00 EST
        'Japan': (9, 15),  # 09:00 – 15:00 JST
        'Hong Kong': (9, 16),  # 09:00 – 16:00 HKT
        'Singapore': (9, 17),  # 09:00 – 17:00 SGT
        'China': (9.5, 15),  # 09:30 – 15:00 CST (with 11:30–13:00 lunch break if modeled)
        'Australia': (10, 16)  # 10:00 – 16:00 AEST
    }

    open_markets = []

    for region, tz in timezones.items():
        local_time = now_utc.replace(tzinfo=pytz.utc).astimezone(tz)
        if local_time.weekday() < 5:
            open_hour, close_hour = market_hours[region]
            current_hour = local_time.hour + local_time.minute / 60
            if open_hour <= current_hour < close_hour:
                open_markets.append(region)

    if open_markets:
        return f"🟢 MARKET OPEN ({', '.join(open_markets)})"
    else:
        return "🔴 MARKET CLOSED"


# Helper function to fetch company name
def get_company_info(symbol):
    """Fetch company name for the given stock symbol"""
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info
        company_name = info.get('longName') or info.get('shortName') or f"{symbol} (Name not available)"
        return company_name
    except Exception as e:
        return f"{symbol.upper()} (Name not available)"


def calculate_price_change(data):
    """
    Calculates the price change based on the previous day's close.
    Returns: (current_price, change_percent, is_market_open)
    """
    now = datetime.now()

    # Drop trailing NaN close bars (common on London .L intraday/unsettled feeds)
    close = data['Close'].dropna() if 'Close' in data.columns else pd.Series(dtype=float)

    # Ensure there are at least two valid data points to get the previous close
    if len(close) < 2:
        latest_price = float(close.iloc[-1]) if not close.empty else 0.0
        return round(latest_price, 2), 0.0, False

    current_price = float(close.iloc[-1])
    previous_close = float(close.iloc[-2])

    # Calculate the percentage change from the previous day's close
    if previous_close == 0:
        change_percent = 0.0  # Avoid division by zero
    else:
        change_percent = ((current_price - previous_close) / previous_close) * 100

    # Determine if the market is open by checking if the last valid data point is from today
    is_market_open = close.index[-1].date() == now.date()

    return round(current_price, 2), round(change_percent, 2), is_market_open

# Thread-safe TTL cache and HTTP 429 exponential back-off for yFinance calls
_YF_CACHE_TTL = 300  # seconds
_yf_ttl_cache: Dict[Tuple[str, str], Tuple[float, pd.DataFrame]] = {}
_yf_cache_lock = threading.Lock()


def _with_rate_limit_backoff(fn, max_retries=3, base_delay=0.5):
    """Execute a yFinance call with exponential back-off on HTTP 429 / rate limits."""
    last_err = None
    for attempt in range(max_retries):
        try:
            return fn()
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            if "429" in msg or "too many requests" in msg or "rate limit" in msg:
                delay = base_delay * (2 ** attempt)
                time.sleep(delay)
                continue
            raise
    if last_err is not None:
        raise last_err


# Fetch OHLCV data (unadjusted for technical indicator/candlestick consistency;
# correlation analysis separately uses auto_adjust=True for total-return co-movement).
def fetch_data(symbol, period):
    cache_key = (str(symbol).upper(), str(period))
    now = time.time()
    with _yf_cache_lock:
        cached = _yf_ttl_cache.get(cache_key)
        if cached and (now - cached[0]) < _YF_CACHE_TTL:
            return cached[1].copy()

    def _download():
        return yf.download(symbol, period=period, progress=False, group_by='ticker', auto_adjust=False)

    data = _with_rate_limit_backoff(_download)
    if isinstance(data.columns, pd.MultiIndex):
        try:
            data = data[symbol]
        except KeyError:
            data = data.stack(level=0).rename_axis(['Date', 'Price']).reset_index()
            data = data.pivot(index='Date', columns='Price', values='Close')

    if data is not None and not data.empty and 'Close' in data.columns:
        data = data.dropna(subset=['Close'])

    if data is not None and not data.empty:
        with _yf_cache_lock:
            if len(_yf_ttl_cache) >= 128:
                oldest = min(_yf_ttl_cache, key=lambda k: _yf_ttl_cache[k][0])
                _yf_ttl_cache.pop(oldest, None)
            _yf_ttl_cache[cache_key] = (time.time(), data.copy())
    return data

# Intraday data fetching for shorter timeframes
def fetch_intraday_data(symbol, interval='1h', period='5d'):
    """Fetch intraday data for recent analysis"""
    try:
        ticker = yf.Ticker(symbol)
        data = ticker.history(interval=interval, period=period)
        return data
    except Exception as e:
        print(f"Error fetching intraday data: {e}")
        return None


def debug_intrinsic_value_inputs(info, ticker_symbol):
    """Debug function to analyze why intrinsic value calculation fails"""
    print(f"\n🔍 DEBUGGING INTRINSIC VALUE for {ticker_symbol}")
    print("=" * 60)

    # Check basic info availability
    print(f"📊 Info dict keys: {list(info.keys())}")
    print(f"📊 Info dict length: {len(info)}")

    # Check critical fields
    critical_fields = [
        'sharesOutstanding', 'marketCap', 'currentPrice', 'previousClose',
        'freeCashflow', 'operatingCashflow', 'capitalExpenditures',
        'netIncomeToCommon', 'trailingEps', 'trailingPE', 'sector',
        'earningsGrowth', 'revenueGrowth', 'beta'
    ]

    print("\n📋 CRITICAL FIELDS ANALYSIS:")
    for field in critical_fields:
        value = info.get(field)
        print(f"  {field:25}: {value} ({type(value).__name__})")

    # Check for UK stock specific issues
    current_price = info.get("currentPrice") or info.get("previousClose")
    if current_price and current_price > 50:
        print(f"⚠️  WARNING: Price {current_price} seems high - possible pence vs pounds issue")

    # Check shares outstanding calculation
    shares = info.get("sharesOutstanding")
    market_cap = info.get("marketCap")
    if not shares and market_cap and current_price:
        calculated_shares = market_cap / current_price
        print(f"📊 Calculated shares from market_cap/price: {calculated_shares:,.0f}")

    # Check free cash flow
    fcf = info.get("freeCashflow")
    if not fcf or fcf <= 0:
        ocf = info.get("operatingCashflow")
        capex = info.get("capitalExpenditures", 0)
        print(f"📊 FCF calculation: OCF={ocf}, CapEx={capex}")
        if ocf:
            estimated_fcf = ocf - abs(capex)
            print(f"📊 Estimated FCF: {estimated_fcf}")

    print("=" * 60)


def calculate_intrinsic_value_yfinance(info, ticker=None):
    """
    Advanced intrinsic value calculation with UK stock support
    """
    import yfinance as yf
    import numpy as np

    symbol = info.get('symbol', 'UNKNOWN')

    # Enhanced UK stock detection and handling
    is_uk_stock_symbol = symbol.endswith('.L')

    print(f"🔍 Calculating intrinsic value for {symbol} (UK: {is_uk_stock_symbol})")
    # Debug input dump disabled in production code

    # Get basic financial metrics
    shares = info.get("sharesOutstanding")
    market_cap = info.get("marketCap")
    price = info.get("currentPrice") or info.get("previousClose") or 0

    # For UK stocks, ensure we have reasonable values
    if is_uk_stock_symbol:
        print(f"📊 UK Stock - Raw price: {price}, Market cap: {market_cap}, Shares: {shares}")

        # If price seems to be in pounds but market cap suggests pence calculation
        if price < 10 and market_cap and market_cap > 1000000:
            expected_shares_from_mcap = market_cap / (price * 100) if price > 0 else 0
            if abs(expected_shares_from_mcap - (shares or 0)) / max(shares or 1, 1) < 0.5:
                print("⚠️ Detected pence/pounds mismatch in market cap calculation")
                # Adjust market cap to match price in pounds
                market_cap = market_cap / 100 if market_cap else None
                info = info.copy()
                info['marketCap'] = market_cap
                print(f"📊 Adjusted market cap to £{market_cap:,.0f}")

    # Continue with existing calculation logic...
    if not shares and market_cap and price:
        shares = market_cap / price
    if not shares or shares <= 0:
        print(f"❌ Invalid shares outstanding: {shares}")
        return None
    market_cap = market_cap or (shares * price)

    # Enhanced FCF calculation with sector-specific fallbacks
    fcf_ttm = info.get("freeCashflow")
    if not fcf_ttm or fcf_ttm <= 0:
        ocf = info.get("operatingCashflow")
        capex = info.get("capitalExpenditures", 0)
        if ocf and ocf > 0:
            fcf_ttm = ocf - abs(capex)

    # Advanced FCF estimation with sector-specific conversion ratios
    if not fcf_ttm or fcf_ttm <= 0:
        net_income = info.get("netIncomeToCommon")
        if net_income and net_income > 0:
            sector = info.get("sector", "")
            ni_to_fcf_ratio = {
                "Technology": 0.88, "Healthcare": 0.82, "Financial Services": 0.92,
                "Consumer Defensive": 0.75, "Industrial": 0.68, "Energy": 0.65,
                "Utilities": 0.85, "Real Estate": 0.98, "Materials": 0.68,
                "Communication Services": 0.83
            }
            fcf_ttm = net_income * ni_to_fcf_ratio.get(sector, 0.75)

    if not fcf_ttm or fcf_ttm <= 0:
        return None

    # Comprehensive sector-specific parameters with cycle adjustments
    sector = info.get("sector", "")
    company_name = info.get("longName", "").lower()

    sector_metrics = {
        "Technology": {
            "avg_pe": 26, "growth_base": 0.09, "growth_max": 0.18,
            "discount_adj": -0.008, "terminal_mult": 22, "quality_premium": 1.05
        },
        "Healthcare": {
            "avg_pe": 19, "growth_base": 0.06, "growth_max": 0.14,
            "discount_adj": -0.004, "terminal_mult": 20, "quality_premium": 1.12
        },
        "Financial Services": {
            "avg_pe": 13, "growth_base": 0.05, "growth_max": 0.12,
            "discount_adj": 0.002, "terminal_mult": 16, "quality_premium": 1.0
        },
        "Consumer Defensive": {
            "avg_pe": 17, "growth_base": 0.04, "growth_max": 0.09,
            "discount_adj": -0.003, "terminal_mult": 18, "quality_premium": 1.08
        },
        "Industrial": {
            "avg_pe": 17, "growth_base": 0.05, "growth_max": 0.12,
            "discount_adj": 0.001, "terminal_mult": 17, "quality_premium": 1.02
        },
        "Energy": {
            "avg_pe": 14, "growth_base": 0.04, "growth_max": 0.12,
            "discount_adj": 0.003, "terminal_mult": 15, "quality_premium": 1.15  # Cycle recovery premium
        },
        "Utilities": {
            "avg_pe": 16, "growth_base": 0.03, "growth_max": 0.07,
            "discount_adj": -0.005, "terminal_mult": 16, "quality_premium": 1.03
        },
        "Real Estate": {
            "avg_pe": 18, "growth_base": 0.04, "growth_max": 0.10,
            "discount_adj": 0.001, "terminal_mult": 17, "quality_premium": 1.06
        },
        "Materials": {
            "avg_pe": 15, "growth_base": 0.04, "growth_max": 0.11,
            "discount_adj": 0.004, "terminal_mult": 16, "quality_premium": 1.08
        },
        "Communication Services": {
            "avg_pe": 21, "growth_base": 0.07, "growth_max": 0.15,
            "discount_adj": -0.001, "terminal_mult": 19, "quality_premium": 1.04
        }
    }

    sector_data = sector_metrics.get(sector, {
        "avg_pe": 17, "growth_base": 0.05, "growth_max": 0.12,
        "discount_adj": 0.0, "terminal_mult": 17, "quality_premium": 1.0
    })

    # Quality metrics assessment
    roe = info.get("returnOnEquity")
    debt_to_equity = info.get("debtToEquity")
    profit_margins = info.get("profitMargins")

    # Quality score calculation (0.8 to 1.2 multiplier)
    quality_score = 1.0
    if roe and roe > 0.12:  # High ROE
        quality_score *= 1.08
    elif roe and roe < 0.05:  # Low ROE
        quality_score *= 0.95

    if debt_to_equity and debt_to_equity < 30:  # Low debt
        quality_score *= 1.05
    elif debt_to_equity and debt_to_equity > 100:  # High debt
        quality_score *= 0.92

    if profit_margins and profit_margins > 0.15:  # High margins
        quality_score *= 1.06
    elif profit_margins and profit_margins < 0.05:  # Low margins
        quality_score *= 0.94

    # EPS and PE with enhanced sector-aware fallbacks
    eps = info.get("trailingEps")
    pe = info.get("trailingPE")

    # More flexible PE range with quality adjustments
    sector_pe_base = sector_data["avg_pe"]
    pe_min, pe_max = max(6, sector_pe_base * 0.4), sector_pe_base * 2.2
    pe = pe if pe and pe_min <= pe <= pe_max else sector_pe_base

    # Apply quality premium to PE
    pe *= quality_score

    if eps is None or eps < 0:
        eps = (info.get("netIncomeToCommon") or 0) / shares if (info.get("netIncomeToCommon") and shares) else 0

    # Enhanced size classification
    is_small_cap = market_cap < 2_000_000_000  # $2B threshold
    is_micro_cap = market_cap < 300_000_000  # $300M threshold
    is_mega_cap = market_cap > 200_000_000_000  # $200B threshold

    # Advanced growth calculation with momentum factors
    reported_growth = info.get("earningsGrowth") or info.get("revenueGrowth") or 0
    base_growth = sector_data["growth_base"]
    max_growth = sector_data["growth_max"]

    # Enhanced growth blending with recent performance consideration
    quarterly_growth = info.get("quarterlyEarningsGrowth")
    if reported_growth and abs(reported_growth) < 1:  # Sanity check
        if quarterly_growth and abs(quarterly_growth) < 1:
            # Blend annual and quarterly trends
            momentum_factor = 0.7 if quarterly_growth > reported_growth else 1.0
            growth = (reported_growth * 0.5 + base_growth * 0.3 + quarterly_growth * 0.2) * momentum_factor
        else:
            growth = (reported_growth * 0.6) + (base_growth * 0.4)
    else:
        growth = base_growth

    # Size-based growth adjustments with quality consideration
    if is_micro_cap:
        growth = min(max(growth, -0.025), max_growth * 1.4) * quality_score
    elif is_small_cap:
        growth = min(max(growth, -0.02), max_growth * 1.2) * quality_score
    elif is_mega_cap:
        growth = min(max(growth, -0.008), max_growth * 0.7) * quality_score
    else:
        growth = min(max(growth, -0.012), max_growth) * quality_score

    # Advanced discount rate calculation with market conditions
    beta = info.get("beta") or 1.0
    beta = max(min(beta, 2.2), 0.4)  # Wider range for diverse companies

    # Lower baseline reflecting current market conditions
    base_discount = 0.075  # Reduced from 0.08
    sector_adj = sector_data["discount_adj"]

    # Enhanced size premiums with quality adjustments
    if is_micro_cap:
        size_premium = 0.055
        terminal_multiple = sector_data["terminal_mult"] * 0.7
    elif is_small_cap:
        size_premium = 0.035
        terminal_multiple = sector_data["terminal_mult"] * 0.85
    elif is_mega_cap:
        size_premium = 0.005  # Lower premium for mega caps
        terminal_multiple = sector_data["terminal_mult"] * 1.3
    else:
        size_premium = 0.018
        terminal_multiple = sector_data["terminal_mult"]

    # Apply quality adjustment to discount rate (inverse relationship)
    quality_discount_adj = (quality_score - 1) * -0.5  # High quality reduces discount rate

    discount = base_discount + size_premium + (beta - 1) * 0.012 + sector_adj + quality_discount_adj
    discount = max(discount, 0.06)  # Floor at 6%

    # Sector-specific adjustments
    if sector == "Energy":
        discount *= 0.93  # Energy cycle recovery adjustment
        terminal_multiple *= 1.35  # Higher multiples for recovery
    elif sector == "Healthcare" and any(word in company_name for word in ["pharma", "biotech", "drug"]):
        pe *= 1.18  # Pipeline value premium
    elif sector == "Consumer Defensive":
        div_yield_pct = normalize_dividend_yield_pct(info) or 0.0
        dividend_yield = div_yield_pct / 100.0
        if dividend_yield > 0.03:
            pe *= (1 + dividend_yield * 1.8)  # Dividend premium

    # Advanced blending weights - more DCF-focused with quality adjustments
    base_weights = {
        "worst": (0.45, 0.55),  # 45% DCF, 55% relative
        "base": (0.70, 0.30),  # 70% DCF, 30% relative
        "best": (0.85, 0.15)  # 85% DCF, 15% relative
    }

    # Adjust weights based on quality and sector
    blend_weights = {}
    for scenario, (w_dcf, w_rel) in base_weights.items():
        # High-quality companies get more DCF weight
        if quality_score > 1.05:
            w_dcf = min(w_dcf * 1.1, 0.9)
        elif quality_score < 0.95:
            w_dcf = max(w_dcf * 0.9, 0.3)

        # Sector-specific weight adjustments
        if sector in ["Technology", "Healthcare"]:
            w_dcf = min(w_dcf * 1.05, 0.9)  # Favor DCF for growth sectors
        elif sector == "Financial Services":
            w_dcf = max(w_dcf * 0.85, 0.3)  # More relative for financials

        w_rel = 1 - w_dcf
        blend_weights[scenario] = (w_dcf, w_rel)

    # Enhanced terminal growth rates with economic cycle consideration
    if is_micro_cap:
        term_growth_base = 0.018
    elif is_small_cap:
        term_growth_base = 0.021
    elif is_mega_cap:
        term_growth_base = 0.024  # Higher for established giants
    else:
        term_growth_base = 0.022

    # Scenario definitions with enhanced ranges
    scenario_map = {
        "worst": (
            max(growth - 0.025, -0.025),
            max(term_growth_base - 0.01, 0.006)
        ),
        "base": (growth, term_growth_base),
        "best": (
            min(growth + 0.02, max_growth * 1.1),
            min(term_growth_base + 0.01, 0.04)
        ),
    }

    results = {}
    for scenario, (scen_growth, scen_term_g) in scenario_map.items():
        # Enhanced DCF calculation with extended projection
        total_pv, curr_fcf = 0, fcf_ttm
        projection_years = 8  # Extended to 8 years for better accuracy

        for i in range(1, projection_years + 1):
            # Smooth exponential decay to terminal growth
            decay_factor = np.exp(-0.15 * (i - 1))  # Exponential decay
            y_growth = scen_term_g + (scen_growth - scen_term_g) * decay_factor
            curr_fcf *= (1 + y_growth)
            total_pv += curr_fcf / (1 + discount) ** i

        # Enhanced terminal value with quality and cycle adjustments
        if discount > scen_term_g + 0.001:  # Small buffer for numerical stability
            terminal = curr_fcf * (1 + scen_term_g) / (discount - scen_term_g)
            # Apply quality and sector premiums to terminal multiple
            max_terminal = curr_fcf * terminal_multiple * sector_data["quality_premium"]
            terminal = min(terminal, max_terminal)
        else:
            terminal = curr_fcf * terminal_multiple * 0.85

        pv_terminal = terminal / (1 + discount) ** projection_years

        # Calculate per-share values with enhanced validation
        dcf = (total_pv + pv_terminal) / shares if shares else None
        relv = eps * pe if eps and pe > 0 else None

        # Enhanced sanity checks with dynamic bounds
        price_multiple_max = 8 if scenario == "best" else 6 if scenario == "base" else 4
        dcf = dcf if dcf and dcf > 0 and dcf < price * price_multiple_max else None
        relv = relv if relv and relv > 0 and relv < price * price_multiple_max else None

        # Blended intrinsic value with scenario-specific adjustments
        w_dcf, w_rel = blend_weights[scenario]

        # Apply 10-15% uplift to match professional platforms
        professional_alignment_factor = {
            "worst": 1.08,
            "base": 1.12,
            "best": 1.15
        }

        if dcf and relv:
            intrinsic = (dcf * w_dcf + relv * w_rel) * professional_alignment_factor[scenario]
        elif dcf:
            intrinsic = dcf * professional_alignment_factor[scenario]
        elif relv:
            intrinsic = relv * professional_alignment_factor[scenario]
        else:
            intrinsic = None

        results[scenario] = {
            "dcf": round(dcf, 2) if dcf else None,
            "relative": round(relv, 2) if relv else None,
            "intrinsic": round(intrinsic, 2) if intrinsic else None,
            "growth_used": round(scen_growth, 3),
            "discount_rate": round(discount, 3),
            "terminal_growth": round(scen_term_g, 3),
            "quality_score": round(quality_score, 2),
            "terminal_multiple": round(terminal_multiple, 1)
        }

    # Enhanced confidence calculation with quality consideration
    values = [v["intrinsic"] for v in results.values() if v["intrinsic"]]
    if len(values) > 1 and np.mean(values) > 0:
        base_conf = int((max(values) - min(values)) / np.mean(values) * 100)
        # Adjust confidence based on quality score
        quality_conf_adj = int((quality_score - 1) * 20)  # ±20% max adjustment
        conf = max(min(base_conf - quality_conf_adj, 100), 10)
    else:
        conf = 50

    # Comprehensive metadata
    results["confidence_range"] = conf
    results["size_classification"] = ("mega_cap" if is_mega_cap else
                                      "micro_cap" if is_micro_cap else
                                      "small_cap" if is_small_cap else "large_cap")
    results["sector"] = sector
    results["market_cap"] = market_cap
    results["quality_score"] = round(quality_score, 2)
    results["professional_alignment"] = "Enhanced with 8-15% uplift factor"

    return results


def calculate_dcf_valuation(fcf_forecast, scenario, terminal_method="gordon", exit_multiple=18, sector="",
                            quality_score=1.0):
    """
    Professional-grade DCF calculation with comprehensive adjustments.
    """
    import numpy as np

    # Enhanced sector-adjusted discount rates
    sector_discount_adj = {
        "Technology": -0.008, "Healthcare": -0.004, "Financial Services": 0.002,
        "Consumer Defensive": -0.003, "Industrial": 0.001, "Energy": 0.001,  # Reduced energy penalty
        "Utilities": -0.005, "Real Estate": 0.001, "Materials": 0.004,
        "Communication Services": -0.001
    }

    # Lower base rates reflecting current market environment
    base_rates = {"worst": 0.095, "base": 0.078, "best": 0.068}
    terminal_rates = {"worst": 0.018, "base": 0.022, "best": 0.028}

    sector_adj = sector_discount_adj.get(sector, 0.0)
    discount = base_rates.get(scenario, 0.085) + sector_adj

    # Quality adjustment to discount rate
    quality_discount_adj = (quality_score - 1) * -0.4
    discount = max(discount + quality_discount_adj, 0.055)

    terminal_growth = terminal_rates.get(scenario, 0.022)

    # Enhanced PV calculation with mid-year convention
    pv_fcf = sum([fcf / (1 + discount) ** (i + 0.5) for i, fcf in enumerate(fcf_forecast)])
    final_fcf = fcf_forecast[-1]

    # Professional-grade terminal value calculation
    if terminal_method == "gordon" and discount > terminal_growth + 0.001:
        terminal_value = (final_fcf * (1 + terminal_growth)) / (discount - terminal_growth)

        # Dynamic terminal multiple based on scenario and quality
        scenario_multipliers = {"worst": 1.0, "base": 1.25, "best": 1.6}
        quality_multiplier = min(quality_score, 1.3)  # Cap at 30% premium

        max_multiple = exit_multiple * scenario_multipliers[scenario] * quality_multiplier
        terminal_value = min(terminal_value, final_fcf * max_multiple)
    else:
        # Fallback exit multiple approach
        scenario_multiplier = {"worst": 0.85, "base": 1.15, "best": 1.45}
        terminal_value = final_fcf * exit_multiple * scenario_multiplier.get(scenario, 1.0) * quality_score

    pv_terminal = terminal_value / (1 + discount) ** (len(fcf_forecast) + 0.5)

    return round(pv_fcf + pv_terminal, 2)



def blend_valuation_outputs(val_dcf, val_rel, scenario, sector="", market_cap=None):
    """
    Enhanced blending with sector and size-aware weights.
    """
    if not val_dcf and not val_rel:
        return None
    if not val_dcf:
        return val_rel
    if not val_rel:
        return val_dcf

    # Base weights favoring DCF more heavily
    base_weights = {
        "worst": (0.4, 0.6),
        "base": (0.65, 0.35),
        "best": (0.8, 0.2)
    }

    # Sector adjustments - some sectors rely more on relative valuation
    sector_dcf_boost = {
        "Technology": 0.1,  # DCF works well for tech
        "Healthcare": 0.05,  # Mixed approach
        "Financial Services": -0.1,  # Relative metrics often better
        "Utilities": 0.05,  # DCF appropriate for stable cashflows
        "Real Estate": -0.05,  # REITs often valued on relative metrics
        "Energy": -0.05  # Cyclical - relative can be helpful
    }

    w_dcf, w_rel = base_weights[scenario]

    # Apply sector adjustment
    dcf_adjustment = sector_dcf_boost.get(sector, 0)
    w_dcf = min(max(w_dcf + dcf_adjustment, 0.2), 0.9)  # Keep within reasonable bounds
    w_rel = 1 - w_dcf

    # Size adjustment - smaller companies often need more relative valuation
    if market_cap and market_cap < 500_000_000:  # Small companies
        w_dcf *= 0.9  # Slightly reduce DCF weight
        w_rel = 1 - w_dcf

    return round(val_dcf * w_dcf + val_rel * w_rel, 2)




#financials 10y
def fetch_financial_data(symbol, period='annual'):
    """
    Enhanced fetch for annual, quarterly, and TTM financials with balance sheet data.
    period: 'annual', 'quarterly', 'ttm'
    """
    try:
        ticker = yf.Ticker(symbol)
        print(f"📊 Fetching {period} financial data for {symbol}...")

        # Select which financials to use
        if period == 'annual':
            financials = ticker.financials
            cashflow = ticker.cashflow
            balance_sheet = ticker.balance_sheet  # ✅ ADD BALANCE SHEET
            type_label = 'years'
            max_points = 10

        elif period == 'quarterly':
            financials = ticker.quarterly_financials
            cashflow = ticker.quarterly_cashflow
            balance_sheet = ticker.quarterly_balance_sheet  # ✅ ADD QUARTERLY BALANCE SHEET
            type_label = 'quarters'
            max_points = 12

        elif period == 'ttm':
            # For TTM, use quarterly data and roll up
            q_data = fetch_financial_data(symbol, period='quarterly')
            if not q_data or len(q_data.get('quarters', [])) < 4:
                return create_empty_financial_data('ttm')

            # TTM calculation logic (same as before)
            ttm_data = {
                'years': [],
                'revenue': [],
                'operating_income': [],
                'net_income': [],
                'eps': [],
                'operating_cash_flow': [],
                'free_cash_flow': [],
                # ✅ ADD BALANCE SHEET FIELDS
                'total_assets': [],
                'total_equity': [],
                'current_assets': [],
                'current_liabilities': [],
                'total_debt': []
            }

            quarters = q_data['quarters']
            metrics = ['revenue', 'operating_income', 'net_income', 'eps', 'operating_cash_flow', 'free_cash_flow']
            # Balance sheet items use latest quarter value (not summed)
            balance_metrics = ['total_assets', 'total_equity', 'current_assets', 'current_liabilities', 'total_debt']

            total_quarters = len(quarters)
            max_ttm_periods = min(5, total_quarters - 3)

            for i in range(max_ttm_periods):
                end_quarter_idx = total_quarters - 1 - i
                start_quarter_idx = end_quarter_idx - 3

                if start_quarter_idx < 0:
                    continue

                end_quarter = quarters[end_quarter_idx]
                ttm_data['years'].append(f"TTM {end_quarter}")

                # Sum flow metrics over 4 quarters
                for metric in metrics:
                    if metric in q_data and len(q_data[metric]) > end_quarter_idx:
                        ttm_value = sum(q_data[metric][start_quarter_idx:end_quarter_idx + 1])
                        ttm_data[metric].append(ttm_value)
                    else:
                        ttm_data[metric].append(0)

                # Use point-in-time balance sheet values (latest quarter)
                for metric in balance_metrics:
                    if metric in q_data and len(q_data[metric]) > end_quarter_idx:
                        ttm_data[metric].append(q_data[metric][end_quarter_idx])
                    else:
                        ttm_data[metric].append(0)

            # Reverse to show oldest to newest
            for key in ttm_data:
                ttm_data[key] = list(reversed(ttm_data[key]))

            ttm_data = calculate_yoy_changes_any_period(ttm_data, 'ttm')
            return ttm_data

        else:
            raise ValueError("Invalid period for fetch_financial_data")

        # ✅ ENHANCED DATA STRUCTURE WITH BALANCE SHEET
        data = {
            type_label: [],
            'revenue': [],
            'operating_income': [],
            'net_income': [],
            'eps': [],
            'operating_cash_flow': [],
            'free_cash_flow': [],
            # ✅ BALANCE SHEET FIELDS
            'total_assets': [],
            'total_equity': [],
            'current_assets': [],
            'current_liabilities': [],
            'total_debt': [],
            'gross_profit': [],
            'dividends_per_share': []
        }

        # Get aligned columns
        col_labels = financials.columns if not financials.empty else []
        col_labels = sorted(col_labels, reverse=True)[:max_points]
        col_labels = list(reversed(col_labels))  # oldest-to-newest

        def get_date_label(date, is_quarterly):
            if is_quarterly:
                quarter = f"Q{((date.month - 1) // 3) + 1}"
                return f"{quarter} {date.year}"
            else:
                return str(date.year)

        # ✅ POPULATE ALL DATA INCLUDING BALANCE SHEET
        for d in col_labels:
            label = get_date_label(d, period == 'quarterly')
            data[type_label].append(label)

            # INCOME STATEMENT DATA
            try:
                revenue = financials.loc['Total Revenue', d] if 'Total Revenue' in financials.index else (
                    financials.loc['Revenue', d] if 'Revenue' in financials.index else 0)
                data['revenue'].append(_safe_float(revenue, 0))
            except Exception:
                data['revenue'].append(0)

            try:
                op_income = financials.loc['Operating Income', d] if 'Operating Income' in financials.index else (
                    financials.loc['EBIT', d] if 'EBIT' in financials.index else 0)
                data['operating_income'].append(_safe_float(op_income, 0))
            except Exception:
                data['operating_income'].append(0)

            try:
                net_income = financials.loc['Net Income', d] if 'Net Income' in financials.index else (
                    financials.loc['Net Income Common Stockholders', d] if 'Net Income Common Stockholders' in financials.index else 0)
                data['net_income'].append(_safe_float(net_income, 0))
            except Exception:
                data['net_income'].append(0)

            try:
                gross_profit = financials.loc['Gross Profit', d] if 'Gross Profit' in financials.index else 0
                data['gross_profit'].append(_safe_float(gross_profit, 0))
            except Exception:
                data['gross_profit'].append(0)

            # ✅ BALANCE SHEET DATA
            if not balance_sheet.empty and d in balance_sheet.columns:
                try:
                    total_assets = balance_sheet.loc['Total Assets', d] if 'Total Assets' in balance_sheet.index else 0
                    data['total_assets'].append(_safe_float(total_assets, 0))
                except Exception:
                    data['total_assets'].append(0)

                try:
                    equity_names = ['Total Stockholder Equity', 'Stockholders Equity', 'Total Equity', 'Shareholders Equity']
                    total_equity = 0
                    for name in equity_names:
                        if name in balance_sheet.index:
                            total_equity = balance_sheet.loc[name, d]
                            break
                    data['total_equity'].append(_safe_float(total_equity, 0))
                except Exception:
                    data['total_equity'].append(0)

                try:
                    current_assets = balance_sheet.loc['Current Assets', d] if 'Current Assets' in balance_sheet.index else 0
                    data['current_assets'].append(_safe_float(current_assets, 0))
                except Exception:
                    data['current_assets'].append(0)

                try:
                    current_liab = balance_sheet.loc['Current Liabilities', d] if 'Current Liabilities' in balance_sheet.index else 0
                    data['current_liabilities'].append(_safe_float(current_liab, 0))
                except Exception:
                    data['current_liabilities'].append(0)

                try:
                    debt_names = ['Total Debt', 'Long Term Debt', 'Short Long Term Debt', 'Net Debt']
                    total_debt = 0.0
                    for name in debt_names:
                        if name in balance_sheet.index:
                            debt_val = _safe_float(balance_sheet.loc[name, d], None)
                            if debt_val is not None:
                                total_debt = debt_val
                                break
                    data['total_debt'].append(total_debt)
                except Exception:
                    data['total_debt'].append(0)
            else:
                data['total_assets'].append(0)
                data['total_equity'].append(0)
                data['current_assets'].append(0)
                data['current_liabilities'].append(0)
                data['total_debt'].append(0)

        # CASH FLOW DATA
        if not cashflow.empty:
            for i, d in enumerate(col_labels):
                val_op_cf = 0.0
                if d in cashflow.columns:
                    try:
                        op_cf = cashflow.loc['Operating Cash Flow', d] if 'Operating Cash Flow' in cashflow.index else (
                            cashflow.loc['Total Cash From Operating Activities', d] if 'Total Cash From Operating Activities' in cashflow.index else 0)
                        val_op_cf = _safe_float(op_cf, 0.0)
                    except Exception:
                        val_op_cf = 0.0
                if len(data['operating_cash_flow']) <= i:
                    data['operating_cash_flow'].append(val_op_cf)
                else:
                    data['operating_cash_flow'][i] = val_op_cf

                val_fcf = 0.0
                if d in cashflow.columns:
                    try:
                        free_cf = cashflow.loc['Free Cash Flow', d] if 'Free Cash Flow' in cashflow.index else None
                        if free_cf is None or (isinstance(free_cf, float) and np.isnan(free_cf)):
                            capex = _safe_float(cashflow.loc['Capital Expenditures', d], 0.0) if 'Capital Expenditures' in cashflow.index else 0.0
                            free_cf = val_op_cf - abs(capex)
                        val_fcf = _safe_float(free_cf, 0.0)
                    except Exception:
                        val_fcf = 0.0
                if len(data['free_cash_flow']) <= i:
                    data['free_cash_flow'].append(val_fcf)
                else:
                    data['free_cash_flow'][i] = val_fcf

        # EPS calculation (existing code - keep as is)
        data['eps'] = []
        try:
            info = ticker.info
            shares_outstanding = None
            share_fields = ['sharesOutstanding', 'impliedSharesOutstanding', 'floatShares', 'shares']
            for field in share_fields:
                if field in info and info[field] and info[field] > 0:
                    shares_outstanding = float(info[field])
                    break

            if not shares_outstanding or shares_outstanding <= 0:
                market_cap = info.get('marketCap')
                current_price = info.get('currentPrice') or info.get('regularMarketPrice')
                if market_cap and current_price and current_price > 0:
                    shares_outstanding = float(market_cap) / float(current_price)

            if not shares_outstanding or shares_outstanding <= 0:
                shares_outstanding = 1000000000.0

            for idx, net_inc in enumerate(data['net_income']):
                try:
                    if net_inc and net_inc != 0 and shares_outstanding > 0:
                        val_eps = float(net_inc) / shares_outstanding
                        val_eps = round(val_eps, 2)
                    else:
                        val_eps = 0.0
                    data['eps'].append(val_eps)
                except Exception:
                    data['eps'].append(0.0)
        except Exception:
            data['eps'] = [0.0] * len(data['net_income'])

        # Pad all lists to same length
        count = len(data[type_label])
        for key in data:
            if key != type_label:
                lst = data[key]
                if not isinstance(lst, list):
                    lst = [0.0 if key == 'eps' else 0] * count
                    data[key] = lst
                else:
                    while len(lst) < count:
                        lst.append(0.0 if key == 'eps' else 0)
                    data[key] = lst[:count]

        # Calculate YoY changes
        data = calculate_yoy_changes_any_period(data, period)

        # ✅ DEBUG OUTPUT
        print(f"✅ Successfully fetched data for {symbol}")
        print(f"📊 Balance Sheet Data Available:")
        print(f"   - Total Assets: {data['total_assets'][:3]}... (avg: {np.mean([x for x in data['total_assets'] if x > 0]) if any(x > 0 for x in data['total_assets']) else 0:,.0f})")
        print(f"   - Total Equity: {data['total_equity'][:3]}... (avg: {np.mean([x for x in data['total_equity'] if x > 0]) if any(x > 0 for x in data['total_equity']) else 0:,.0f})")
        print(f"   - Data periods: {len(data[type_label])}")

        return data

    except Exception as e:
        print(f"❌ Error fetching {period} data for {symbol}: {e}")
        import traceback
        traceback.print_exc()
        return create_empty_financial_data(period)



def calculate_yoy_changes_any_period(financial_data, period_type):
    """
    Calculate period-over-period changes for annual, quarterly, or TTM data
    """
    metrics = ['revenue', 'operating_income', 'net_income', 'eps', 'operating_cash_flow', 'free_cash_flow']

    # Determine the correct time period key
    if period_type == 'annual':
        type_label = 'years'
    elif period_type == 'quarterly':
        type_label = 'quarters'
    else:  # TTM
        type_label = 'years'  # TTM uses 'years' key for period labels

    for metric in metrics:
        changes_key = f"{metric}_yoy_changes"
        financial_data[changes_key] = []

        values = financial_data[metric]
        for i in range(len(values)):
            if i == 0:
                financial_data[changes_key].append(0)  # First period = 0 change
            else:
                current, previous = values[i], values[i - 1]
                # ENHANCED: Better None handling
                if (previous is not None and previous != 0 and
                        current is not None and current != 0):
                    try:
                        change = ((current - previous) / abs(previous)) * 100
                        financial_data[changes_key].append(round(change, 1))
                    except (ZeroDivisionError, TypeError):
                        financial_data[changes_key].append(0)
                else:
                    financial_data[changes_key].append(0)  # Default to 0 instead of None

    return financial_data



def create_empty_financial_data(period='annual'):
    """Create empty financial data structure with ALL required fields"""
    if period == 'annual':
        type_label = 'years'
        count = 10
        labels = [str(2024 - i) for i in range(count)]
    elif period == 'quarterly':
        type_label = 'quarters'
        count = 8
        labels = [f"Q{(4 - (i % 4))} {2024 - (i // 4)}" for i in range(count)]
    else:  # TTM
        type_label = 'years'
        count = 5
        labels = [f"TTM Q{4 - i}-{2024}" for i in range(count)]

    return {
        type_label: labels,
        'revenue': [0] * count,
        'operating_income': [0] * count,
        'net_income': [0] * count,
        'eps': [0] * count,
        'operating_cash_flow': [0] * count,
        'free_cash_flow': [0] * count,
        # ✅ ADD MISSING BALANCE SHEET FIELDS
        'total_assets': [0] * count,
        'total_equity': [0] * count,
        'current_assets': [0] * count,
        'current_liabilities': [0] * count,
        'total_debt': [0] * count,
        'gross_profit': [0] * count,
        'dividends_per_share': [0] * count,
        # YoY changes
        'revenue_yoy_changes': [0] * count,
        'operating_income_yoy_changes': [0] * count,
        'net_income_yoy_changes': [0] * count,
        'eps_yoy_changes': [0] * count,
        'operating_cash_flow_yoy_changes': [0] * count,
        'free_cash_flow_yoy_changes': [0] * count
    }


def format_financial_value(value, value_type='currency', is_uk=False):
    """
    Format financial values for display in cards - WITH UK SUPPORT
    """
    if value is None or pd.isna(value) or value == 0:
        return "0"

    try:
        value = float(value)

        # ✅ UK CURRENCY FORMATTING
        if is_uk and value_type == 'currency':
            if abs(value) >= 1_000_000_000_000:  # Trillions
                return f"£{value / 1_000_000_000_000:.1f}T"
            elif abs(value) >= 1_000_000_000:  # Billions
                return f"£{value / 1_000_000_000:.1f}B"
            elif abs(value) >= 1_000_000:  # Millions
                return f"£{value / 1_000_000:.1f}M"
            elif abs(value) >= 1_000:  # Thousands
                return f"£{value / 1_000:.1f}K"
            else:
                return f"£{value:.2f}"

        # US/Default formatting
        if value_type == 'currency':
            if abs(value) >= 1_000_000_000_000:  # Trillions
                return f"{value / 1_000_000_000_000:.1f}T"
            elif abs(value) >= 1_000_000_000:  # Billions
                return f"{value / 1_000_000_000:.1f}B"
            elif abs(value) >= 1_000_000:  # Millions
                return f"{value / 1_000_000:.1f}M"
            elif abs(value) >= 1_000:  # Thousands
                return f"{value / 1_000:.1f}K"
            else:
                return f"{value:.2f}"
        elif value_type == 'percentage':
            return f"{value:.1f}%"
        else:
            return f"{value:.2f}"

    except (ValueError, TypeError):
        return "N/A"


# financial health section

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional, Any


def calculate_comprehensive_financial_health_score(financial_data: Dict, symbol: Optional[str] = None) -> Dict:

    """
    Enhanced financial health score with advanced analytics and proper CAGR calculations.
    Handles missing/invalid data and provides detailed insights.
    """

    def safe_score(val):
        """Ensure score is valid number between 0-100"""
        if val is None or (isinstance(val, (float, int)) and (np.isnan(val) or not np.isfinite(val))):
            return 0
        try:
            val = float(val)
        except (TypeError, ValueError):
            return 0
        return max(0, min(100, val))

    def safe_list_extract(data_list: List, min_length: int = 2) -> List:
        """Extract valid numeric values from list"""
        if not data_list or len(data_list) < min_length:
            return []
        cleaned = []
        for val in data_list:
            if val is not None and not (isinstance(val, (float, int)) and (np.isnan(val) or not np.isfinite(val))):
                try:
                    cleaned.append(float(val))
                except (TypeError, ValueError):
                    continue
        return cleaned if len(cleaned) >= min_length else []

    try:
        # Enhanced data validation
        years = financial_data.get('years', [])
        if not years or len(years) < 2:
            return _create_error_response("Insufficient historical data", "Need at least 2 years of financial data")

        # Enhanced weights for more professional analysis
        weights = {
            'revenue_growth': 0.20,  # Revenue growth consistency and quality
            'profitability': 0.25,  # Operating and net margins
            'cash_generation': 0.20,  # Cash flow quality and conversion
            'earnings_quality': 0.15,  # EPS growth and consistency
            'financial_stability': 0.10,  # Balance sheet strength
            'efficiency_metrics': 0.10  # ROE, ROA, Asset turnover
        }

        scores = {}
        details = {}
        invalid_metrics = set()

        # 1. Enhanced Revenue Growth Analysis
        revenue_score, revenue_details = _analyze_revenue_growth_enhanced(financial_data)
        scores['revenue_growth'] = safe_score(revenue_score)
        details['revenue_growth'] = revenue_details
        if revenue_score is None or revenue_score <= 0:
            invalid_metrics.add('revenue_growth')

        # 2. Enhanced Profitability Analysis
        profit_score, profit_details = _analyze_profitability_enhanced(financial_data)
        scores['profitability'] = safe_score(profit_score)
        details['profitability'] = profit_details
        if profit_score is None or profit_score <= 0:
            invalid_metrics.add('profitability')

        # 3. Enhanced Cash Generation Analysis
        cash_score, cash_details = _analyze_cash_generation_enhanced(financial_data)
        scores['cash_generation'] = safe_score(cash_score)
        details['cash_generation'] = cash_details
        if cash_score is None or cash_score <= 0:
            invalid_metrics.add('cash_generation')

        # 4. Enhanced Earnings Quality Analysis
        earn_score, earn_details = _analyze_earnings_quality_enhanced(financial_data)
        scores['earnings_quality'] = safe_score(earn_score)
        details['earnings_quality'] = earn_details
        if earn_score is None or earn_score <= 0:
            invalid_metrics.add('earnings_quality')

        # 5. Enhanced Financial Stability Analysis
        stab_score, stab_details = _analyze_financial_stability_enhanced(financial_data)
        scores['financial_stability'] = safe_score(stab_score)
        details['financial_stability'] = stab_details
        if stab_score is None or stab_score <= 0:
            invalid_metrics.add('financial_stability')

        # 6. NEW: Efficiency Metrics Analysis
        eff_score, eff_details = _analyze_efficiency_metrics(financial_data, symbol=symbol)
        scores['efficiency_metrics'] = safe_score(eff_score)
        details['efficiency_metrics'] = eff_details
        if eff_score is None or eff_score <= 0:
            invalid_metrics.add('efficiency_metrics')

        # Calculate weighted score with valid metrics only
        valid_metrics = [k for k in scores.keys() if k not in invalid_metrics and scores[k] > 0]

        if len(valid_metrics) < 3:  # Need at least 3 valid metrics for reliable score
            return _create_error_response("Insufficient data quality", "Not enough valid financial metrics available")

        # Renormalize weights for valid metrics
        total_valid_weight = sum(weights[k] for k in valid_metrics)
        normalized_weights = {k: weights[k] / total_valid_weight for k in valid_metrics}

        # Calculate overall score
        overall_score = sum(scores[k] * normalized_weights[k] for k in valid_metrics)
        overall_score = safe_score(overall_score)

        # Enhanced grading system
        grade, status, color, icon = _get_health_grade_enhanced(overall_score)

        # Risk assessment
        risk_factors = _assess_risk_factors(details, scores)
        details['risk_assessment'] = risk_factors

        # Data completeness analysis
        data_complete = len(invalid_metrics) <= 1  # Allow 1 missing metric
        missing_metrics = [m.replace('_', ' ').title() for m in invalid_metrics]

        return {
            'overall_score': round(overall_score, 1),
            'grade': grade,
            'status': status,
            'color': color,
            'icon': icon,
            'details': details,
            'metrics_breakdown': {k: round(v, 1) for k, v in scores.items()},
            'scoring_weights': weights,
            'data_complete': data_complete,
            'missing_metrics': missing_metrics,
            'analysis_quality': 'High' if len(valid_metrics) >= 5 else 'Medium' if len(valid_metrics) >= 4 else 'Basic'
        }

    except Exception as e:
        print(f"❌ Error in comprehensive financial health calculation: {e}")
        return _create_error_response("Calculation Error", str(e))


def _analyze_revenue_growth_enhanced(financial_data: Dict) -> Tuple[float, Dict]:
    """Enhanced revenue growth analysis with proper CAGR calculation and trend analysis"""
    try:
        revenues = financial_data.get('revenue', [])
        years = financial_data.get('years', [])

        # Clean and validate data
        if not revenues or len(revenues) < 3:
            return 0, {'error': 'Insufficient revenue data', 'cagr': 0, 'trend': 'No Data'}

        # Remove zero/negative revenues and align with years
        clean_data = []
        for i, rev in enumerate(revenues):
            if rev is not None and rev > 0 and i < len(years):
                clean_data.append((years[i], rev))

        if len(clean_data) < 3:
            return 0, {'error': 'Insufficient valid revenue data', 'cagr': 0, 'trend': 'No Data'}

        # Sort by year to ensure proper chronological order
        clean_data.sort(key=lambda x: x[0])
        clean_years, clean_revenues = zip(*clean_data)

        # Calculate CAGR properly
        start_revenue = clean_revenues[0]
        end_revenue = clean_revenues[-1]
        num_years = len(clean_revenues) - 1

        if start_revenue <= 0:
            return 0, {'error': 'Invalid starting revenue', 'cagr': 0, 'trend': 'No Data'}

        cagr = ((end_revenue / start_revenue) ** (1 / num_years) - 1) * 100

        # Year-over-year growth rates for consistency analysis
        yoy_growth = []
        for i in range(1, len(clean_revenues)):
            growth = ((clean_revenues[i] - clean_revenues[i - 1]) / clean_revenues[i - 1]) * 100
            yoy_growth.append(growth)

        # Growth consistency (lower standard deviation = higher consistency)
        growth_std = np.std(yoy_growth) if len(yoy_growth) > 1 else 0
        consistency = max(0, 100 - min(growth_std, 100))

        # Recent trend analysis (last 3 years vs previous 3 years)
        if len(clean_revenues) >= 6:
            recent_avg = np.mean(clean_revenues[-3:])
            older_avg = np.mean(clean_revenues[-6:-3])
            trend_direction = (recent_avg - older_avg) / older_avg * 100
        else:
            trend_direction = cagr

        # Advanced scoring system
        # CAGR score (penalize negative growth more heavily)
        if cagr >= 15:
            cagr_score = 100
        elif cagr >= 10:
            cagr_score = 90
        elif cagr >= 5:
            cagr_score = 75
        elif cagr >= 0:
            cagr_score = 60
        elif cagr >= -5:
            cagr_score = 40
        else:
            cagr_score = max(0, 40 + cagr)  # Heavily penalize declining revenue

        # Consistency score (reward stable growth)
        consistency_score = consistency

        # Trend momentum score
        if trend_direction > 10:
            momentum_score = 100
        elif trend_direction > 0:
            momentum_score = 80
        elif trend_direction > -10:
            momentum_score = 60
        else:
            momentum_score = 30

        # Weighted final score
        final_score = (cagr_score * 0.5) + (consistency_score * 0.3) + (momentum_score * 0.2)

        # Trend classification
        if cagr > 10:
            trend = "Strong Growth"
        elif cagr > 5:
            trend = "Healthy Growth"
        elif cagr > 0:
            trend = "Modest Growth"
        elif cagr > -5:
            trend = "Declining"
        else:
            trend = "Significant Decline"

        return final_score, {
            'cagr': round(cagr, 2),
            'trend': trend,
            'consistency': round(consistency, 1),
            'yoy_growth_avg': round(np.mean(yoy_growth), 2) if yoy_growth else 0,
            'growth_volatility': round(growth_std, 2),
            'recent_momentum': round(trend_direction, 2),
            'data_points': len(clean_revenues),
            'years_analyzed': f"{clean_years[0]}-{clean_years[-1]}"
        }

    except Exception as e:
        return 0, {'error': f'Revenue analysis failed: {str(e)}', 'cagr': 0, 'trend': 'Error'}


def _analyze_profitability_enhanced(financial_data: Dict) -> Tuple[float, Dict]:
    """Enhanced profitability analysis with margin trends and efficiency"""
    try:
        revenues = financial_data.get('revenue', [])
        operating_income = financial_data.get('operating_income', [])
        net_income = financial_data.get('net_income', [])
        gross_profit = financial_data.get('gross_profit', [])

        if not revenues or len(revenues) < 2:
            return 0, {'error': 'Insufficient revenue data'}

        # Calculate margins
        operating_margins = []
        net_margins = []
        gross_margins = []

        for i in range(len(revenues)):
            if revenues[i] and revenues[i] > 0:
                # Operating margin
                if i < len(operating_income) and operating_income[i] is not None:
                    op_margin = (operating_income[i] / revenues[i]) * 100
                    operating_margins.append(op_margin)

                # Net margin
                if i < len(net_income) and net_income[i] is not None:
                    net_margin = (net_income[i] / revenues[i]) * 100
                    net_margins.append(net_margin)

                # Gross margin
                if i < len(gross_profit) and gross_profit[i] is not None:
                    gross_margin = (gross_profit[i] / revenues[i]) * 100
                    gross_margins.append(gross_margin)

        if not operating_margins and not net_margins:
            return 0, {'error': 'No margin data available'}

        # Current margins (latest available)
        current_op_margin = operating_margins[-1] if operating_margins else 0
        current_net_margin = net_margins[-1] if net_margins else 0
        current_gross_margin = gross_margins[-1] if gross_margins else 0

        # Margin trends
        op_trend = _calculate_trend(operating_margins) if len(operating_margins) >= 3 else 0
        net_trend = _calculate_trend(net_margins) if len(net_margins) >= 3 else 0

        # Industry-adjusted scoring
        # Operating margin scoring
        if current_op_margin >= 25:
            op_score = 100
        elif current_op_margin >= 15:
            op_score = 85
        elif current_op_margin >= 10:
            op_score = 70
        elif current_op_margin >= 5:
            op_score = 55
        elif current_op_margin >= 0:
            op_score = 40
        else:
            op_score = max(0, 40 + current_op_margin * 2)

        # Net margin scoring
        if current_net_margin >= 20:
            net_score = 100
        elif current_net_margin >= 10:
            net_score = 80
        elif current_net_margin >= 5:
            net_score = 65
        elif current_net_margin >= 0:
            net_score = 50
        else:
            net_score = max(0, 50 + current_net_margin * 2)

        # Trend bonus/penalty
        trend_bonus = max(-20, min(20, (op_trend + net_trend) / 2))

        final_score = ((op_score + net_score) / 2) + trend_bonus
        final_score = max(0, min(100, final_score))

        # Profitability classification
        if current_op_margin >= 20 and current_net_margin >= 15:
            classification = "Highly Profitable"
        elif current_op_margin >= 10 and current_net_margin >= 8:
            classification = "Profitable"
        elif current_op_margin >= 5 and current_net_margin >= 3:
            classification = "Moderately Profitable"
        elif current_op_margin >= 0 and current_net_margin >= 0:
            classification = "Low Profitability"
        else:
            classification = "Unprofitable"

        return final_score, {
            'operating_margin': round(current_op_margin, 2),
            'net_margin': round(current_net_margin, 2),
            'gross_margin': round(current_gross_margin, 2),
            'operating_trend': round(op_trend, 2),
            'net_trend': round(net_trend, 2),
            'classification': classification,
            'margin_consistency': round(100 - np.std(operating_margins), 1) if len(operating_margins) > 1 else 0
        }

    except Exception as e:
        return 0, {'error': f'Profitability analysis failed: {str(e)}'}


def _analyze_cash_generation_enhanced(financial_data: Dict) -> Tuple[float, Dict]:
    """Enhanced cash flow analysis with quality metrics"""
    try:
        operating_cf = financial_data.get('operating_cash_flow', [])
        free_cf = financial_data.get('free_cash_flow', [])
        net_income = financial_data.get('net_income', [])
        capex = financial_data.get('capex', [])

        if not operating_cf or not net_income:
            return 0, {'error': 'Insufficient cash flow data'}

        # Cash conversion analysis
        conversion_ratios = []
        for i in range(min(len(operating_cf), len(net_income))):
            if net_income[i] and net_income[i] > 0:
                ratio = operating_cf[i] / net_income[i]
                conversion_ratios.append(ratio)

        if not conversion_ratios:
            return 0, {'error': 'No valid cash conversion data'}

        avg_conversion = np.mean(conversion_ratios)
        conversion_stability = 100 - min(100, np.std(conversion_ratios) * 50)

        # Free cash flow analysis
        fcf_margin = 0
        fcf_growth = 0
        if free_cf and len(free_cf) >= 2:
            revenues = financial_data.get('revenue', [])
            if revenues and len(revenues) >= len(free_cf):
                # FCF margin
                latest_fcf = free_cf[-1]
                latest_revenue = revenues[len(revenues) - len(free_cf) + len(free_cf) - 1]
                if latest_revenue > 0:
                    fcf_margin = (latest_fcf / latest_revenue) * 100

                # FCF growth
                if len(free_cf) >= 3:
                    recent_fcf = np.mean(free_cf[-3:])
                    older_fcf = np.mean(free_cf[:3]) if len(free_cf) >= 6 else free_cf[0]
                    if older_fcf != 0:
                        fcf_growth = ((recent_fcf - older_fcf) / abs(older_fcf)) * 100

        # Scoring
        # Conversion quality score
        if avg_conversion >= 1.3:
            conversion_score = 100
        elif avg_conversion >= 1.1:
            conversion_score = 85
        elif avg_conversion >= 0.9:
            conversion_score = 70
        elif avg_conversion >= 0.7:
            conversion_score = 50
        else:
            conversion_score = max(0, avg_conversion * 50)

        # FCF quality score
        if fcf_margin >= 10:
            fcf_score = 100
        elif fcf_margin >= 5:
            fcf_score = 80
        elif fcf_margin >= 0:
            fcf_score = 60
        else:
            fcf_score = max(0, 60 + fcf_margin * 2)

        final_score = (conversion_score * 0.4) + (fcf_score * 0.4) + (conversion_stability * 0.2)

        # Quality classification
        if avg_conversion >= 1.2 and fcf_margin >= 8:
            quality = "Excellent"
        elif avg_conversion >= 1.0 and fcf_margin >= 4:
            quality = "Good"
        elif avg_conversion >= 0.8 and fcf_margin >= 0:
            quality = "Fair"
        else:
            quality = "Poor"

        return final_score, {
            'cash_conversion': round(avg_conversion, 2),
            'conversion_stability': round(conversion_stability, 1),
            'fcf_margin': round(fcf_margin, 2),
            'fcf_growth': round(fcf_growth, 2),
            'quality': quality,
            'operating_cf_trend': _calculate_trend(operating_cf) if len(operating_cf) >= 3 else 0
        }

    except Exception as e:
        return 0, {'error': f'Cash generation analysis failed: {str(e)}'}


def _analyze_earnings_quality_enhanced(financial_data: Dict) -> Tuple[float, Dict]:
    """Enhanced earnings per share analysis"""
    try:
        eps_values = financial_data.get('eps', [])

        if not eps_values or len(eps_values) < 3:
            return 0, {'error': 'Insufficient EPS data'}

        # Clean EPS data
        clean_eps = [eps for eps in eps_values if eps is not None and not np.isnan(eps)]
        if len(clean_eps) < 3:
            return 0, {'error': 'Insufficient valid EPS data'}

        # EPS growth calculation
        eps_growth_rates = []
        for i in range(1, len(clean_eps)):
            if clean_eps[i - 1] > 0:
                growth = ((clean_eps[i] - clean_eps[i - 1]) / clean_eps[i - 1]) * 100
                eps_growth_rates.append(growth)

        if not eps_growth_rates:
            return 0, {'error': 'Cannot calculate EPS growth'}

        avg_eps_growth = np.mean(eps_growth_rates)
        eps_volatility = np.std(eps_growth_rates)
        consistency = max(0, 100 - min(eps_volatility, 100))

        # Recent performance
        recent_growth = eps_growth_rates[-1] if eps_growth_rates else 0

        # EPS trend
        eps_trend = _calculate_trend(clean_eps)

        # Scoring
        if avg_eps_growth >= 20:
            growth_score = 100
        elif avg_eps_growth >= 15:
            growth_score = 90
        elif avg_eps_growth >= 10:
            growth_score = 80
        elif avg_eps_growth >= 5:
            growth_score = 70
        elif avg_eps_growth >= 0:
            growth_score = 60
        else:
            growth_score = max(0, 60 + avg_eps_growth)

        final_score = (growth_score * 0.6) + (consistency * 0.4)

        # Trend classification
        if avg_eps_growth > 15 and eps_trend > 0:
            trend = "Strong Growth"
        elif avg_eps_growth > 5:
            trend = "Growing"
        elif avg_eps_growth > -5:
            trend = "Stable"
        else:
            trend = "Declining"

        return final_score, {
            'eps_growth': round(avg_eps_growth, 2),
            'recent_growth': round(recent_growth, 2),
            'consistency': round(consistency, 1),
            'volatility': round(eps_volatility, 2),
            'trend': trend,
            'current_eps': round(clean_eps[-1], 2) if clean_eps else 0
        }

    except Exception as e:
        return 0, {'error': f'Earnings quality analysis failed: {str(e)}'}


def _analyze_financial_stability_enhanced(financial_data: Dict) -> Tuple[float, Dict]:
    """Enhanced financial stability analysis including debt and liquidity"""
    try:
        # Debt analysis
        total_debt = financial_data.get('total_debt', [])
        total_equity = financial_data.get('total_equity', [])
        current_assets = financial_data.get('current_assets', [])
        current_liabilities = financial_data.get('current_liabilities', [])

        revenues = financial_data.get('revenue', [])
        if not revenues or len(revenues) < 2:
            return 0, {'error': 'Insufficient data for stability analysis'}

        # Revenue volatility
        revenue_volatility = (np.std(revenues) / np.mean(revenues)) * 100 if np.mean(revenues) > 0 else 100
        volatility_score = max(0, 100 - min(revenue_volatility, 100))

        # Debt-to-equity analysis
        debt_equity_score = 50  # Default neutral score
        latest_de_ratio = 0
        if total_debt and total_equity and len(total_debt) > 0 and len(total_equity) > 0:
            latest_debt = total_debt[-1] if total_debt[-1] is not None else 0
            latest_equity = total_equity[-1] if total_equity[-1] is not None else 1

            if latest_equity > 0:
                latest_de_ratio = latest_debt / latest_equity
                if latest_de_ratio <= 0.3:
                    debt_equity_score = 100
                elif latest_de_ratio <= 0.5:
                    debt_equity_score = 85
                elif latest_de_ratio <= 1.0:
                    debt_equity_score = 70
                elif latest_de_ratio <= 1.5:
                    debt_equity_score = 50
                else:
                    debt_equity_score = max(0, 50 - (latest_de_ratio - 1.5) * 20)

        # Current ratio analysis
        liquidity_score = 50  # Default neutral score
        current_ratio = 0
        if current_assets and current_liabilities and len(current_assets) > 0 and len(current_liabilities) > 0:
            latest_ca = current_assets[-1] if current_assets[-1] is not None else 0
            latest_cl = current_liabilities[-1] if current_liabilities[-1] is not None else 1

            if latest_cl > 0:
                current_ratio = latest_ca / latest_cl
                if current_ratio >= 2.5:
                    liquidity_score = 100
                elif current_ratio >= 2.0:
                    liquidity_score = 90
                elif current_ratio >= 1.5:
                    liquidity_score = 80
                elif current_ratio >= 1.2:
                    liquidity_score = 70
                elif current_ratio >= 1.0:
                    liquidity_score = 60
                else:
                    liquidity_score = max(0, current_ratio * 60)

        # Trend stability
        trend_score = max(0, 100 - abs(_calculate_trend(revenues) - np.mean([
            ((revenues[i] - revenues[i - 1]) / revenues[i - 1]) * 100
            for i in range(1, len(revenues)) if revenues[i - 1] > 0
        ])) * 2) if len(revenues) > 1 else 50

        # Weighted final score
        final_score = (volatility_score * 0.4) + (debt_equity_score * 0.3) + (liquidity_score * 0.2) + (
                    trend_score * 0.1)

        # Stability classification
        if final_score >= 85:
            stability = "Excellent"
        elif final_score >= 70:
            stability = "Good"
        elif final_score >= 55:
            stability = "Fair"
        else:
            stability = "Poor"

        return final_score, {
            'revenue_volatility': round(revenue_volatility, 2),
            'debt_equity_ratio': round(latest_de_ratio, 2),
            'current_ratio': round(current_ratio, 2),
            'stability': stability,
            'trend_consistency': round(trend_score, 1)
        }

    except Exception as e:
        return 0, {'error': f'Financial stability analysis failed: {str(e)}'}


def _analyze_efficiency_metrics(financial_data: dict, symbol: Optional[str] = None) -> tuple:
    """
    Analyze return on equity, assets, and operational efficiency (asset turnover).
    Enhanced with NaN handling and robust data processing.
    """
    import numpy as np
    import pandas as pd
    import yfinance as yf

    def is_valid_number(value):
        """Check if value is a valid number (not None, not NaN, not zero)"""
        if value is None:
            return False
        try:
            val = float(value)
            return not (pd.isna(val) or np.isnan(val) or np.isinf(val) or val == 0)
        except (ValueError, TypeError):
            return False

    # Extract available arrays
    net_income = financial_data.get('net_income', [])
    revenue = financial_data.get('revenue', [])
    total_assets = financial_data.get('total_assets', [])
    total_equity = financial_data.get('total_equity', [])

    print(
        f"🔍 [DEBUG] Raw data lengths: NI={len(net_income)}, REV={len(revenue)}, TA={len(total_assets)}, TE={len(total_equity)}")
    print(f"🔍 [DEBUG] Total Assets: {total_assets}")
    print(f"🔍 [DEBUG] Total Equity: {total_equity}")

    # Copy lists before padding so we do not mutate caller's financial_data in place
    net_income = list(net_income)
    revenue = list(revenue)
    total_assets = list(total_assets)
    total_equity = list(total_equity)

    # Clean and align data - remove NaN values
    max_length = max(len(net_income), len(revenue), len(total_assets), len(total_equity))

    # Pad shorter lists with 0s to align
    while len(net_income) < max_length:
        net_income.append(0)
    while len(revenue) < max_length:
        revenue.append(0)
    while len(total_assets) < max_length:
        total_assets.append(0)
    while len(total_equity) < max_length:
        total_equity.append(0)

    # Clean the data by replacing NaN with 0 and filtering valid periods
    clean_data = []
    for i in range(max_length):
        ni = net_income[i] if i < len(net_income) else 0
        rev = revenue[i] if i < len(revenue) else 0
        ta = total_assets[i] if i < len(total_assets) else 0
        te = total_equity[i] if i < len(total_equity) else 0

        # Convert NaN to 0
        if pd.isna(ni) or np.isnan(ni) if isinstance(ni, (int, float)) else False:
            ni = 0
        if pd.isna(rev) or np.isnan(rev) if isinstance(rev, (int, float)) else False:
            rev = 0
        if pd.isna(ta) or np.isnan(ta) if isinstance(ta, (int, float)) else False:
            ta = 0
        if pd.isna(te) or np.isnan(te) if isinstance(te, (int, float)) else False:
            te = 0

        clean_data.append({
            'net_income': ni,
            'revenue': rev,
            'total_assets': ta,
            'total_equity': te
        })

    # Filter to only periods with valid asset/equity data
    valid_periods = [d for d in clean_data if
                     is_valid_number(d['total_assets']) and is_valid_number(d['total_equity']) and is_valid_number(
                         d['net_income'])]

    print(f"🔍 [DEBUG] Clean data periods: {len(clean_data)}, Valid periods: {len(valid_periods)}")

    if len(valid_periods) < 1:
        # Try to fetch from yfinance if symbol provided
        if symbol:
            print(f"🔄 [DEBUG] Attempting to fetch balance sheet data for {symbol}")
            try:
                yft = yf.Ticker(symbol)
                bs = yft.balance_sheet

                if not bs.empty:
                    print(f"🔍 [DEBUG] Balance sheet columns: {list(bs.columns)}")
                    print(f"🔍 [DEBUG] Balance sheet index sample: {list(bs.index[:10])}")

                    # Extract up to 5 most recent periods
                    bs_periods = []
                    for col in list(bs.columns)[:5]:  # Take first 5 columns (most recent)
                        try:
                            # Try different field names for assets
                            assets_val = None
                            for asset_field in ['Total Assets', 'Total assets']:
                                if asset_field in bs.index:
                                    assets_val = bs.loc[asset_field, col]
                                    break

                            # Try different field names for equity
                            equity_val = None
                            for equity_field in ['Total Stockholder Equity', 'Stockholders Equity', 'Total Equity',
                                                 'Shareholders Equity']:
                                if equity_field in bs.index:
                                    equity_val = bs.loc[equity_field, col]
                                    break

                            if assets_val is not None and equity_val is not None and not pd.isna(
                                    assets_val) and not pd.isna(equity_val):
                                assets_val = float(assets_val)
                                equity_val = float(equity_val)

                                if assets_val > 0 and equity_val > 0:
                                    bs_periods.append({
                                        'total_assets': assets_val,
                                        'total_equity': equity_val
                                    })

                        except Exception as e:
                            print(f"⚠️ [DEBUG] Error processing balance sheet column: {e}")
                            continue

                    print(f"🔍 [DEBUG] Extracted {len(bs_periods)} balance sheet periods")

                    # Combine with income statement data
                    if bs_periods and len(net_income) > 0:
                        valid_periods = []
                        for i in range(min(len(bs_periods), len(net_income))):
                            if is_valid_number(net_income[-(i + 1)]):  # Start from most recent
                                valid_periods.append({
                                    'net_income': net_income[-(i + 1)],
                                    'revenue': revenue[-(i + 1)] if i < len(revenue) else 0,
                                    'total_assets': bs_periods[i]['total_assets'],
                                    'total_equity': bs_periods[i]['total_equity']
                                })

                        print(f"✅ [DEBUG] Created {len(valid_periods)} valid periods from yfinance data")

            except Exception as e:
                print(f"❌ [DEBUG] Failed to fetch from yfinance: {e}")

    if len(valid_periods) < 1:
        return 0, {'error': 'No valid periods with complete financial data',
                   'debug': 'All balance sheet values are NaN or zero'}

    print(f"📊 [DEBUG] Processing {len(valid_periods)} valid periods")

    # Calculate ROE (Return on Equity)
    roe_values = []
    for period in valid_periods:
        if is_valid_number(period['net_income']) and is_valid_number(period['total_equity']):
            roe = (float(period['net_income']) / float(period['total_equity'])) * 100
            roe_values.append(roe)
            print(
                f"✅ [DEBUG] ROE calculated: {roe:.2f}% (NI: {period['net_income']:,.0f}, Equity: {period['total_equity']:,.0f})")

    # Calculate ROA (Return on Assets)
    roa_values = []
    for period in valid_periods:
        if is_valid_number(period['net_income']) and is_valid_number(period['total_assets']):
            roa = (float(period['net_income']) / float(period['total_assets'])) * 100
            roa_values.append(roa)
            print(
                f"✅ [DEBUG] ROA calculated: {roa:.2f}% (NI: {period['net_income']:,.0f}, Assets: {period['total_assets']:,.0f})")

    # Calculate Asset Turnover (Revenue / Assets)
    asset_turnover_values = []
    for period in valid_periods:
        if is_valid_number(period['revenue']) and is_valid_number(period['total_assets']):
            turnover = float(period['revenue']) / float(period['total_assets'])
            asset_turnover_values.append(turnover)
            print(
                f"✅ [DEBUG] Asset Turnover calculated: {turnover:.2f}x (Rev: {period['revenue']:,.0f}, Assets: {period['total_assets']:,.0f})")

    print(
        f"📊 [DEBUG] Calculated values - ROE: {len(roe_values)}, ROA: {len(roa_values)}, Turnover: {len(asset_turnover_values)}")

    # Calculate averages
    avg_roe = np.mean(roe_values) if roe_values else 0
    avg_roa = np.mean(roa_values) if roa_values else 0
    avg_turnover = np.mean(asset_turnover_values) if asset_turnover_values else 0

    print(f"📊 [DEBUG] Average metrics - ROE: {avg_roe:.2f}%, ROA: {avg_roa:.2f}%, Turnover: {avg_turnover:.2f}x")

    # Scoring system
    roe_score = min(100, max(0, avg_roe * 5)) if avg_roe >= 0 else max(0, 50 + avg_roe * 2)
    roa_score = min(100, max(0, avg_roa * 10)) if avg_roa >= 0 else max(0, 50 + avg_roa * 5)
    turnover_score = min(100, avg_turnover * 50)

    print(f"📊 [DEBUG] Individual scores - ROE: {roe_score:.1f}, ROA: {roa_score:.1f}, Turnover: {turnover_score:.1f}")

    if roe_score == 0 and roa_score == 0 and turnover_score == 0:
        return 0, {'error': 'All efficiency metrics calculated as zero'}

    final_score = (roe_score * 0.4) + (roa_score * 0.4) + (turnover_score * 0.2)

    # Efficiency classification
    if avg_roe >= 15 and avg_roa >= 8:
        efficiency = "Excellent"
    elif avg_roe >= 10 and avg_roa >= 5:
        efficiency = "Good"
    elif avg_roe >= 5 and avg_roa >= 2:
        efficiency = "Fair"
    else:
        efficiency = "Poor"

    print(f"🎯 [DEBUG] Final efficiency score: {final_score:.1f}")

    return final_score, {
        'roe': round(avg_roe, 2),
        'roa': round(avg_roa, 2),
        'asset_turnover': round(avg_turnover, 2),
        'efficiency': efficiency,
        'roe_trend': _calculate_trend(roe_values) if len(roe_values) >= 3 else 0,
        'data_points': len(valid_periods),
        'debug_info': {
            'roe_values': roe_values,
            'roa_values': roa_values,
            'turnover_values': asset_turnover_values
        }
    }


def _calculate_trend(values: List[float]) -> float:
    """Calculate trend direction and strength"""
    if len(values) < 3:
        return 0
    try:
        x = np.arange(len(values))
        z = np.polyfit(x, values, 1)
        return z[0]  # Slope indicates trend direction
    except Exception:
        return 0


def _assess_risk_factors(details: Dict, scores: Dict) -> Dict:
    """Assess key risk factors based on analysis results"""
    risk_factors = []
    risk_level = "Low"

    # Revenue risks
    if 'revenue_growth' in details:
        rev_data = details['revenue_growth']
        cagr = rev_data.get('cagr', 0)
        if cagr < -5:
            risk_factors.append("Declining revenue trend")
            risk_level = "High"
        elif cagr < 0:
            risk_factors.append("Negative revenue growth")
            risk_level = "Medium" if risk_level == "Low" else risk_level

    # Profitability risks
    if 'profitability' in details:
        prof_data = details['profitability']
        op_margin = prof_data.get('operating_margin', 0)
        net_margin = prof_data.get('net_margin', 0)
        if op_margin < 5 or net_margin < 2:
            risk_factors.append("Low profitability margins")
            risk_level = "High" if op_margin < 0 else "Medium"

    # Cash flow risks
    if 'cash_generation' in details:
        cash_data = details['cash_generation']
        conversion = cash_data.get('cash_conversion', 0)
        if conversion < 0.8:
            risk_factors.append("Poor cash conversion")
            risk_level = "Medium" if risk_level == "Low" else risk_level

    # Financial stability risks
    if 'financial_stability' in details:
        stab_data = details['financial_stability']
        de_ratio = stab_data.get('debt_equity_ratio', 0)
        current_ratio = stab_data.get('current_ratio', 0)
        if de_ratio > 1.5:
            risk_factors.append("High debt levels")
            risk_level = "High"
        if current_ratio < 1.2:
            risk_factors.append("Liquidity concerns")
            risk_level = "Medium" if risk_level == "Low" else risk_level

    return {
        'level': risk_level,
        'factors': risk_factors,
        'count': len(risk_factors)
    }


def _get_health_grade_enhanced(score: float) -> Tuple[str, str, str, str]:
    """Enhanced grading system with more granular classifications"""
    if score >= 95:
        return 'A+', 'Outstanding Performance', '#00FF00', '🏆'
    elif score >= 90:
        return 'A', 'Excellent Financial Health', '#00FF88', '💚'
    elif score >= 85:
        return 'A-', 'Very Strong Performance', '#44FF88', '✅'
    elif score >= 80:
        return 'B+', 'Strong Financial Position', '#66FF88', '👍'
    elif score >= 75:
        return 'B', 'Good Financial Health', '#88FF88', '📈'
    elif score >= 70:
        return 'B-', 'Above Average Performance', '#AAFF88', '⚡'
    elif score >= 65:
        return 'C+', 'Fair Financial Condition', '#CCFF88', '📊'
    elif score >= 60:
        return 'C', 'Average Performance', '#FFFF88', '⚠️'
    elif score >= 55:
        return 'C-', 'Below Average', '#FFDD88', '🟡'
    elif score >= 50:
        return 'D+', 'Weak Financial Position', '#FFBB88', '🟠'
    elif score >= 45:
        return 'D', 'Poor Financial Health', '#FF9988', '🔴'
    elif score >= 40:
        return 'D-', 'Very Weak Performance', '#FF7788', '❌'
    else:
        return 'F', 'Critical Financial Condition', '#FF4444', '⛔'


def _create_error_response(status: str, error_msg: str) -> Dict:
    """Create standardized error response"""
    return {
        'overall_score': 0,
        'grade': 'F',
        'status': status,
        'color': '#666666',
        'icon': '❓',
        'details': {'error': error_msg},
        'metrics_breakdown': {},
        'data_complete': False
    }


def get_growth_indicators(financial_data: Dict) -> Dict:
    """Enhanced growth indicators analysis for UI display"""
    try:
        revenues = financial_data.get('revenue', [])
        years = financial_data.get('years', [])

        if not revenues or len(revenues) < 3:
            return {'error': 'Insufficient data for growth analysis'}

        # Calculate comprehensive growth metrics
        revenue_analysis = _analyze_revenue_growth_enhanced(financial_data)

        # Additional growth indicators
        earnings_growth = _calculate_earnings_growth(financial_data)
        book_value_growth = _calculate_book_value_growth(financial_data)
        dividend_growth = _calculate_dividend_growth(financial_data)

        return {
            'revenue_growth': revenue_analysis[1],
            'earnings_growth': earnings_growth,
            'book_value_growth': book_value_growth,
            'dividend_growth': dividend_growth,
            'overall_growth_score': (revenue_analysis[0] + earnings_growth.get('score', 0)) / 2
        }

    except Exception as e:
        return {'error': f'Growth indicators calculation failed: {str(e)}'}


def _calculate_earnings_growth(financial_data: Dict) -> Dict:
    """Calculate earnings growth metrics"""
    try:
        net_income = financial_data.get('net_income', [])
        if not net_income or len(net_income) < 3:
            return {'error': 'Insufficient earnings data', 'score': 0}

        # Calculate growth rate
        if net_income[0] > 0 and net_income[-1] > 0:
            years = len(net_income) - 1
            cagr = ((net_income[-1] / net_income[0]) ** (1 / years) - 1) * 100
        else:
            cagr = 0

        # Score calculation
        if cagr >= 15:
            score = 100
        elif cagr >= 10:
            score = 85
        elif cagr >= 5:
            score = 70
        elif cagr >= 0:
            score = 60
        else:
            score = max(0, 60 + cagr)

        return {
            'cagr': round(cagr, 2),
            'score': score,
            'trend': 'Growing' if cagr > 0 else 'Declining'
        }

    except Exception:
        return {'error': 'Earnings growth calculation failed', 'score': 0}


def _calculate_book_value_growth(financial_data: Dict) -> Dict:
    """Calculate book value growth metrics"""
    try:
        book_value = financial_data.get('book_value_per_share', [])
        if not book_value or len(book_value) < 3:
            return {'error': 'Insufficient book value data', 'score': 0}

        # Calculate growth rate
        if book_value[0] > 0 and book_value[-1] > 0:
            years = len(book_value) - 1
            cagr = ((book_value[-1] / book_value[0]) ** (1 / years) - 1) * 100
        else:
            cagr = 0

        # Score calculation
        score = min(100, max(0, cagr * 10 + 50))

        return {
            'cagr': round(cagr, 2),
            'score': score,
            'trend': 'Growing' if cagr > 0 else 'Declining'
        }

    except Exception:
        return {'error': 'Book value growth calculation failed', 'score': 0}


def _calculate_dividend_growth(financial_data: Dict) -> Dict:
    """Calculate dividend growth metrics"""
    try:
        dividends = financial_data.get('dividends_per_share', [])
        if not dividends or len(dividends) < 3:
            return {'error': 'Insufficient dividend data', 'score': 0}

        # Filter out zero dividends for companies that pay dividends
        non_zero_dividends = [d for d in dividends if d > 0]
        if len(non_zero_dividends) < 2:
            return {'no_dividends': True, 'score': 0}

        # Calculate growth rate
        years = len(non_zero_dividends) - 1
        cagr = ((non_zero_dividends[-1] / non_zero_dividends[0]) ** (1 / years) - 1) * 100

        # Score calculation
        score = min(100, max(0, cagr * 8 + 50))

        return {
            'cagr': round(cagr, 2),
            'score': score,
            'trend': 'Growing' if cagr > 0 else 'Declining',
            'pays_dividends': True
        }

    except Exception:
        return {'error': 'Dividend growth calculation failed', 'score': 0}


def update_favorite_stocks_data():
    """Update all favorite stocks with fresh data from yfinance - FIXED VERSION"""
    try:
        from db_favorites import get_all_favorite_stocks, update_favorite_stock_data
        import yfinance as yf

        # Get all unique favorite stocks
        favorite_stocks = get_all_favorite_stocks()
        updated_count = 0

        print(f"🔄 Updating {len(favorite_stocks)} favorite stocks...")

        for stock in favorite_stocks:
            try:
                symbol = stock["symbol"]
                fav_id = stock["fav_id"]  # ✅ FIXED: Use fav_id, not stock_id

                print(f"🔄 Updating {symbol} (fav_id: {fav_id})...")

                # Fetch fresh data from yfinance
                ticker = yf.Ticker(symbol)
                info = ticker.info

                if not info or len(info) < 5:
                    print(f"⚠️ No info data for {symbol}")
                    continue

                # Extract updated values
                current_price = info.get('currentPrice') or info.get('regularMarketPrice') or info.get('previousClose')
                week52_high = info.get('fiftyTwoWeekHigh')
                week52_low = info.get('fiftyTwoWeekLow')
                market_cap = info.get('marketCap')
                pe_ratio = info.get('trailingPE')
                sector = info.get('sector')
                name = info.get('shortName') or info.get('longName')

                # ✅ FIXED: Use fav_id correctly
                update_favorite_stock_data(
                    fav_id=fav_id,  # ✅ CORRECT: Use fav_id
                    current_price=current_price,
                    week52_high=week52_high,
                    week52_low=week52_low,
                    market_cap=market_cap,
                    pe_ratio=pe_ratio,
                    sector=sector,
                    name=name
                )

                updated_count += 1
                print(f"✅ Updated {symbol}: ${current_price}")

            except Exception as e:
                print(f"❌ Failed to update {stock.get('symbol', 'UNKNOWN')}: {e}")
                continue

        print(f"✅ Successfully updated {updated_count} favorite stocks")
        return updated_count

    except Exception as e:
        print(f"❌ Error in update_favorite_stocks_data: {e}")
        return 0



# Background data fetcher for better performance
class TickerDataManager:
    """Manages cached ticker data with thread-safe refresh."""

    def __init__(self):
        self.data = []
        self.last_update = 0
        self.update_interval = 100  # seconds
        self._lock = threading.Lock()

    def get_data(self):
        """Get cached data or fetch fresh if expired"""
        current_time = time.time()
        if current_time - self.last_update > self.update_interval:
            with self._lock:
                if time.time() - self.last_update > self.update_interval:
                    self.refresh_data()
        return self.data

    def refresh_data(self):
        """Refresh ticker data safely."""
        try:
            fresh = fetch_market_data()
            if fresh:
                self.data = fresh
                self.last_update = time.time()
            print(f"✅ Ticker data refreshed at {datetime.now().strftime('%H:%M:%S')}")
        except Exception as e:
            print(f"❌ Error refreshing ticker data: {e}")


# Global ticker manager instance
ticker_manager = TickerDataManager()

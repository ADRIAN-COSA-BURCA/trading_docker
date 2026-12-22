# trading_modular/market_ticker.py

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import math
import yfinance as yf
from dash import html
from data_fetchers import MARKET_INDICES, get_market_status

logger = logging.getLogger(__name__)


def fetch_market_data():
    """
    Fetch real-time market data for ticker display concurrently.

    Returns:
        list: List of dictionaries containing market data for each ticker
    """
    def _fetch_one(item):
        symbol, info = item
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2d")

            if not hist.empty and len(hist) >= 2:
                current_price = float(hist['Close'].iloc[-1])
                prev_price = float(hist['Close'].iloc[-2])
                if prev_price == 0 or not math.isfinite(prev_price) or not math.isfinite(current_price):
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
            logger.debug("Error fetching %s: %s", symbol, e)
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
                logger.debug("Error fetching %s: %s", sym, e)

    return [results_map[sym] for sym, _ in items if sym in results_map]


def create_ticker_item(item):
    """
    Create individual ticker item HTML component.

    Args:
        item (dict): Dictionary containing ticker data with keys:
                    'name', 'price', 'change_pct', 'direction'

    Returns:
        dash.html.Div: Styled ticker item component
    """
    # Determine colors and arrow based on direction (high contrast on white pill)
    if item['direction'] == 'up':
        price_color, change_color, arrow = '#157347', '#157347', '▲'
    elif item['direction'] == 'down':
        price_color, change_color, arrow = '#b91c1c', '#b91c1c', '▼'
    else:
        price_color, change_color, arrow = '#333333', '#333333', '━'

    # Format change text
    if item['change'] != 0:
        change_text = f"{arrow} {abs(item['change_pct']):.2f}%"
    else:
        change_text = "━ 0.00%"

    return html.Div([
        html.Span(
            item['name'],
            style={
                'color': '#111111',
                'fontWeight': 'bold',
                'fontSize': '16px'
            }
        ),
        html.Span(" ", style={'margin': '0 5px'}),
        html.Span(
            item['price'],
            style={
                'color': price_color,
                'fontWeight': 'bold',
                'fontSize': '16px'
            }
        ),
        html.Span(" ", style={'margin': '0 5px'}),
        html.Span(
            change_text,
            style={
                'color': change_color,
                'fontWeight': 'bold',
                'fontSize': '14px'
            }
        ),
    ], className='ticker-item', style={
        'display': 'inline-block',
        'marginRight': '40px',
        'whiteSpace': 'nowrap',
        'backgroundColor': 'white',
        'padding': '5px 15px',
        'borderRadius': '15px',
        'border': '1px solid #333'
    })


def create_market_ticker(fetch_live=False):
    """
    Create the complete market ticker component with scrolling functionality.
    Avoids blocking network calls at module import time; live data is loaded
    by the ticker interval callback (or cached ticker_manager data if already warm).

    Returns:
        dash.html.Div: Complete market ticker layout
    """
    market_data = []
    if fetch_live:
        try:
            market_data = fetch_market_data()
        except Exception as e:
            logger.warning("Error fetching initial market data: %s", e)

    ticker_items = [create_ticker_item(item) for item in market_data]

    # If no data yet, show fast placeholder until interval populates live values
    if not ticker_items:
        ticker_items = [html.Div(
            "📊 Loading market data...",
            style={'color': '#FFFFFF', 'padding': '0 20px'}
        )]

    ticker_items_doubled = ticker_items + ticker_items

    return html.Div([
        html.Div([
            html.Div(
                ticker_items_doubled,
                className='ticker-content',
                id='ticker-content'
            ),
            html.Div(
                get_market_status(),
                className='market-status',
                id='market-status'
            )
        ], className='market-ticker')
    ], style={'margin': '20px 0'})


def get_live_stock_info(symbol):
    """Enhanced version that includes volume data like Market Summary"""
    info = {}
    current_volume = None
    avg_volume = None

    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info or {}

        # Method 1: Try to get from info first (same as Market Summary)
        current_volume = info.get('volume') or info.get('regularMarketVolume')
        avg_volume = (info.get('averageVolume') or
                      info.get('averageVolume10days') or
                      info.get('regularMarketAverageVolume') or
                      info.get('averageDailyVolume10Day'))

        # Method 2: If info doesn't have volume, try recent history
        if not current_volume:
            hist = ticker.history(period='2d', interval='1d')
            if not hist.empty and 'Volume' in hist.columns:
                current_volume = hist['Volume'].iloc[-1] if len(hist) > 0 else None

        logger.debug("Volume data for %s: current=%s, avg=%s", symbol, current_volume, avg_volume)

    except Exception as e:
        logger.warning("Live stock info fetch error for %s: %s", symbol, e)
        current_volume = None
        avg_volume = None

    return {
        "name": info.get("shortName", symbol),
        "price": info.get("currentPrice"),
        "week52_high": info.get("fiftyTwoWeekHigh"),
        "week52_low": info.get("fiftyTwoWeekLow"),
        "sector": info.get("sector"),
        "market_cap": info.get("marketCap"),
        "pe_ratio": info.get("trailingPE"),
        "volume": current_volume,
        "avg_volume": avg_volume
    }


# CSS styles for ticker (to be included in app styling)
TICKER_STYLES = """
.market-ticker {
    background: linear-gradient(90deg, #1a1a1a, #2a2a2a);
    border: 1px solid #444;
    border-radius: 10px;
    overflow: hidden;
    position: relative;
    height: 50px;
    display: flex;
    align-items: center;
    padding: 0 10px;
}

.ticker-content {
    display: flex;
    align-items: center;
    white-space: nowrap;
    animation: scroll-left 60s linear infinite;
}

.ticker-item {
    flex-shrink: 0;
}

.market-status {
    position: absolute;
    right: 10px;
    background: rgba(0, 0, 0, 0.8);
    padding: 5px 10px;
    border-radius: 5px;
    color: #00FF88;
    font-size: 12px;
    font-weight: bold;
}

@keyframes scroll-left {
    0% { transform: translateX(100%); }
    100% { transform: translateX(-100%); }
}
"""
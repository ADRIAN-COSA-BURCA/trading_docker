# trading_modular/market_ticker.py

import yfinance as yf
from dash import html
from data_fetchers import MARKET_INDICES, get_market_status


def fetch_market_data():
    """
    Fetch real-time market data for ticker display.

    Returns:
        list: List of dictionaries containing market data for each ticker
    """
    ticker_data = []

    for symbol, info in MARKET_INDICES.items():
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2d")

            if not hist.empty and len(hist) >= 2:
                current_price = hist['Close'].iloc[-1]
                prev_price = hist['Close'].iloc[-2]
                change = current_price - prev_price
                change_pct = (change / prev_price) * 100

                # Format price based on instrument type
                if symbol in ['^VIX']:
                    price_str = f"{current_price:.2f}"
                elif symbol in ['GC=F', 'CL=F', 'BTC-USD']:
                    price_str = f"{current_price:,.2f}"
                else:
                    price_str = f"{current_price:,.2f}"

                ticker_data.append({
                    'name': info['name'],
                    'symbol': info['symbol'],
                    'price': price_str,
                    'change': change,
                    'change_pct': change_pct,
                    'direction': 'up' if change >= 0 else 'down'
                })

        except Exception as e:
            print(f"Error fetching {symbol}: {e}")
            # Add placeholder data to keep ticker running
            ticker_data.append({
                'name': info['name'],
                'symbol': info['symbol'],
                'price': "N/A",
                'change': 0,
                'change_pct': 0,
                'direction': 'neutral'
            })

    return ticker_data


def create_ticker_item(item):
    """
    Create individual ticker item HTML component.

    Args:
        item (dict): Dictionary containing ticker data with keys:
                    'name', 'price', 'change_pct', 'direction'

    Returns:
        dash.html.Div: Styled ticker item component
    """
    # Determine colors and arrow based on direction
    if item['direction'] == 'up':
        price_color, change_color, arrow = 'green', 'green', '▲'
    elif item['direction'] == 'down':
        price_color, change_color, arrow = 'red', 'red', '▼'
    else:
        price_color, change_color, arrow = '#FFFFFF', '#FFFFFF', '━'

    # Format change text
    if item['change'] != 0:
        change_text = f"{arrow} {abs(item['change_pct']):.2f}%"
    else:
        change_text = "━ 0.00%"

    return html.Div([
        html.Span(
            item['name'],
            style={
                'color': 'black',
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


def create_market_ticker():
    """
    Create the complete market ticker component with scrolling functionality.

    Returns:
        dash.html.Div: Complete market ticker layout
    """
    # Fetch initial data
    try:
        market_data = fetch_market_data()
    except Exception as e:
        print(f"Error fetching initial market data: {e}")
        market_data = []

    # Create ticker items
    ticker_items = []
    for item in market_data:
        ticker_items.append(create_ticker_item(item))

    # If no data, show placeholder
    if not ticker_items:
        ticker_items = [html.Div(
            "📊 Loading market data...",
            style={'color': '#FFFFFF', 'padding': '0 20px'}
        )]

    # Duplicate items for seamless loop
    ticker_items_doubled = ticker_items + ticker_items

    return html.Div([
        # Ticker container
        html.Div([
            html.Div(
                ticker_items_doubled,
                className='ticker-content',
                id='ticker-content'
            ),
            # Market status indicator
            html.Div(
                get_market_status(),
                className='market-status',
                id='market-status'
            )
        ], className='market-ticker')
    ], style={'margin': '20px 0'})


import yfinance as yf


def get_live_stock_info(symbol):
    """Enhanced version that includes volume data like Market Summary"""
    ticker = yf.Ticker(symbol)

    # Get basic info
    info = ticker.info

    # Get current volume from recent history (same approach as Market Summary)
    current_volume = None
    avg_volume = None

    try:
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

        print(f"📊 Volume data for {symbol}: current={current_volume}, avg={avg_volume}")

    except Exception as e:
        print(f"❌ Volume fetch error for {symbol}: {e}")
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
        # ✅ ADD VOLUME DATA (same fields as Market Summary uses)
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
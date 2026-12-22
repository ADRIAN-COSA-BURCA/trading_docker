# trading_modular/ui_layouts.py

from datetime import datetime
from dash import html, dcc
import dash_bootstrap_components as dbc
import dash
import yfinance as yf
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
import math
import warnings
warnings.filterwarnings('ignore')
from typing import Dict, Optional, Tuple

from news_feed import fetch_headlines
from charts import create_summary_price_chart
from data_fetchers import (
    calculate_intrinsic_value_yfinance,
    format_financial_value,
    get_growth_indicators,
    calculate_comprehensive_financial_health_score
)
from uk_stock_utils import (
    is_uk_stock, format_uk_price, convert_uk_price,
    create_uk_stats_card_grid, validate_uk_stock_data
)
from market_ticker import create_market_ticker

# Import components from the new split file
from ui_components import (
    make_card,
    create_us_stats_card_grid,
    create_intrinsic_value_card,
    create_financial_cards_section,
    create_financial_modal,
    create_full_financial_chart,
    create_enhanced_financial_health_indicator,
    build_news_feed
)



def create_main_tabs():
    """
    Create the main navigation tabs.

    Returns:
        dbc.Tabs: Main navigation tabs component
    """
    return dbc.Tabs([
        dbc.Tab(label="📈 Market Summary", tab_id="summary-tab"),
        dbc.Tab(label="💰 Financials", tab_id="financials-tab"),
        dbc.Tab(label="📊 Analysis Scorecard", tab_id="analysis-tab"),
        dbc.Tab(label="📈 Technical Charts", tab_id="charts-tab"),
        dbc.Tab(label="🕯️ Candlestick Patterns", tab_id="candlestick-tab"),
        dbc.Tab(label="🔗 Correlation Analysis", tab_id="correlation-tab"),
        dbc.Tab(label="📰 News", tab_id="news-tab"),
        dbc.Tab(label="💱 Currency", tab_id="currency-tab"),
        dbc.Tab(label="⭐ Favorites Stocks", tab_id="favorites-tab")
    ], id="main-tabs", active_tab="favorites-tab", className="mb-3")


def create_main_layout():
    """
    Create the main application layout structure with enhanced error handling support.
    """
    from market_ticker import create_market_ticker

    return dbc.Container([
        # Semantic header landmark (title + market ticker)
        html.Header([
            dbc.Row([
                dbc.Col([
                    html.H1(
                        "Stock Market Analytics Platform",
                        className="text-center mb-1",
                        style={'color': '#88ebbd', 'fontWeight': 'bold'}
                    ),
                    html.P(
                        "Multi-timeframe technical analysis and AI-generated insights",
                        className="text-center mb-4",
                        style={'color': '#88ebbd', 'fontSize': '1.1rem'}
                    )
                ])
            ]),

            # Market Ticker Section
            dbc.Row([
                dbc.Col([
                    create_market_ticker(),
                    dcc.Interval(id='ticker-interval', interval=120 * 1000, n_intervals=0),
                    dcc.Interval(id='news-interval', interval=120 * 1000, n_intervals=0)
                ], width=12)
            ], className="mb-4"),
        ]),

        # Input Section (with Add to Favorites button)
        create_input_section(),

        # Loading spinner and main content landmark
        html.Main([
            dcc.Loading(
                id="loading",
                children=[
                    html.Div(id="company-info", className="mb-3", **{"aria-live": "polite"}),
                    html.Nav(
                        create_main_tabs(),
                        **{"aria-label": "Main analytics sections"}
                    ),
                    html.Div(id="tab-content")
                ],
                type="default",
                style={'backgroundColor': 'transparent'}
            ),
        ], id="main-content"),

        # Storage components for caching analysis results
        dcc.Store(id="financial-period-store", data="annual"),
        dcc.Store(id='financial-data-store'),
        dcc.Store(id='analysis-data-store'),
        dcc.Store(id='active-tab-store', data='favorites-tab'),

        # Store for refreshing favorites after add/remove
        dcc.Store(id='favorites-refresh'),

        # Add periodic update interval (10 minutes = 600,000 ms)
        dcc.Interval(
            id='favorites-update-interval',
            interval=10 * 60 * 1000,  # 10 minutes
            n_intervals=0
        ),

        dcc.Interval(
            id='widget-ticker-interval',
            interval=10 * 1000,  # 30 seconds
            n_intervals=0
        ),

        # Storage for tracking updates
        dcc.Store(id='favorites-update-status', data={'last_update': None}),

        # Symbol Help Modal - SIMPLIFIED WITHOUT SEARCH
        dbc.Modal([
            dbc.ModalHeader([
                html.H2("📚 Stock Symbol Lookup Guide", className="h4", style={'color': '#00FF88'})
            ]),
            dbc.ModalBody([
                # Popular symbols section (moved to top)
                html.Div([
                    html.H3("💡 Popular Stock Symbols",
                            className="h5",
                            style={'color': '#FFD700', 'marginBottom': '20px', 'textAlign': 'center'}),
                    html.Div([
                        dbc.Row([
                            dbc.Col([
                                html.Strong("🏢 Tech Giants:", style={'color': '#00FF88'}),
                                html.Ul([
                                    html.Li("AAPL - Apple Inc.", style={'color': '#FFFFFF'}),  # ✅ WHITE TEXT
                                    html.Li("MSFT - Microsoft Corp.", style={'color': '#FFFFFF'}),
                                    html.Li("GOOGL - Alphabet Inc.", style={'color': '#FFFFFF'}),
                                    html.Li("AMZN - Amazon.com Inc.", style={'color': '#FFFFFF'}),
                                    html.Li("META - Meta Platforms", style={'color': '#FFFFFF'}),
                                    html.Li("TSLA - Tesla Inc.", style={'color': '#FFFFFF'}),
                                    html.Li("NFLX - Netflix Inc.", style={'color': '#FFFFFF'}),
                                    html.Li("NVDA - NVIDIA Corp.", style={'color': '#FFFFFF'})
                                ], style={'fontSize': '14px'})
                            ], width=6),
                            dbc.Col([
                                html.Strong("🏦 Finance & Others:", style={'color': '#00FF88'}),
                                html.Ul([
                                    html.Li("JPM - JPMorgan Chase", style={'color': '#FFFFFF'}),  # ✅ WHITE TEXT
                                    html.Li("BAC - Bank of America", style={'color': '#FFFFFF'}),
                                    html.Li("WMT - Walmart Inc.", style={'color': '#FFFFFF'}),
                                    html.Li("JNJ - Johnson & Johnson", style={'color': '#FFFFFF'}),
                                    html.Li("V - Visa Inc.", style={'color': '#FFFFFF'}),
                                    html.Li("PG - Procter & Gamble", style={'color': '#FFFFFF'}),
                                    html.Li("KO - Coca-Cola Co.", style={'color': '#FFFFFF'}),
                                    html.Li("DIS - Walt Disney Co.", style={'color': '#FFFFFF'})
                                ], style={'fontSize': '14px'})
                            ], width=6)
                        ])
                    ], style={'marginBottom': '30px'})
                ]),

                # Tips section (expanded) with FIXED COLORS
                html.Div([
                    html.H3("💯 Pro Tips & Guidelines",
                            className="h5",
                            style={'color': '#FFD700', 'marginBottom': '20px', 'textAlign': 'center'}),

                    dbc.Alert([
                        html.Strong("✅ Symbol Format Guidelines:", style={'color': '#00FF88'}), html.Br(),
                        html.Span("• Most US stocks: 1-5 letters (AAPL, MSFT, TSLA)", style={'color': '#FFFFFF'}),
                        html.Br(),
                        html.Span("• ETFs often end with numbers (QQQ, SPY)", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• International: Add exchange suffix (.L for London, .TO for Toronto)",
                                  style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Indices: Often start with ^ (^GSPC for S&P 500, ^VIX for VIX)",
                                  style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Crypto: Often end with -USD (BTC-USD, ETH-USD)", style={'color': '#FFFFFF'})
                    ], color="info",
                        style={'backgroundColor': 'rgba(59, 130, 246, 0.3)', 'border': '2px solid #3B82F6',
                               'marginBottom': '20px', 'color': '#FFFFFF'}),  # ✅ EXPLICIT WHITE TEXT

                    dbc.Alert([
                        html.Strong("🔍 Where to Find Symbols:", style={'color': '#FFD700'}), html.Br(),
                        html.Span("• Yahoo Finance: finance.yahoo.com", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Google Finance: google.com/finance", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Company investor relations pages", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• SEC EDGAR database: sec.gov/edgar", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Exchange websites (NYSE, NASDAQ)", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Financial news websites (Bloomberg, Reuters)", style={'color': '#FFFFFF'})
                    ], color="warning",
                        style={'backgroundColor': 'rgba(245, 158, 11, 0.3)', 'border': '2px solid #F59E0B',
                               'marginBottom': '20px', 'color': '#FFFFFF'}),  # ✅ EXPLICIT WHITE TEXT

                    dbc.Alert([
                        html.Strong("⚠️ Common Mistakes to Avoid:", style={'color': '#FF6B6B'}), html.Br(),
                        html.Span("• APPL ❌ → AAPL ✅ (Apple)", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• GOGL ❌ → GOOGL ✅ (Alphabet/Google)", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• FB ❌ → META ✅ (Meta Platforms - changed ticker)", style={'color': '#FFFFFF'}),
                        html.Br(),
                        html.Span("• Don't use company names, use ticker symbols", style={'color': '#FFFFFF'}),
                        html.Br(),
                        html.Span("• Check for recent ticker changes or company mergers", style={'color': '#FFFFFF'})
                    ], color="danger",
                        style={'backgroundColor': 'rgba(239, 68, 68, 0.3)', 'border': '2px solid #EF4444',
                               'marginBottom': '20px', 'color': '#FFFFFF'}),  # ✅ EXPLICIT WHITE TEXT

                    dbc.Alert([
                        html.Strong("🌍 International Markets:", style={'color': '#c4b5fd'}), html.Br(),
                        html.Span("• London Stock Exchange: Add .L (SHEL.L for Shell)", style={'color': '#FFFFFF'}),
                        html.Br(),
                        html.Span("• Toronto Stock Exchange: Add .TO (SHOP.TO)", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Frankfurt: Add .DE or .F", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Tokyo: Add .T", style={'color': '#FFFFFF'}), html.Br(),
                        html.Span("• Always check the specific exchange requirements", style={'color': '#FFFFFF'})
                    ], color="secondary",
                        style={'backgroundColor': 'rgba(139, 92, 246, 0.3)', 'border': '2px solid #8B5CF6',
                               'color': '#FFFFFF'})  # ✅ EXPLICIT WHITE TEXT
                ])
            ]),
            dbc.ModalFooter([
                dbc.Button("Close", id="close-symbol-help", color="secondary", size="lg")
            ])
        ],
            id="symbol-help-modal",
            is_open=False,
            backdrop=True,
            scrollable=True,
            size="lg"
        ),

        # Modal for adding stock to favorites
        dbc.Modal(
            [
                dbc.ModalHeader([
                    html.Div([
                        html.I(className="fas fa-star me-2", style={'color': '#00FF88'}),
                        html.H2("Add Stock to Favorites", className="h4 mb-0",
                                style={'color': '#00FF88', 'fontWeight': '600'})
                    ], className="d-flex align-items-center")
                ], style={'background': 'linear-gradient(135deg, #1a1f1e 0%, #0e1117 100%)', 'border': 'none'}),

                dbc.ModalBody([
                    html.Div([
                        # Favorite List Selection Section
                        html.Div([
                            html.Div([
                                html.I(className="fas fa-list me-2", style={'color': '#00FF88'}),
                                html.Label("Select Favorite List",
                                           htmlFor="dropdown-fav-lists",
                                           style={'color': '#e2ffe7', 'fontWeight': '500', 'fontSize': '1.1rem'})
                            ], className="d-flex align-items-center mb-2"),
                            dbc.Select(
                                id="dropdown-fav-lists",
                                placeholder="Choose an existing list...",
                                options=[],
                                class_name="custom-select-accessible",
                                style={
                                    'backgroundColor': '#1e2126',
                                    'color': '#FFFFFF',
                                    'border': '1px solid #00FF88',
                                    'height': '40px'
                                }
                            )
                        ], className="mb-4"),

                        # Divider
                        html.Hr(style={'border': '1px solid #00FF88', 'opacity': '0.3', 'margin': '1.5rem 0'}),

                        # Create New List Section
                        html.Div([
                            html.Div([
                                html.I(className="fas fa-plus-circle me-2", style={'color': '#00FF88'}),
                                html.Label("Create New List",
                                           htmlFor="input-new-fav-list",
                                           style={'color': '#e2ffe7', 'fontWeight': '500', 'fontSize': '1.1rem'})
                            ], className="d-flex align-items-center mb-2"),
                            dbc.Input(
                                id="input-new-fav-list",
                                placeholder="Enter new list name...",
                                className="custom-input"
                            )
                        ])
                    ], style={'padding': '1rem'})
                ], style={'background': 'linear-gradient(135deg, #1e2126 0%, #161b1a 100%)', 'border': 'none'}),

                dbc.ModalFooter([
                    dbc.Button([
                        html.I(className="fas fa-check me-2"),
                        "Add to Favorites"
                    ],
                        id="btn-confirm-add-favorite",
                        className="custom-btn-primary me-2"
                    ),
                    dbc.Button([
                        html.I(className="fas fa-times me-2"),
                        "Cancel"
                    ],
                        id="btn-close-add-favorite",
                        className="custom-btn-secondary"
                    )
                ], style={'background': 'linear-gradient(135deg, #1a1f1e 0%, #0e1117 100%)', 'border': 'none'})
            ],
            id="modal-add-favorite",
            is_open=False,
            backdrop=True,
            keyboard=True,
            className="custom-modal"
        )

    ], fluid=True, style={'backgroundColor': '#0e1117', 'minHeight': '100vh', 'color': 'white'})


def create_time_location_card():
    # This renders a card with current time and location (basic example)
    return html.Div([
        dbc.Card([
            dbc.CardBody([
                html.Div(id="live-time", style={
                    'fontWeight': 'bold',
                    'fontSize': '1.25rem',
                    'color': 'white',
                    'textAlign': 'center'
                }),
                html.Div(id="location-info", style={
                    'fontSize': '1.25rem',
                    'color': '#FFD700',
                    'textAlign': 'center',
                    'fontWeight': 'bold',
                })
            ], style={'padding': '8px', 'height': '60px', 'display': 'flex', 'flexDirection': 'column', 'justifyContent': 'center'})
        ], style={
            'backgroundColor': '#161b1a',
            'border': '2px solid #00FF88',
            'borderRadius': '8px',
            'height': '75px',
            'minWidth': '140px',
            'boxShadow': '0 2px 8px rgba(0,255,136,0.15)'
        })
    ], style={'display': 'flex', 'alignItems': 'center', 'marginLeft': '15px'})

def create_input_section():
    return dbc.Card([
        dbc.CardBody([
            html.Div([
                # Stock Symbol Input
                html.Div([
                    dbc.Label("Stock Symbol:",
                              html_for="stock-symbol",
                              style={'fontWeight': 'bold', 'color': '#DDDDDD', 'marginBottom': '5px'}),
                    dbc.Input(
                        id="stock-symbol",
                        placeholder="e.g., AAPL, MSFT",
                        value="AAPL",
                        style={
                            'backgroundColor': '#1e2126',
                            'border': '1px solid #444',
                            'color': 'white',
                            'height': '40px'
                        }
                    )
                ], style={'flex': '1 1 180px', 'minWidth': '150px', 'maxWidth': '240px'}),

                # Time Period Dropdown
                html.Div([
                    dbc.Label("Time Period:",
                              html_for="period-dropdown",
                              style={'fontWeight': 'bold', 'color': '#DDDDDD', 'marginBottom': '5px'}),
                    dbc.Select(
                        id="period-dropdown",
                        options=[
                            {'label': '1 Month', 'value': '1mo'},
                            {'label': '3 Months', 'value': '3mo'},
                            {'label': '6 Months', 'value': '6mo'},
                            {'label': '1 Year', 'value': '1y'},
                            {'label': '2 Years', 'value': '2y'},
                            {'label': '5 Years', 'value': '5y'},
                            {'label': 'Max', 'value': 'max'}
                        ],
                        value='1y',
                        style={
                            'backgroundColor': '#1e2126',
                            'color': '#FFFFFF',
                            'border': '1px solid #4b5563',
                            'height': '40px'
                        }
                    )
                ], style={'flex': '1 1 150px', 'minWidth': '140px', 'maxWidth': '200px'}),

                # Buttons Container
                html.Div([
                    dbc.Button(
                        "Add to Favorites",
                        id="btn-add-favorite",
                        color="warning",
                        n_clicks=0,
                        style={
                            'fontWeight': 'bold',
                            'height': '40px',
                            'backgroundColor': '#FFD700',
                            'borderColor': '#00FF88',
                            'color': '#000000',
                            'minWidth': '150px',
                            'fontSize': '0.9rem',
                            'whiteSpace': 'nowrap'
                        }
                    ),
                    dbc.Button(
                        "🔍 Analyze",
                        id="analyze-button",
                        color="success",
                        style={
                            'fontWeight': 'bold',
                            'height': '40px',
                            'backgroundColor': '#157347',
                            'borderColor': '#00FF88',
                            'color': '#FFFFFF',
                            'minWidth': '120px',
                            'whiteSpace': 'nowrap'
                        }
                    )
                ], style={
                    'display': 'flex',
                    'alignItems': 'flex-end',
                    'flexWrap': 'wrap',
                    'gap': '10px',
                    'flex': '1 1 auto'
                }),

                # Add Time/Location Card at the end
                create_time_location_card()
            ], style={
                'display': 'flex',
                'flexWrap': 'wrap',
                'alignItems': 'flex-end',
                'gap': '12px',
                'width': '100%'
            })
        ], style={'padding': '15px'})
    ],
        className="mb-4",
        style={
            'backgroundColor': '#1e2126',
            'border': '3px solid #00FF88',  # Bright green border
            'borderRadius': '8px',
            'boxShadow': '0 4px 8px rgba(0, 255, 136, 0.2)'  # Green glow effect
        })



def create_stats_card_grid(info, data, symbol=None):
    """Create stats card grid with currency awareness - FIXED"""

    # ✅ DETECT UK STOCK
    is_uk = is_uk_stock(symbol) if symbol else False

    if is_uk:
        print(f"🔄 Creating UK stats card grid for {symbol}")
        # Validate data first
        validated_info = validate_uk_stock_data(info, symbol)
        stats = create_uk_stats_card_grid(validated_info, data)
    else:
        stats = create_us_stats_card_grid(info, data)

    # Rest of your card creation logic remains the same
    cards = []
    for i, stat in enumerate(stats):
        card = make_card(stat)
        cards.append(dbc.Col([card], width=2, className="mb-2", style={'padding': '0 2px'}))

    return html.Div([
        dbc.Row(cards, className="justify-content-center align-items-stretch",
                style={'margin': '0', 'width': '100%'})
    ], className="stats-section")


def create_us_stats_card_grid(info, data):
    def safe_stat(d, key):
        val = d.get(key)
        if val is None or val == "" or (
                isinstance(val, (int, float)) and (val == 0 or (isinstance(val, float) and np.isnan(val)))):
            return "N/A"
        return val

    def format_value(value, value_type='number'):
        if value in [None, "N/A"]:
            return "N/A"
        try:
            if value_type == 'market_cap':
                value = float(value)
                if value >= 1_000_000_000_000:
                    return f"{value / 1_000_000_000_000:.2f}T"
                elif value >= 1_000_000_000:
                    return f"{value / 1_000_000_000:.2f}B"
                elif value >= 1_000_000:
                    return f"{value / 1_000_000:.2f}M"
                else:
                    return f"{int(value):,}"
            if value_type == 'percent':
                value = float(value)
                return f"{value * 100:.2f}%" if abs(value) < 1 else f"{value:.2f}%"
            return f"{float(value):,.2f}"
        except Exception:
            return "N/A"

    # Extract data safely
    market_cap = safe_stat(info, 'marketCap')
    day_volume = safe_stat(info, 'volume')
    avg_volume = safe_stat(info, 'averageVolume')
    week_52_high = safe_stat(info, 'fiftyTwoWeekHigh')
    week_52_low = safe_stat(info, 'fiftyTwoWeekLow')
    day_high = safe_stat(info, 'dayHigh')
    day_low = safe_stat(info, 'dayLow')

    stats = [
        {"title": "52 Week High", "value": format_value(week_52_high)},
        {"title": "Market Cap", "value": format_value(market_cap, "market_cap")},
        {"title": "Day High", "value": format_value(day_high)},
        {"title": "Day Low", "value": format_value(day_low)},
        {"title": "Volume", "value": [
            html.Span(format_value(day_volume)),
            html.Br(),
            html.Span(f"(Avg: {format_value(avg_volume)})", style={"fontSize": "0.8rem"})
        ]},
        {"title": "52 Week Low", "value": format_value(week_52_low)},
    ]

    return stats




def create_summary_layout(company_info_dict, data, period, symbol, financial_data=None, is_uk_stock=False):
    """Create summary layout with UK support"""

    # Create the lazy-loading toggle card for summary chart
    summary_chart_toggle_card = dbc.Card([
        dbc.CardHeader([
            dbc.Row([
                dbc.Col([
                    html.H2([
                        "📈", " ", "Price Movement Chart"
                    ], className="h6 mb-0", style={'color': 'white'}),
                    html.Small(f"Priority: High | Period: {period}",
                               style={'color': '#00FF88'})
                ], xs=12, md=8),
                dbc.Col([
                    dbc.ButtonGroup([
                        dbc.Button([html.Span("📊", **{"aria-hidden": "true"}), html.Span("Load Price Chart", className="visually-hidden")],
                                   id="summary-chart-load-btn",
                                   color="success", size="sm", outline=True,
                                   title="Load Price Chart"),
                        dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span("Minimize Price Chart", className="visually-hidden")],
                                   id="summary-chart-minimize-btn",
                                   color="warning", size="sm", outline=True,
                                   title="Minimize", disabled=True),
                        dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span("Close Price Chart", className="visually-hidden")],
                                   id="summary-chart-close-btn",
                                   color="danger", size="sm", outline=True,
                                   title="Close Chart", disabled=True)
                    ], size="sm")
                ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
            ])
        ]),
        dbc.Collapse([
            dbc.CardBody([
                # Time buttons section
                html.Div([
                    dbc.ButtonGroup([
                        dbc.Button("1D", id="summary-1d", n_clicks=0, color="secondary", outline=True, size="sm"),
                        dbc.Button("5D", id="summary-5d", n_clicks=0, color="secondary", outline=True, size="sm"),
                        dbc.Button("1M", id="summary-1m", n_clicks=0, color="secondary", outline=True, size="sm"),
                        dbc.Button("6M", id="summary-6m", n_clicks=0, color="secondary", outline=True, size="sm"),
                        dbc.Button("1Y", id="summary-1y", n_clicks=0, color="primary", outline=False, size="sm"),
                        dbc.Button("5Y", id="summary-5y", n_clicks=0, color="secondary", outline=True, size="sm"),
                        dbc.Button("Max", id="summary-max", n_clicks=0, color="secondary", outline=True, size="sm"),
                    ], className="mb-3")
                ], id="summary-time-buttons"),

                # Performance display
                html.Div(id='summary-performance-display', className="mt-2 mb-2"),

                # Chart container
                dcc.Loading([
                    html.Div(id="summary-chart-content",
                             style={'minHeight': '450px'})
                ], type="default")
            ])
        ], id="summary-chart-collapse", is_open=False)
    ], className="mb-3", style={
        'backgroundColor': '#1e2126',
        'border': '1px solid #00FF88',
        'borderRadius': '8px'
    })

    # Create lazy-loading toggle card for Enhanced Intrinsic Value
    intrinsic_value_toggle_card = dbc.Card([
        dbc.CardHeader([
            dbc.Row([
                dbc.Col([
                    html.H2([
                        "💎", " ", "Enhanced Intrinsic Value Analysis"
                    ], className="h6 mb-0", style={'color': 'white'}),
                    html.Small("Priority: Medium | DCF + Relative Valuation",
                             style={'color': '#FFB84D'})
                ], xs=12, md=8),
                dbc.Col([
                    dbc.ButtonGroup([
                        dbc.Button([html.Span("💰", **{"aria-hidden": "true"}), html.Span("Load Intrinsic Value Analysis", className="visually-hidden")],
                                 id="intrinsic-value-load-btn",
                                 color="success", size="sm", outline=True,
                                 title="Load Valuation Analysis"),
                        dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span("Minimize Intrinsic Value Analysis", className="visually-hidden")],
                                 id="intrinsic-value-minimize-btn",
                                 color="warning", size="sm", outline=True,
                                 title="Minimize", disabled=True),
                        dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span("Close Intrinsic Value Analysis", className="visually-hidden")],
                                 id="intrinsic-value-close-btn",
                                 color="danger", size="sm", outline=True,
                                 title="Close Analysis", disabled=True)
                    ], size="sm")
                ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
            ])
        ]),
        dbc.Collapse([
            dbc.CardBody([
                dcc.Loading([
                    html.Div(id="intrinsic-value-content",
                           style={'minHeight': '500px'})
                ], type="default")
            ])
        ], id="intrinsic-value-collapse", is_open=False)
    ], className="mb-3", style={
        'backgroundColor': '#1e2126',
        'border': '1px solid #FFB84D',
        'borderRadius': '8px'
    })

    # NEW LAYOUT: Full-width cards section at the top
    full_width_cards_section = dbc.Card(
        dbc.CardBody([
            html.Div(
                id="stats-cards-container",
                children=[
                    create_stats_card_grid(company_info_dict, data, symbol),
                    dcc.Interval(id="stats-cards-interval", interval=120 * 1000, n_intervals=0)
                ],
                style={
                    "width": "100%",
                    "display": "flex",
                    "justifyContent": "center",
                    "alignItems": "center",
                    "backgroundColor": "#1e2126",
                    "padding": "5px"
                }
            )
        ], style={'backgroundColor': '#1e2126', 'border': 'none', 'padding': '20px'}),
        style={
            'border': '3px solid #00FF88',
            'borderRadius': '12px',
            'width': '100%',
            'marginBottom': '20px'
        }
    )

    # UPDATED LAYOUT STRUCTURE
    layout_children = [
        # NEW: Full-width cards section at the top
        dbc.Row([
            dbc.Col(
                full_width_cards_section,
                width=12  # Full width
            )
        ], className="mb-4"),

        # Chart section (now below cards and full width)
        dbc.Row([
            dbc.Col(
                summary_chart_toggle_card,
                width=12  # Full width
            )
        ], className="mb-4"),

        # Intrinsic value section (unchanged)
        dbc.Row([
            dbc.Col(
                intrinsic_value_toggle_card,
                width=12  # Full width
            )
        ]),

        # Data storage components remain the same
        dcc.Store(id='summary-chart-data-store', data={
            'data': data.to_dict('records') if hasattr(data, 'to_dict') else {},
            'data_index': data.index.astype(str).tolist() if hasattr(data, 'index') else [],
            'period': period,
            'symbol': symbol,
            'previous_close': data['Close'].iloc[-2] if len(data) >= 2 else None
        }),

        dcc.Store(id='intrinsic-value-data-store', data={
            'symbol': symbol,
            'info': company_info_dict,
            'data': data.to_dict('records') if hasattr(data, 'to_dict') else {},
            'data_index': data.index.astype(str).tolist() if hasattr(data, 'index') else []
        }),
    ]

    return html.Div(layout_children)

















def create_overall_trend_indicator(financial_data):
    """Create an overall trend visualization"""
    try:
        revenues = financial_data.get('revenue', [])
        if len(revenues) < 3:
            return html.Div("Insufficient data", style={'textAlign': 'center', 'color': '#c9d1d9'})

        # Create mini trend chart
        years = financial_data.get('years', list(range(len(revenues))))

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=years[-5:] if len(years) > 5 else years,
            y=revenues[-5:] if len(revenues) > 5 else revenues,
            mode='lines+markers',
            line=dict(color='#00FF88', width=3),
            marker=dict(color='#00FF88', size=6),
            name='Revenue Trend'
        ))

        fig.update_layout(
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            font={'color': "white"},
            margin=dict(l=20, r=20, t=30, b=20),
            height=140,
            showlegend=False,
            title=dict(
                text="📈 5-Year Trend",
                font=dict(size=14, color='white'),
                x=0.5,
                y=0.95
            ),
            xaxis=dict(
                showgrid=False,
                showticklabels=True,
                tickfont=dict(size=8, color='#888'),
                color='#888',
                dtick = 1,  # Force every tick to show
                tickmode = 'linear'
            ),
            yaxis=dict(
                showgrid=True,
                gridcolor='rgba(255,255,255,0.1)',
                showticklabels=False,
                color='#888'
            )
        )

        return dcc.Graph(
            figure=fig,
            config={'displayModeBar': False, 'staticPlot': True},
            style={'height': '140px'}
        )

    except Exception as e:
        return html.Div(f"Trend data unavailable", style={'textAlign': 'center', 'color': '#c9d1d9'})







def create_health_error_card(details=None):
    if details and 'error' in details:
        # Show the error somewhere, or log it
        pass
    """Create error card when health analysis fails"""
    return dbc.Card([
        dbc.CardBody([
            html.Div([
                html.H2([
                    html.Span("❌", style={'fontSize': '2rem', 'marginRight': '10px'}),
                    "Financial Health Analysis Unavailable"
                ], className="h4", style={'color': '#FF4444', 'textAlign': 'center'}),
                html.P(
                    "Unable to calculate financial health metrics. This may be due to insufficient data or analysis errors.",
                    style={'color': '#CCCCCC', 'textAlign': 'center', 'marginTop': '15px'})
            ])
        ])
    ], style={
        'backgroundColor': '#1e2126',
        'border': '2px solid #FF4444',
        'borderRadius': '12px',
        'margin': '20px 0'
    })

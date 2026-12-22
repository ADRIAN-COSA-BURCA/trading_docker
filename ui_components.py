# trading_modular/ui_components.py

from datetime import datetime
from dash import html, dcc
import dash_bootstrap_components as dbc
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
    calculate_comprehensive_financial_health_score
)
from uk_stock_utils import (
    is_uk_stock, format_uk_price, convert_uk_price,
    create_uk_stats_card_grid, validate_uk_stock_data
)

# NOTE: format_financial_value and get_growth_indicators are defined
# locally in this file — do NOT import from data_fetchers to avoid shadowing


# Helper function to create each card
def make_card(stat):
    """Create individual stat card with proper Bootstrap structure"""
    from dash import html
    import dash_bootstrap_components as dbc

    return dbc.Card([
        dbc.CardBody([
            html.Div(stat["title"], className="stat-title",
                    style={'color': '#1a1a1a', 'fontWeight': 'bold', 'fontSize': '0.9rem', 'marginBottom': '8px',
                           'textAlign': 'center'}),
            html.Div(stat["value"], className="stat-value",
                     style={'color': '#1a1a1a', 'fontWeight': '900', 'fontSize': '1.4rem', 'margin': '0',
                            'textAlign': 'center', 'lineHeight': '1.2'})
        ], className="stat-body", style={
            'padding': '15px',
            'textAlign': 'center',
            'width': '100%',
            'height': '100%',
            'display': 'flex',
            'flexDirection': 'column',
            'justifyContent': 'center',
            'alignItems': 'center'
        })
    ], className="stat-card", style={
        'height': '140px',
        'width': '100%',
        'minWidth': '180px',
        'border': '2px solid transparent',
        'borderRadius': '16px',
        'background': 'linear-gradient(135deg, #00ff88 0%, #22c55e 50%, #10b981 100%)',
        'position': 'relative',
        'overflow': 'hidden',
        'cursor': 'pointer',
        'transition': 'all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275)',
        'display': 'flex',
        'flexDirection': 'column',
        'justifyContent': 'center',
        'alignItems': 'center'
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


def create_intrinsic_value_card(symbol, info):
    """
    Create an enhanced UI card with improved visual design and layout - WITH UK SUPPORT
    """
    try:
        # ✅ UK STOCK DETECTION AND CONVERSION
        is_uk = is_uk_stock(symbol)

        # FIXED: Don't convert info prices if they're already converted
        if is_uk:
            print(f"🔄 Processing UK intrinsic value for {symbol}")
            current_price_raw = info.get('currentPrice') or info.get('previousClose') or 0

            if current_price_raw > 50:  # Likely still in pence
                # Create a copy to avoid modifying original
                info_converted = info.copy()
                # Convert all price fields in info
                price_fields = ['currentPrice', 'previousClose', 'dayHigh', 'dayLow',
                                'fiftyTwoWeekHigh', 'fiftyTwoWeekLow']
                for field in price_fields:
                    if field in info_converted and info_converted[field] is not None:
                        info_converted[field] = convert_uk_price(info_converted[field])

                ticker = yf.Ticker(symbol)
                vals = calculate_intrinsic_value_yfinance(info_converted, ticker)
                price_for_display = info_converted.get('currentPrice', 0)
            else:  # Already converted to pounds
                print("✅ Prices already in pounds, no conversion needed")
                info_converted = info  # ✅ FIX: Assign info_converted
                ticker = yf.Ticker(symbol)
                vals = calculate_intrinsic_value_yfinance(info, ticker)
                price_for_display = current_price_raw
        else:
            info_converted = info  # ✅ FIX: Also assign for non-UK stocks
            ticker = yf.Ticker(symbol)
            vals = calculate_intrinsic_value_yfinance(info, ticker)
            price_for_display = info.get('currentPrice', 0)

    except Exception as e:
        print(f"Error calculating intrinsic value for {symbol}: {e}")
        vals = None
        price_for_display = 0

    if not vals:
        return dbc.Card(
            dbc.CardBody([
                html.H2("Enhanced Intrinsic Value", className="intrinsic-label h5"),
                html.Div("Insufficient data for comprehensive valuation analysis.",
                         className="error-message")
            ]), className="intrinsic-value-card"
        )

    def create_enhanced_scenario_card(title, vdict, scenario_color):
        """Create beautifully designed scenario cards with better spacing"""
        dcf = vdict.get("dcf")
        rel = vdict.get("relative")
        intrinsic = vdict.get("intrinsic")
        currency_symbol = "£" if is_uk else "$"

        # Enhanced value display cards
        value_cards = html.Div([
            # DCF Value Card
            html.Div([
                html.Div([
                    html.Div("DCF VALUE", style={
                        'color': '#FFFFFF',
                        'fontSize': '0.9rem',
                        'fontWeight': 'bold',
                        'marginBottom': '8px',
                        'textAlign': 'center',
                        'letterSpacing': '1px'
                    }),
                    html.Div(f"{currency_symbol}{dcf:,.2f}" if dcf else "N/A", style={
                        'color': scenario_color,
                        'fontSize': '2.2rem',
                        'fontWeight': '900',
                        'margin': '0',
                        'textAlign': 'center',
                        'textShadow': f'0 0 20px {scenario_color}40'
                    })
                ], style={
                    'background': f'linear-gradient(135deg, {scenario_color}15, {scenario_color}05)',
                    'border': f'2px solid {scenario_color}60',
                    'borderRadius': '16px',
                    'padding': '20px',
                    'textAlign': 'center',
                    'height': '120px',
                    'display': 'flex',
                    'flexDirection': 'column',
                    'justifyContent': 'center',
                    'boxShadow': f'0 8px 25px {scenario_color}20',
                    'transition': 'all 0.3s ease'
                })
            ], style={'flex': '1', 'marginRight': '15px'}),

            # Relative Value Card
            html.Div([
                html.Div([
                    html.Div("RELATIVE VALUE", style={
                        'color': '#FFFFFF',
                        'fontSize': '0.9rem',
                        'fontWeight': 'bold',
                        'marginBottom': '8px',
                        'textAlign': 'center',
                        'letterSpacing': '1px'
                    }),
                    html.Div(f"{currency_symbol}{rel:,.2f}" if rel else "N/A", style={
                        'color': scenario_color,
                        'fontSize': '2.2rem',
                        'fontWeight': '900',
                        'margin': '0',
                        'textAlign': 'center',
                        'textShadow': f'0 0 20px {scenario_color}40'
                    })
                ], style={
                    'background': f'linear-gradient(135deg, {scenario_color}15, {scenario_color}05)',
                    'border': f'2px solid {scenario_color}60',
                    'borderRadius': '16px',
                    'padding': '20px',
                    'textAlign': 'center',
                    'height': '120px',
                    'display': 'flex',
                    'flexDirection': 'column',
                    'justifyContent': 'center',
                    'boxShadow': f'0 8px 25px {scenario_color}20',
                    'transition': 'all 0.3s ease'
                })
            ], style={'flex': '1', 'margin': '0 7.5px'}),

            # Blended Value Card (Highlighted)
            html.Div([
                html.Div([
                    html.Div("BLENDED VALUE", style={
                        'color': '#0e1117' if scenario_color == '#00FF88' else '#FFFFFF',
                        'fontSize': '0.9rem',
                        'fontWeight': 'bold',
                        'marginBottom': '8px',
                        'textAlign': 'center',
                        'letterSpacing': '1px'
                    }),
                    html.Div(f"{currency_symbol}{intrinsic:,.2f}" if intrinsic else "N/A", style={
                        'color': '#0e1117' if scenario_color == '#00FF88' else '#FFFFFF',
                        'fontSize': '2.2rem',
                        'fontWeight': '900',
                        'margin': '0',
                        'textAlign': 'center'
                    })
                ], style={
                    'background': f'linear-gradient(135deg, {scenario_color}, {scenario_color}cc)',
                    'border': '3px solid #FFFFFF',
                    'borderRadius': '16px',
                    'padding': '20px',
                    'textAlign': 'center',
                    'minHeight': '120px',
                    'display': 'flex',
                    'flexDirection': 'column',
                    'justifyContent': 'center',
                    'boxShadow': f'0 12px 35px {scenario_color}30, 0 0 0 2px #FFFFFF20',
                    'transition': 'all 0.3s ease'
                })
            ], style={'flex': '1 1 200px'})

        ], style={
            'display': 'flex',
            'flexWrap': 'wrap',
            'gap': '15px',
            'alignItems': 'stretch',
            'marginTop': '25px'
        })

        # Main scenario container
        return html.Div([
            # Scenario title with enhanced styling
            html.Div([
                html.H3(title, style={
                    'color': scenario_color,
                    'fontSize': '1.8rem',
                    'fontWeight': 'bold',
                    'textAlign': 'center',
                    'margin': '0',
                    'textShadow': f'0 0 15px {scenario_color}60',
                    'letterSpacing': '2px'
                })
            ], style={
                'padding': '20px',
                'background': f'linear-gradient(90deg, transparent, {scenario_color}20, transparent)',
                'borderRadius': '12px',
                'marginBottom': '15px'
            }),

            # Value cards
            value_cards

        ], style={
            'background': f'linear-gradient(135deg, {scenario_color}08 0%, transparent 50%, {scenario_color}08 100%)',
            'border': f'2px solid {scenario_color}40',
            'borderRadius': '20px',
            'padding': '30px',
            'marginBottom': '30px',
            'position': 'relative',
            'overflow': 'hidden',
            'boxShadow': f'0 15px 40px {scenario_color}15',
            'transition': 'all 0.4s ease'
        })

    # Calculate status and colors
    price = info_converted.get("currentPrice") if is_uk else info.get("currentPrice")
    base = vals.get("base", {}).get("intrinsic")
    confidence_range = vals.get("confidence_range", 100)

    # Status determination
    if base and price:
        diff_pct = ((base - price) / price * 100)
        if abs(diff_pct) < 5:
            status = "FAIRLY VALUED"
            status_color = "#f39c12"
            status_bg = "rgba(243, 156, 18, 0.15)"
        elif diff_pct > 20:
            status = "UNDERVALUED"
            status_color = "#00FF88"
            status_bg = "rgba(0, 255, 136, 0.15)"
        elif diff_pct > 0:
            status = "SLIGHTLY UNDERVALUED"
            status_color = "#2ecc71"
            status_bg = "rgba(46, 204, 113, 0.15)"
        elif diff_pct < -20:
            status = "OVERVALUED"
            status_color = "#e74c3c"
            status_bg = "rgba(231, 76, 60, 0.15)"
        else:
            status = "SLIGHTLY OVERVALUED"
            status_color = "#e67e22"
            status_bg = "rgba(230, 126, 34, 0.15)"
    else:
        diff_pct = 0
        status = "INSUFFICIENT DATA"
        status_color = "#95a5a6"
        status_bg = "rgba(149, 165, 166, 0.15)"

    # Main card structure with ENHANCED HEADER
    return dbc.Card([
        dbc.CardBody([
            # ENHANCED HEADER SECTION - Distributed Layout
            html.Div([
                # Main Title Row
                html.Div([
                    html.Div([
                        html.I(className="fas fa-chart-line", **{"aria-hidden": "true"}, style={
                            'fontSize': '3rem',
                            'color': '#00FF88',
                            'marginRight': '20px',
                            'textShadow': '0 0 20px #00FF8860'
                        }),
                        html.H2("Enhanced Intrinsic Value Analysis", style={
                            'color': '#FFFFFF',
                            'fontSize': '2.5rem',
                            'fontWeight': 'bold',
                            'margin': '0',
                            'textShadow': '0 0 25px #00FF8860',
                            'display': 'inline-block'
                        }),
                        html.P(
                            "Illustrative estimate only — not financial advice.",
                            style={'color': '#e2e8f0', 'fontSize': '0.95rem', 'margin': '6px 0 0 14px'}
                        )
                    ], style={
                        'display': 'flex',
                        'alignItems': 'center',
                        'justifyContent': 'center',
                        'marginBottom': '40px'
                    })
                ]),

                # Three-Column Information Layout
                html.Div([
                    # Left Column - Symbol
                    html.Div([
                        html.Div([
                            html.I(className="fas fa-building", style={
                                'fontSize': '2rem',
                                'color': '#00FF88',
                                'marginBottom': '15px'
                            }),
                            html.H3("SYMBOL", style={
                                'color': '#CCCCCC',
                                'fontSize': '0.9rem',
                                'fontWeight': 'bold',
                                'letterSpacing': '2px',
                                'marginBottom': '10px'
                            }),
                            html.H2(f"{symbol.upper()}", style={
                                'color': '#00FF88',
                                'fontSize': '2.5rem',
                                'fontWeight': '900',
                                'margin': '0',
                                'textShadow': '0 0 20px #00FF8860'
                            })
                        ], style={
                            'background': 'linear-gradient(135deg, rgba(0, 255, 136, 0.1), rgba(0, 255, 136, 0.05))',
                            'border': '2px solid rgba(0, 255, 136, 0.3)',
                            'borderRadius': '20px',
                            'padding': '30px',
                            'textAlign': 'center',
                            'height': '180px',
                            'display': 'flex',
                            'flexDirection': 'column',
                            'justifyContent': 'center',
                            'transition': 'all 0.3s ease',
                            'cursor': 'pointer'
                        })
                    ], style={'flex': '1', 'marginRight': '20px'}),

                    # Center Column - Current Price
                    html.Div([
                        html.Div([
                            html.I(className="fas fa-pound-sign" if is_uk else "fas fa-dollar-sign", style={
                                'fontSize': '2rem',
                                'color': '#FFD700',
                                'marginBottom': '15px'
                            }),
                            html.H3("CURRENT PRICE", style={
                                'color': '#CCCCCC',
                                'fontSize': '0.9rem',
                                'fontWeight': 'bold',
                                'letterSpacing': '2px',
                                'marginBottom': '10px'
                            }),
                            html.H2(
                                f"£{price_for_display:.4f}" if is_uk and price_for_display else f"${price_for_display:.2f}" if price_for_display else "N/A",
                                style={
                                    'color': '#FFD700',
                                    'fontSize': '2.5rem',
                                    'fontWeight': '900',
                                    'margin': '0',
                                    'textShadow': '0 0 20px #FFD70060'
                                })
                        ], style={
                            'background': 'linear-gradient(135deg, rgba(255, 215, 0, 0.1), rgba(255, 215, 0, 0.05))',
                            'border': '2px solid rgba(255, 215, 0, 0.3)',
                            'borderRadius': '20px',
                            'padding': '30px',
                            'textAlign': 'center',
                            'height': '180px',
                            'display': 'flex',
                            'flexDirection': 'column',
                            'justifyContent': 'center',
                            'transition': 'all 0.3s ease',
                            'cursor': 'pointer',
                            'transform': 'scale(1.05)',  # Slightly larger to emphasize
                            'boxShadow': '0 15px 40px rgba(255, 215, 0, 0.2)'
                        })
                    ], style={'flex': '1', 'margin': '0 10px'}),

                    # Right Column - Valuation Status
                    html.Div([
                        html.Div([
                            html.I(className="fas fa-balance-scale", style={
                                'fontSize': '2rem',
                                'color': status_color,
                                'marginBottom': '15px'
                            }),
                            html.H3("VALUATION STATUS", style={
                                'color': '#CCCCCC',
                                'fontSize': '0.9rem',
                                'fontWeight': 'bold',
                                'letterSpacing': '2px',
                                'marginBottom': '10px'
                            }),
                            html.H2(status, style={
                                'color': status_color,
                                'fontSize': '1.4rem',
                                'fontWeight': '900',
                                'margin': '0',
                                'textShadow': f'0 0 20px {status_color}60',
                                'lineHeight': '1.2'
                            })
                        ], style={
                            'background': f'linear-gradient(135deg, {status_color}15, {status_color}05)',
                            'border': f'2px solid {status_color}40',
                            'borderRadius': '20px',
                            'padding': '30px',
                            'textAlign': 'center',
                            'height': '180px',
                            'display': 'flex',
                            'flexDirection': 'column',
                            'justifyContent': 'center',
                            'transition': 'all 0.3s ease',
                            'cursor': 'pointer'
                        })
                    ], style={'flex': '1', 'marginLeft': '20px'})

                ], style={
                    'display': 'flex',
                    'gap': '0px',
                    'alignItems': 'stretch',
                    'marginBottom': '50px'
                }),

                # Additional Info Row
                html.Div([
                    html.Div([
                        html.I(className="fas fa-info-circle", style={
                            'fontSize': '1.2rem',
                            'color': '#00FF88',
                            'marginRight': '10px'
                        }),
                        html.Span(f"Analysis confidence: {confidence_range}% | ", style={
                            'color': '#CCCCCC',
                            'fontSize': '1rem'
                        }),
                        html.Span(f"Price differential: {diff_pct:+.1f}%", style={
                            'color': status_color,
                            'fontSize': '1rem',
                            'fontWeight': 'bold'
                        })
                    ], style={
                        'background': 'rgba(0, 255, 136, 0.05)',
                        'border': '1px solid rgba(0, 255, 136, 0.2)',
                        'borderRadius': '25px',
                        'padding': '15px 25px',
                        'display': 'flex',
                        'alignItems': 'center',
                        'justifyContent': 'center',
                        'maxWidth': '600px',
                        'margin': '0 auto'
                    })
                ])

            ], style={'marginBottom': '50px'}),

            # Enhanced Scenario Analysis Section
            html.Div([
                html.H2("Scenario Analysis", style={
                    'color': '#FFFFFF',
                    'fontSize': '2rem',
                    'fontWeight': 'bold',
                    'textAlign': 'center',
                    'marginBottom': '40px',
                    'textShadow': '0 0 20px #00FF8840'
                }),

                # Scenario cards with WCAG AA accessible contrast colors
                create_enhanced_scenario_card("WORST CASE", vals["worst"], "#c81e1e"),
                create_enhanced_scenario_card("BASE CASE", vals["base"], "#00FF88"),
                create_enhanced_scenario_card("BEST CASE", vals["best"], "#60a5fa"),

            ], style={'marginTop': '30px'})

        ], style={'padding': '40px'})
    ], style={
        'background': 'linear-gradient(135deg, #0a0f0a 0%, #1a2e1a 50%, #0d1f0d 100%)',
        'border': '3px solid #00FF88',
        'borderRadius': '25px',
        'boxShadow': '0 25px 70px rgba(0, 255, 136, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.1)',
        'position': 'relative',
        'overflow': 'hidden',
        'marginTop': '40px',
        'minHeight': '600px'
    })


def build_news_feed():
    headlines = fetch_headlines()
    rows = []
    # Group headlines into rows, 2 per row
    for i in range(0, len(headlines), 3):
        cards = []
        for h in headlines[i:i+3]:
            cards.append(
                html.Div([
                    html.Img(
                        src='/assets/worldnews.png',
                        alt='',
                        style={
                            "width": "120px", "height": "120px",
                            "objectFit": "cover",
                            "borderRadius": "16px",
                            "marginRight": "16px",
                            "flexShrink": "0"
                        }
                    ),
                    html.Div([
                        html.A(
                            h["title"], href=h["link"], target="_blank",
                            rel="noopener noreferrer",
                            style={
                                "fontWeight": "bold",
                                "color": "#111827",
                                "fontSize": "1.15rem",
                                "textDecoration": "underline"
                            }
                        ),
                        html.Div(
                            f"({h['source']})" +
                            (f" · {h.get('published', '')}" if 'published' in h and h['published'] else ""),
                            style={"fontSize": "14px", "color": "#1f2937", "marginTop": "8px"}
                        ),
                    ], style={"flex": "1", "minWidth": "0"}),
                ],
                className="news-card",
                style={
                    "flex": "1 1 280px",
                    "display": "flex",
                    "alignItems": "center",
                    "padding": "12px",
                })
            )
        rows.append(
            html.Div(
                cards,
                style={
                    "display": "flex",
                    "flexWrap": "wrap",
                    "gap": "20px",
                    "marginBottom": "24px"
                }
            )
        )

    return html.Div(
        rows,
        style={
            "height": "580px",
            "overflowY": "scroll",
            "background": "#232222",
            "padding": "24px 18px",
            "borderRadius": "20px",
            "boxShadow": "0 4px 18px rgba(0,80,40,0.09)",
            "border": "2px solid #d0d4db"
        }
    )









# CSS Styles for the UI components
UI_STYLES = """

.summary-performance {
    text-align: center;
    margin: 10px 0;
    font-weight: bold;
}


.btn-group .btn {
    transition: all 0.2s ease;
}

.btn-group .btn:hover {
    transform: translateY(-1px);
    box-shadow: 0 2px 4px rgba(0,0,0,0.2);
}
"""


# News-scroll

def create_news_tab_content():
    from dash import html
    return html.Div(
        build_news_feed(),
        id='news-scroll-area',
        style={"padding": "20px 0"}
    )




def create_mini_financial_chart(values, years, metric_name, card_id, highlight_index=-1):
    """
    Create a mini bar chart for financial metrics with hover capabilities

    Args:
        values: List of financial values for each year
        years: List of year strings
        metric_name: Name of the metric for chart title
        card_id: Card identifier for unique styling
        highlight_index: Which bar to highlight (-1 for latest)
    """

    if not values or len(values) == 0:
        values = [0] * 10
        years = [str(2024 - i) for i in range(10)]

    # Ensure equal lengths
    min_length = min(len(values), len(years))
    values = values[:min_length]
    years = years[:min_length]

    # Create colors for bars - highlight current year
    colors = []
    for i in range(len(values)):
        if i == highlight_index:
            colors.append('#00FF88')  # Highlighted bar (current)
        else:
            colors.append('#4a9eff')  # Normal bars

    # Create the bar chart
    fig = go.Figure(data=[
        go.Bar(
            x=years,
            y=values,
            marker=dict(
                color=colors,
                line=dict(color='rgba(255,255,255,0.2)', width=1)
            ),
            hovertemplate='<b>%{x}</b><br>' +
                          f'{metric_name}: %{{y:,.0f}}<br>' +
                          '<extra></extra>',
            name=metric_name
        )
    ])

    # Update layout for mini chart
    fig.update_layout(
        template='plotly_dark',
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=20, r=20, t=5, b=35),
        height=175,
        showlegend=False,
        xaxis=dict(
            showgrid=False,
            showticklabels=True,
            tickfont=dict(size=9, color='#888'),
            linecolor='#333',
            dtick = 1,  # Force every tick to show
             tickmode = 'linear'
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor='rgba(255,255,255,0.1)',
            showticklabels=False,
            linecolor='#333'
        ),
        hoverlabel=dict(
            bgcolor='rgba(0,0,0,0.8)',
            bordercolor='#00FF88',
            font=dict(color='white', size=12)
        )
    )

    return fig


def create_financial_card(metric_name, metric_key, financial_data, card_id, period_label='years',
                          current_year_index=-1):
    """
    Add period_label to support both years or quarters, so we pick labels correctly.
    """
    # Safety checks
    if not financial_data:
        print(f"❌ No financial data for {metric_name}")
        return html.Div(f"No data available for {metric_name}")

    values = financial_data.get(metric_key, [])
    yoy_changes = financial_data.get(f"{metric_key}_yoy_changes", [])
    years = financial_data.get(period_label, [])

    # Ensure we have data
    if not values or len(values) == 0:
        values = [0] * 10
        yoy_changes = [0] * 10
        years = [str(2024 - i) for i in range(10)]

    # Ensure equal lengths
    max_len = max(len(values), len(yoy_changes), len(years))
    while len(values) < max_len:
        values.append(0)
    while len(yoy_changes) < max_len:
        yoy_changes.append(0)
    while len(years) < max_len:
        years.append(f"Year {len(years) + 1}")

    print(
        f"🔧 Creating card for {metric_name}: {len(values)} values, current_value: {values[current_year_index] if values else 'None'}")

    # Current value and change (latest year) - with safety checks
    try:
        current_value = values[current_year_index] if values and len(values) > abs(current_year_index) else 0
        current_change = yoy_changes[current_year_index] if yoy_changes and len(yoy_changes) > abs(
            current_year_index) else 0

        # Ensure values are numbers
        current_value = float(current_value) if current_value is not None else 0.0
        current_change = float(current_change) if current_change is not None else 0.0

    except (TypeError, ValueError, IndexError) as e:
        print(f"❌ Error getting current values for {metric_name}: {e}")
        current_value = 0.0
        current_change = 0.0

    # Format the main display value
    if metric_key == 'eps':
        formatted_value = f"{current_value:.2f}" if current_value != 0 else "0.00"
        unit_suffix = ""
    else:
        formatted_value = format_financial_value(current_value, 'currency')
        unit_suffix = "M" if "M" not in formatted_value and "B" not in formatted_value and "T" not in formatted_value else ""

    # Determine change color and direction
    change_color = '#FF4444' if current_change < 0 else '#00FF88'
    change_icon = '↓' if current_change < 0 else '↑'

    # Get growth indicators
    growth_indicators = get_growth_indicators(financial_data)
    metric_growth = growth_indicators.get(metric_key, {'3Y': '-', '5Y': '-', '10Y': '-'})

    # Create mini bar chart
    mini_chart = create_mini_financial_chart(
        values, years, metric_name, card_id, current_year_index
    )

    # Card structure with hover zones
    card_content = dbc.Card([
        dbc.CardBody([
            # Header section with main value
            html.Div([
                html.Div([
                    html.H3(
                        id=f"{card_id}-main-value",
                        children=[
                            html.Span(formatted_value, style={'fontSize': '2.8rem', 'fontWeight': '900'}),
                            html.Span(unit_suffix,
                                      style={'fontSize': '1.8rem', 'marginLeft': '5px'}) if unit_suffix else ""
                        ],
                        className="financial-card-main-value",
                        style={'color': '#FFFFFF', 'margin': '0', 'lineHeight': '1'}
                    ),
                    html.P(metric_name,
                           className="financial-card-title",
                           style={'color': '#CCCCCC', 'fontSize': '1.1rem', 'fontWeight': 'bold', 'marginTop': '8px'})
                ], className="financial-card-header"),

                # YoY Change indicator
                html.Div([
                    html.Span(
                        f"{change_icon} {abs(current_change):.1f}%",
                        id=f"{card_id}-change-indicator",
                        className="financial-card-change",
                        style={
                            'color': change_color,
                            'fontSize': '1.0rem',
                            'fontWeight': 'bold',
                            'backgroundColor': f'{change_color}20',
                            'padding': '4px 8px',
                            'borderRadius': '12px',
                            'border': f'1px solid {change_color}'
                        }
                    )
                ], className="financial-card-change-container", style={'textAlign': 'right'})
            ], style={'display': 'flex', 'justifyContent': 'space-between', 'alignItems': 'flex-start',
                      'marginBottom': '20px'}),

            # Mini chart with hover zones
            html.Div([
                dcc.Graph(
                    id=f"{card_id}-mini-chart",
                    figure=mini_chart,
                    config={
                        'displayModeBar': False,
                        'staticPlot': False,
                        'doubleClick': 'reset'
                    },
                    style={'height': '160px', 'margin': '0'},
                    className="financial-mini-chart"
                )
            ], className="financial-chart-container", style={'marginBottom': '15px'}),

            # Growth indicators
            html.Div([
                html.Div([
                    html.Span("3Y", style={'fontSize': '0.9rem', 'color': '#c9d1d9'}),
                    html.Span(metric_growth['3Y'],
                              style={'fontSize': '0.9rem', 'fontWeight': 'bold', 'marginLeft': '5px'})
                ], style={'textAlign': 'center', 'flex': '1'}),
                html.Div([
                    html.Span("5Y", style={'fontSize': '0.9rem', 'color': '#c9d1d9'}),
                    html.Span(metric_growth['5Y'],
                              style={'fontSize': '0.9rem', 'fontWeight': 'bold', 'marginLeft': '5px'})
                ], style={'textAlign': 'center', 'flex': '1'}),
                html.Div([
                    html.Span("10Y", style={'fontSize': '0.9rem', 'color': '#c9d1d9'}),
                    html.Span(metric_growth['10Y'],
                              style={'fontSize': '0.9rem', 'fontWeight': 'bold', 'marginLeft': '5px'})
                ], style={'textAlign': 'center', 'flex': '1'})
            ], style={'display': 'flex', 'justifyContent': 'space-between', 'paddingTop': '10px',
                      'borderTop': '1px solid #333'})

        ], style={'padding': '20px'})
    ],
        id=card_id,

        className="financial-metric-card",
        style={
            'backgroundColor': '#1e2126',
            'border': '1px solid #444',
            'borderRadius': '16px',
            'height': '280px',
            'cursor': 'pointer',
            'transition': 'all 0.3s ease',
            'boxShadow': '0 4px 8px rgba(0,0,0,0.2)'
        })

    return card_content





def create_financial_cards_section(financial_data, period_type='annual'):
    """
    Create the complete 6-card financial metrics section for given period type.
    period_type: 'annual', 'quarterly', or 'ttm'
    """
    # Decide which date labels to use
    period_label = 'years' if period_type == 'annual' else 'quarters'
    data = dict(financial_data)  # copy

    # Metrics
    financial_metrics = [
        {"name": "REVENUE", "key": "revenue", "id": "revenue-card"},
        {"name": "OPERATING INCOME", "key": "operating_income", "id": "operating-income-card"},
        {"name": "NET INCOME", "key": "net_income", "id": "net-income-card"},
        {"name": "EPS", "key": "eps", "id": "eps-card"},
        {"name": "OPERATING CASH FLOW", "key": "operating_cash_flow", "id": "operating-cash-flow-card"},
        {"name": "FREE CASH FLOW", "key": "free_cash_flow", "id": "free-cash-flow-card"}
    ]

    cards = []
    for metric in financial_metrics:
        card = create_financial_card(
            metric["name"],
            metric["key"],
            data,
            metric["id"],
            period_label,
            current_year_index=-1
        )
        # Wrap in accessible clickable container
        wrapper_id = f"{metric['id']}-wrapper"
        cards.append(
            dbc.Col(
                html.Div(
                    card,
                    id=wrapper_id,
                    n_clicks=None,
                    role="button",
                    tabIndex=0,
                    **{"aria-label": f"View detailed {metric['name']} chart"},
                    style={
                        "height": "100%",
                        "cursor": "pointer",
                        "borderRadius": "16px"
                    }
                ),
                xs=12, md=6, lg=4,
                className="mb-4"
            )
        )

    # Section header
    section_header = html.Div([
        html.H2(
            "📊 5-Year Financial Performance",
            style={
                'color': '#00FF88',
                'fontWeight': 'bold',
                'textAlign': 'center',
                'marginBottom': '10px',
                'fontSize': '2.2rem'
            }
        ),
        html.P(
            "Hover over chart bars to see historical values • Click cards for detailed view",
            style={
                'color': '#CCCCCC',
                'textAlign': 'center',
                'fontSize': '1.1rem',
                'fontStyle': 'italic',
                'marginBottom': '10px'
            }
        )
    ], style={'marginTop': '10px', 'marginBottom': '10px'})

    # Time period selector
    time_period_selector = html.Div([
        dbc.ButtonGroup([
            dbc.Button("Annual", id="financial-annual-btn", color="primary", size="sm", outline=False,
                       active=(period_type == 'annual')),
            dbc.Button("Quarterly", id="financial-quarterly-btn", color="secondary", size="sm",
                       outline=(period_type != 'quarterly'), active=(period_type == 'quarterly')),
            dbc.Button("TTM", id="financial-ttm-btn", color="secondary", size="sm", outline=(period_type != 'ttm'),
                       active=(period_type == 'ttm'))
        ])
    ], style={'textAlign': 'center', 'marginBottom': '15px'})

    # Complete section
    financial_section = html.Div([
        section_header,
        time_period_selector,
        dbc.Row(cards[:3], className="justify-content-center"),  # First row: Revenue, Operating Income, Net Income
        dbc.Row(cards[3:], className="justify-content-center"),  # Second row: EPS, Operating Cash Flow, Free Cash Flow
    ], id="financial-cards-section-inner",
        style={
            'backgroundColor': '#0e1117',
            'padding': '10px 30px',
            'borderRadius': '20px',
            'marginTop': '10px'
        })

    return financial_section


def create_financial_modal():
    """
    Create modal for full-screen financial chart view - MAXIMIZED SIZE
    """
    return dbc.Modal([
        dbc.ModalHeader([
            dbc.ModalTitle("Financial Metric Details", id="financial-modal-title", style={'color': '#00FF88', 'fontSize': '1.8rem'})
        ], style={'backgroundColor': '#1e2126', 'border': 'none', 'padding': '20px', '--bs-btn-close-color': '#FFFFFF',
    '--bs-btn-close-hover-color': '#FFFFFF'}),
        dbc.ModalBody([
            dcc.Graph(
                id="financial-modal-chart",
                style={'height': '700px'},
                config={'displayModeBar': True, 'displaylogo': False}
            )
        ], style={'backgroundColor': '#1e2126', 'padding': '30px'}),
        dbc.ModalFooter([
            dbc.Button("Close", id="financial-modal-close", color="secondary", size="lg")
        ], style={'backgroundColor': '#1e2126', 'border': 'none', 'padding': '20px'})
    ],
    id="financial-modal",
    size="xl",  # Keep XL but add fullscreen option
    fullscreen=True,  # ADD THIS - Makes it truly fullscreen
    is_open=False,
    backdrop=True,
    keyboard=True,
    fade=True,
    style={'zIndex': 9999}
    )



def create_full_financial_chart(financial_data, metric_key, metric_name, period_type='annual'):
    """
    Create a full-size financial chart for the modal display - SINGLE CHART VERSION
    """
    import plotly.graph_objects as go

    if not financial_data or metric_key not in financial_data:
        return go.Figure().add_annotation(text="No data available",
                                          xref="paper", yref="paper",
                                          x=0.5, y=0.5, showarrow=False)

    # Get data
    values = financial_data.get(metric_key, [])
    yoy_changes = financial_data.get(f"{metric_key}_yoy_changes", [])

    # Determine period labels
    if period_type == 'annual':
        periods = financial_data.get('years', [])
    elif period_type == 'quarterly':
        periods = financial_data.get('quarters', [])
    else:  # ttm
        periods = financial_data.get('years', [])  # TTM uses years key

    if not values or not periods:
        return go.Figure().add_annotation(text="Insufficient data",
                                          xref="paper", yref="paper",
                                          x=0.5, y=0.5, showarrow=False)

    # Clean data - handle None values
    cleaned_values = [val if val is not None else 0 for val in values]
    cleaned_yoy_changes = [change if change is not None else 0 for change in yoy_changes]

    # Create a single comprehensive chart
    fig = go.Figure()

    # Format values for better display
    formatted_values = []
    for val in cleaned_values:
        if val is None or val == 0:
            formatted_values.append("$0")
        elif val >= 1_000_000_000:
            formatted_values.append(f"${val / 1_000_000_000:.1f}B")
        elif val >= 1_000_000:
            formatted_values.append(f"${val / 1_000_000:.1f}M")
        else:
            formatted_values.append(f"${val:,.0f}")

    # Calculate the maximum value for proper scaling
    max_value = max(cleaned_values) if cleaned_values else 0
    y_range_max = max_value * 1.25  # Add 25% padding above highest bar

    # Main metric bars with enhanced styling
    fig.add_trace(
        go.Bar(
            x=periods,
            y=cleaned_values,
            name=metric_name,
            marker=dict(
                color=['#00FF88' if i == len(values) - 1 else '#4a9eff' for i in range(len(values))],
                line=dict(color='rgba(255,255,255,0.4)', width=2),
                # Add subtle gradient effect
                opacity=0.9
            ),
            text=formatted_values,  # Show formatted values on bars
            textposition='outside',
            textfont=dict(color='white', size=14, family="Arial Bold"),
            cliponaxis=False,
            hovertemplate=(
                '<b>%{x}</b><br>'
                f'{metric_name}: %{{text}}<br>'
                'YoY Change: %{customdata:.1f}%<br>'
                '<extra></extra>'
            ),
            customdata=cleaned_yoy_changes,  # Include YoY data in hover
        )
    )

    # Add trend line for better visualization
    if len(cleaned_values) > 2:
        fig.add_trace(
            go.Scatter(
                x=periods,
                y=cleaned_values,
                mode='lines+markers',
                name='Trend Line',
                line=dict(color='#00FF88', width=4, dash='dot'),
                marker=dict(color='#00FF88', size=8, line=dict(color='white', width=2)),
                hovertemplate=(
                    '<b>%{x}</b><br>'
                    f'Trend: %{{y:,.0f}}<br>'
                    '<extra></extra>'
                ),
                opacity=0.8
            )
        )

    # Calculate statistics for subtitle
    if len(cleaned_values) >= 2:
        latest_value = cleaned_values[-1]
        earliest_value = cleaned_values[0]
        if earliest_value != 0:
            total_growth = ((latest_value - earliest_value) / earliest_value) * 100
            years_span = len(cleaned_values) - 1
            cagr = ((latest_value / earliest_value) ** (1 / years_span) - 1) * 100 if years_span > 0 else 0
            subtitle = f"Total Growth: {total_growth:+.1f}% | CAGR: {cagr:+.1f}% | Latest: {formatted_values[-1]}"
        else:
            subtitle = f"Latest Value: {formatted_values[-1]}"
    else:
        subtitle = f"Current Value: {formatted_values[-1] if formatted_values else 'N/A'}"

    # Enhanced layout with plenty of space
    fig.update_layout(
        template='plotly_dark',
        height=700,  # Matches modal container height
        title=dict(
            text=f"{metric_name} - Historical Performance ({period_type.title()})",
            font=dict(size=28, color='#00FF88', family="Arial Black"),
            x=0.5,
            y=0.98,
            xanchor='center'
        ),
        # Add subtitle with key stats
        annotations=[
            dict(
                text=subtitle,
                xref="paper", yref="paper",
                x=0.5, y=0.94,
                xanchor='center', yanchor='top',
                showarrow=False,
                font=dict(size=16, color='#CCCCCC', family="Arial"),
            )
        ],
        paper_bgcolor='rgba(30, 33, 38, 0.98)',
        plot_bgcolor='rgba(20, 23, 28, 0.5)',
        font=dict(color='white', size=14),
        margin=dict(l=80, r=80, t=120, b=120),  # Generous margins
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.25,
            xanchor="center",
            x=0.5,
            font=dict(size=14, color='white'),
            bgcolor='rgba(0,0,0,0.3)'
        )
    )

    # Enhanced axes styling
    fig.update_xaxes(
        title=dict(
            text="Period",
            font=dict(size=18, color='#FFFFFF', family="Arial Bold")
        ),
        showgrid=True,
        gridcolor='rgba(255,255,255,0.2)',
        gridwidth=1,
        tickangle=45,
        tickfont=dict(size=14, color='#CCCCCC', family="Arial"),
        linecolor='rgba(255,255,255,0.3)',
        linewidth=2
    )

    fig.update_yaxes(
        title=dict(
            text=f"{metric_name} ({'USD' if metric_key == 'eps' else 'USD (Millions)'})",
            font=dict(size=18, color='#FFFFFF', family="Arial Bold")
        ),
        showgrid=True,
        gridcolor='rgba(255,255,255,0.2)',
        gridwidth=1,
        tickfont=dict(size=14, color='#CCCCCC', family="Arial"),
        linecolor='rgba(255,255,255,0.3)',
        linewidth=2,
        # Better number formatting
        tickformat=',.0f' if metric_key == 'eps' else '.2s',
        range=[0, y_range_max]
    )

    return fig


def format_financial_value(value, value_type='currency'):
    """
    Format financial values for display in cards
    """
    if value is None or pd.isna(value) or value == 0:
        return "0"

    try:
        value = float(value)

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



def get_growth_indicators(financial_data):
    """
    Calculate 3Y, 5Y, and 10Y compound annual growth rates
    """
    growth_indicators = {}
    metrics = ['revenue', 'operating_income', 'net_income', 'eps', 'operating_cash_flow', 'free_cash_flow']

    for metric in metrics:
        values = financial_data.get(metric, [])
        growth_indicators[metric] = {}

        # 3Y growth (if enough data)
        if len(values) >= 3 and values[-1] != 0 and values[-3] != 0:
            try:
                cagr_3y = (((values[-1] / values[-3]) ** (1 / 3)) - 1) * 100
                growth_indicators[metric]['3Y'] = f"+{cagr_3y:.0f}%" if cagr_3y > 0 else f"{cagr_3y:.0f}%"
            except:
                growth_indicators[metric]['3Y'] = "-"
        else:
            growth_indicators[metric]['3Y'] = "-"

        # 5Y growth (if enough data)
        if len(values) >= 5 and values[-1] != 0 and values[-5] != 0:
            try:
                cagr_5y = (((values[-1] / values[-5]) ** (1 / 5)) - 1) * 100
                growth_indicators[metric]['5Y'] = f"+{cagr_5y:.0f}%" if cagr_5y > 0 else f"{cagr_5y:.0f}%"
            except:
                growth_indicators[metric]['5Y'] = "-"
        else:
            growth_indicators[metric]['5Y'] = "-"

        # 10Y growth (if enough data)
        if len(values) >= 10 and values[-1] != 0 and values[-10] != 0:
            try:
                cagr_10y = (((values[-1] / values[-10]) ** (1 / 10)) - 1) * 100
                growth_indicators[metric]['10Y'] = f"+{cagr_10y:.0f}%" if cagr_10y > 0 else f"{cagr_10y:.0f}%"
            except:
                growth_indicators[metric]['10Y'] = "-"
        else:
            growth_indicators[metric]['10Y'] = "-"

    return growth_indicators


def create_enhanced_financial_health_indicator(financial_data, symbol):
    """
    Advanced Financial Health Indicator with unified card,
    top-left composite card (score + risk), and consistent green border.
    """
    import dash_bootstrap_components as dbc
    from dash import html
    import numpy as np

    try:
        health_analysis = calculate_comprehensive_financial_health_score(financial_data)
        if (not health_analysis or not isinstance(health_analysis, dict) or
                health_analysis.get('overall_score', 0) is None or
                (isinstance(health_analysis.get('overall_score'), (int, float)) and
                 not np.isfinite(health_analysis.get('overall_score'))) or
                health_analysis.get('overall_score', 0) < 0):
            return create_enhanced_health_error_card(health_analysis.get('details', {}) if health_analysis else {})

        overall_score = health_analysis['overall_score']
        grade = health_analysis['grade']
        status = health_analysis['status']
        color = health_analysis['color']
        icon = health_analysis['icon']
        metrics_breakdown = health_analysis['metrics_breakdown']
        details = health_analysis.get('details', {})
        risk_assessment = details.get('risk_assessment', {})

        data_complete = health_analysis.get('data_complete', True)
        missing_metrics = health_analysis.get('missing_metrics', [])
        analysis_quality = health_analysis.get('analysis_quality', 'Basic')

        # Mini-Card Styling
        mincard_style = {
            'backgroundColor': '#212624',
            'border': f'2px solid {color}50',
            'borderRadius': '12px',
            'padding': '16px',
            'marginBottom': '14px',
            'height': '100%',
            'flex': '1'
        }

        # Health Score MiniCard
        quality_badge = None
        if not data_complete and missing_metrics:
            badge_color = "warning" if len(missing_metrics) <= 2 else "danger"
            quality_badge = dbc.Alert([
                html.I(className="fas fa-info-circle me-2"),
                f"Analysis Quality: {analysis_quality} • Missing: {', '.join(missing_metrics)}"
            ], color=badge_color, className="mb-3", style={'fontSize': '0.88rem'})

        health_score_minicard = html.Div([
            html.H5("Financial Health Score", style={'color': color, 'fontWeight': 'bold', 'fontSize': '1.16rem', 'marginBottom': '6px'}),
            html.Div([
                html.Span(f"{overall_score}", style={'fontSize': '2.3rem', 'fontWeight': '900', 'color': color}),
                html.Span("/100", style={'fontSize': '1rem', 'color': '#CCCCCC', 'marginLeft': '6px'}),
            ]),
            html.Div([
                html.Span(f"Grade: {grade}", style={'fontSize': '1rem', 'fontWeight': 'bold', 'color': color}),
            ]),
            html.P(status, style={'fontSize': '0.91rem', 'color': color, 'marginTop': '6px'}),
            quality_badge if quality_badge else html.Div()
        ], style=mincard_style)

        # Risk Assessment MiniCard
        risk_title = "Risk Assessment"
        risk_level = risk_assessment.get('level', 'Unknown')
        risk_factors = risk_assessment.get('factors', [])
        if risk_level == "High":
            risk_color = "#FF4444"
        elif risk_level == "Medium":
            risk_color = "#FFBB44"
        else:
            risk_color = "#00FF88"

        risk_factors_list = html.Ul([
            html.Li(factor) for factor in risk_factors
        ], style={'margin': '5px 0'}) if risk_factors else html.Div("No major risk factors.", style={'color': "#00FF88"})

        risk_mini_card = html.Div([
            html.H5(risk_title, style={'color': risk_color, 'fontWeight': 'bold', 'fontSize': '1.09rem', 'marginBottom': '6px'}),
            html.Div([
                html.Span(f"Risk Level: {risk_level}", style={'fontSize': '1.01rem', 'color': risk_color}),
            ], style={'marginBottom': '3px'}),
            html.Div(risk_factors_list, style={'fontSize': '0.91rem', 'color': '#d1d5db'})
        ], style={**mincard_style, 'border': f'2px solid {risk_color}A0'})

        # Compose first (top-left) card: 2 side-by-side minicards, revenue trend below
        top_left_content = html.Div([
            html.Div([
                html.Div(health_score_minicard, style={'flex': '1', 'marginRight': '7px'}),
                html.Div(risk_mini_card, style={'flex': '1', 'marginLeft': '7px'})
            ], style={'display': 'flex', 'flexDirection': 'row', 'gap': '10px', 'marginBottom': '13px'}),
            html.Div(create_enhanced_trend_indicator(financial_data, details), style={'marginTop': '12px'})
        ], style={'display': 'flex', 'flexDirection': 'column', 'height': '100%'})

        # Top right: 6-compartment gauge grid (as before)
        gauge_components = []
        if 'revenue_growth' in metrics_breakdown:
            rev_details = details.get('revenue_growth', {})
            gauge_components.append(
                create_compact_metric_gauge("Revenue Growth", metrics_breakdown['revenue_growth'], "📈", rev_details)
            )
        if 'profitability' in metrics_breakdown:
            prof_details = details.get('profitability', {})
            gauge_components.append(
                create_compact_metric_gauge("Profitability", metrics_breakdown['profitability'], "💰", prof_details)
            )
        if 'cash_generation' in metrics_breakdown:
            cash_details = details.get('cash_generation', {})
            gauge_components.append(
                create_compact_metric_gauge("Cash Generation", metrics_breakdown['cash_generation'], "💸", cash_details)
            )
        if 'earnings_quality' in metrics_breakdown:
            earn_details = details.get('earnings_quality', {})
            gauge_components.append(
                create_compact_metric_gauge("Earnings Quality", metrics_breakdown['earnings_quality'], "⭐", earn_details)
            )
        if 'financial_stability' in metrics_breakdown:
            stab_details = details.get('financial_stability', {})
            gauge_components.append(
                create_compact_metric_gauge("Financial Stability", metrics_breakdown['financial_stability'], "🏛️", stab_details)
            )
        if 'efficiency_metrics' in metrics_breakdown:
            eff_details = details.get('efficiency_metrics', {})
            gauge_components.append(
                create_compact_metric_gauge("Efficiency Metrics", metrics_breakdown['efficiency_metrics'], "⚡", eff_details)
            )

        gauges_grid = html.Div([
            html.Div([
                html.Div(gauge_components[i] if i < len(gauge_components) else html.Div(),
                         style={'width': '33.33%', 'padding': '2px'})
                for i in range(3)
            ], style={
                'display': 'flex',
                'justifyContent': 'center',
                'alignItems': 'center',
                'marginBottom': '2px',
                'width': '100%'
            }),
            html.Div([
                html.Div(gauge_components[i] if i < len(gauge_components) else html.Div(),
                         style={'width': '33.33%', 'padding': '2px'})
                for i in range(3, 6)
            ], style={
                'display': 'flex',
                'justifyContent': 'center',
                'alignItems': 'center',
                'width': '100%'
            })
        ], style={
            'display': 'flex',
            'flexDirection': 'column',
            'justifyContent': 'center',
            'alignItems': 'center',
            'height': '100%',
            'width': '100%',
            'padding': '10px 10px'
        })

        top_right_section = dbc.Card([
            dbc.CardBody([
                html.H5([
                    html.I(className="fas fa-chart-pie me-2"),
                    "📊 Comprehensive Analysis"
                ], style={'color': '#00FF88', 'marginBottom': '11px', 'textAlign': 'center', 'fontWeight': 'bold'}),
                html.Div(gauges_grid, style={
                    'height': 'calc(100% - 25px)',
                    'display': 'flex',
                    'justifyContent': 'center',
                    'alignItems': 'center'
                })
            ], style={'height': '100%'})
        ], style={
            'background': f'linear-gradient(135deg, #1a1d23 0%, #2d3748 50%, #1a1d23 100%)',
            'border': f'2px solid #00FF8840',
            'borderRadius': '15px',
            'boxShadow': f'0 8px 25px #00FF8830',
            'minHeight': '500px',
            'height': '100%'
        })

        # Bottom left: key financial insights
        insights_section_content = create_full_performance_insights_section(details)
        bottom_left_section = dbc.Card([
            dbc.CardBody([
                html.H5([
                    html.I(className="fas fa-lightbulb me-2", **{"aria-hidden": "true"}),
                    "💡 Key Financial Insights"
                ], style={'color': '#00FF88', 'marginBottom': '12px', 'textAlign': 'center', 'fontWeight': 'bold'}),
                html.Div(insights_section_content, style={
                    'maxHeight': '420px',
                    'overflowY': 'auto',
                    'padding': '5px'
                })
            ])
        ], style={
            'background': f'linear-gradient(135deg, #1a1d23 0%, #2d3748 50%, #1a1d23 100%)',
            'border': f'2px solid #00FF8840',
            'borderRadius': '15px',
            'boxShadow': f'0 8px 25px #00FF8830',
            'minHeight': '500px',
            'height': '100%'
        })

        # Bottom right: high contrast metrics summary
        key_metrics = create_high_contrast_metrics_summary(details, metrics_breakdown)
        bottom_right_section = dbc.Card([
            dbc.CardBody([
                html.H5([
                    html.I(className="fas fa-chart-bar me-2", **{"aria-hidden": "true"}),
                    "📊 Key Metrics Summary"
                ], style={'color': '#00FF88', 'marginBottom': '12px', 'textAlign': 'center', 'fontWeight': 'bold'}),
                html.Div(key_metrics, style={
                    'maxHeight': '420px',
                    'overflowY': 'auto',
                    'padding': '5px'
                })
            ])
        ], style={
            'background': f'linear-gradient(135deg, #1a1d23 0%, #2d3748 50%, #1a1d23 100%)',
            'border': f'2px solid #00FF8840',
            'borderRadius': '15px',
            'boxShadow': f'0 8px 25px #00FF8830',
            'minHeight': '500px',
            'height': '100%'
        })

        # MAIN 2x2 GRID LAYOUT (responsive)
        main_grid = dbc.Container([
            dbc.Row([
                dbc.Col(top_left_content, xs=12, lg=6),
                dbc.Col(top_right_section, xs=12, lg=6)
            ], className="g-4 mb-4"),
            dbc.Row([
                dbc.Col(bottom_left_section, xs=12, lg=6),
                dbc.Col(bottom_right_section, xs=12, lg=6)
            ], className="g-4 mb-4")
        ], fluid=True)

        # Final OUTER CARD: green border, unifying everything
        outer_card = dbc.Card([
            dbc.CardBody([
                # Title Row
                html.H2([
                    html.Span(icon, style={'fontSize': '2.3rem', 'marginRight': '13px'}),
                    html.Span("Financial Health Analysis", style={'fontWeight': 'bold', 'color': color}),
                ], className="mb-3", style={'textAlign': 'left'}),
                # Full grid (now with composite top-left cell)
                main_grid
            ])
        ], style={
            'background': f'linear-gradient(135deg, #1a1d23 0%, #2d3748 50%, #1a1d23 100%)',
            'border': f'3px solid #00FF88',
            'borderRadius': '22px',
            'boxShadow': f'0 8px 25px #00FF8830',
            'margin': '30px 0',
            'position': 'relative'
        })

        return outer_card

    except Exception as e:
        print(f"❌ Error creating enhanced financial health indicator: {e}")
        return create_enhanced_health_error_card({'error': str(e)})




# ============================================================================
# UPDATED HELPER FUNCTIONS
# ============================================================================

def create_full_performance_insights_section(details):
    """
    RECREATE the FULL insights section as it was originally - WITH ALL INSIGHTS
    """
    if not details or 'error' in details:
        return [
            dbc.Alert([
                html.I(className="fas fa-exclamation-triangle me-2"),
                "Performance insights unavailable due to insufficient financial data."
            ], color="warning", className="mb-3")
        ]

    insights = []
    key_metrics = []

    # Enhanced Revenue Analysis with proper CAGR (COPY FROM ORIGINAL)
    if 'revenue_growth' in details and 'error' not in details['revenue_growth']:
        revenue_data = details['revenue_growth']
        cagr = revenue_data.get('cagr', 0)
        trend = revenue_data.get('trend', 'Unknown')
        consistency = revenue_data.get('consistency', 0)
        years_analyzed = revenue_data.get('years_analyzed', 'N/A')

        # Revenue insight with proper CAGR display
        if cagr > 15:
            insights.append(("🚀", f"Exceptional revenue growth: {cagr:.1f}% CAGR over {years_analyzed}", "success"))
        elif cagr > 10:
            insights.append(("💹", f"Strong revenue growth: {cagr:.1f}% CAGR over {years_analyzed}", "success"))
        elif cagr > 5:
            insights.append(("📈", f"Healthy revenue growth: {cagr:.1f}% CAGR over {years_analyzed}", "info"))
        elif cagr > 0:
            insights.append(("📊", f"Modest revenue growth: {cagr:.1f}% CAGR over {years_analyzed}", "warning"))
        elif cagr > -5:
            insights.append(("📉", f"Revenue declining: {abs(cagr):.1f}% CAGR over {years_analyzed}", "danger"))
        else:
            insights.append(
                ("⚠️", f"Significant revenue decline: {abs(cagr):.1f}% CAGR over {years_analyzed}", "danger"))

        # Add consistency insight
        if consistency > 80:
            insights.append(("🎯", f"Highly consistent growth pattern ({consistency:.0f}% consistency)", "success"))
        elif consistency < 50:
            insights.append(("📊", f"Volatile revenue pattern ({consistency:.0f}% consistency)", "warning"))

    # Enhanced Profitability Analysis (COPY FROM ORIGINAL)
    if 'profitability' in details and 'error' not in details['profitability']:
        profit_data = details['profitability']
        op_margin = profit_data.get('operating_margin', 0)
        net_margin = profit_data.get('net_margin', 0)
        classification = profit_data.get('classification', 'Unknown')
        op_trend = profit_data.get('operating_trend', 0)

        # Operating margin insights
        if op_margin > 25:
            insights.append(("🏆", f"Outstanding operating efficiency: {op_margin:.1f}% margin", "success"))
        elif op_margin > 15:
            insights.append(("💪", f"Strong operating margin: {op_margin:.1f}%", "success"))
        elif op_margin > 10:
            insights.append(("✅", f"Good operating margin: {op_margin:.1f}%", "info"))
        elif op_margin > 5:
            insights.append(("⚠️", f"Fair operating margin: {op_margin:.1f}%", "warning"))
        elif op_margin > 0:
            insights.append(("🔶", f"Low operating margin: {op_margin:.1f}%", "warning"))
        else:
            insights.append(("🔴", f"Operating losses: {abs(op_margin):.1f}% margin", "danger"))

        # Trend analysis
        if op_trend > 2:
            insights.append(("📈", "Operating margins improving", "success"))
        elif op_trend < -2:
            insights.append(("📉", "Operating margins declining", "warning"))

    # Enhanced Cash Generation Analysis (COPY FROM ORIGINAL)
    if 'cash_generation' in details and 'error' not in details['cash_generation']:
        cash_data = details['cash_generation']
        conversion = cash_data.get('cash_conversion', 0)
        fcf_margin = cash_data.get('fcf_margin', 0)
        quality = cash_data.get('quality', 'Unknown')

        # Cash conversion insights
        if conversion >= 1.3:
            insights.append(("💎", f"Excellent cash conversion: {conversion:.2f}x earnings to cash", "success"))
        elif conversion >= 1.1:
            insights.append(("💰", f"Strong cash generation: {conversion:.2f}x conversion ratio", "success"))
        elif conversion >= 0.9:
            insights.append(("💵", f"Good cash conversion: {conversion:.2f}x ratio", "info"))
        elif conversion >= 0.7:
            insights.append(("⚠️", f"Fair cash conversion: {conversion:.2f}x ratio", "warning"))
        else:
            insights.append(("🔴", f"Poor cash conversion: {conversion:.2f}x ratio", "danger"))

        # Free cash flow margin
        if fcf_margin > 10:
            insights.append(("🏦", f"Strong free cash flow: {fcf_margin:.1f}% of revenue", "success"))
        elif fcf_margin > 5:
            insights.append(("💳", f"Healthy FCF margin: {fcf_margin:.1f}%", "info"))
        elif fcf_margin > 0:
            insights.append(("📊", f"Positive FCF: {fcf_margin:.1f}% margin", "warning"))
        else:
            insights.append(("⛔", f"Negative free cash flow: {abs(fcf_margin):.1f}%", "danger"))

    # Enhanced Earnings Quality Analysis (COPY FROM ORIGINAL)
    if 'earnings_quality' in details and 'error' not in details['earnings_quality']:
        earnings_data = details['earnings_quality']
        eps_growth = earnings_data.get('eps_growth', 0)
        trend = earnings_data.get('trend', 'Unknown')

        # EPS growth insights
        if eps_growth > 20:
            insights.append(("🌟", f"Exceptional EPS growth: {eps_growth:.1f}% annually", "success"))
        elif eps_growth > 15:
            insights.append(("⭐", f"Strong EPS growth: {eps_growth:.1f}% per year", "success"))
        elif eps_growth > 10:
            insights.append(("📈", f"Good EPS growth: {eps_growth:.1f}% annually", "info"))
        elif eps_growth > 5:
            insights.append(("👍", f"Modest EPS growth: {eps_growth:.1f}% per year", "info"))
        elif eps_growth > 0:
            insights.append(("📊", f"Slow EPS growth: {eps_growth:.1f}% annually", "warning"))
        else:
            insights.append(("📉", f"EPS declining: {abs(eps_growth):.1f}% per year", "danger"))

    # Financial Stability Analysis (COPY FROM ORIGINAL)
    if 'financial_stability' in details and 'error' not in details['financial_stability']:
        stability_data = details['financial_stability']
        de_ratio = stability_data.get('debt_equity_ratio', 0)
        current_ratio = stability_data.get('current_ratio', 0)

        # Debt level insights
        if de_ratio <= 0.3:
            insights.append(("🛡️", f"Conservative debt levels: {de_ratio:.2f} D/E ratio", "success"))
        elif de_ratio <= 0.6:
            insights.append(("✅", f"Healthy debt levels: {de_ratio:.2f} D/E ratio", "info"))
        elif de_ratio <= 1.0:
            insights.append(("⚠️", f"Moderate debt: {de_ratio:.2f} D/E ratio", "warning"))
        else:
            insights.append(("🔴", f"High debt levels: {de_ratio:.2f} D/E ratio", "danger"))

        # Liquidity insights
        if current_ratio >= 2.0:
            insights.append(("💧", f"Strong liquidity: {current_ratio:.2f} current ratio", "success"))
        elif current_ratio >= 1.5:
            insights.append(("💦", f"Good liquidity: {current_ratio:.2f} current ratio", "info"))
        elif current_ratio >= 1.2:
            insights.append(("⚠️", f"Adequate liquidity: {current_ratio:.2f} current ratio", "warning"))
        else:
            insights.append(("🚨", f"Liquidity concerns: {current_ratio:.2f} current ratio", "danger"))

    # Efficiency Metrics Analysis (COPY FROM ORIGINAL)
    if 'efficiency_metrics' in details and 'error' not in details['efficiency_metrics']:
        eff_data = details['efficiency_metrics']
        roe = eff_data.get('roe', 0)
        efficiency = eff_data.get('efficiency', 'Unknown')

        # ROE insights
        if roe > 20:
            insights.append(("🏆", f"Exceptional ROE: {roe:.1f}% return on equity", "success"))
        elif roe > 15:
            insights.append(("💪", f"Strong ROE: {roe:.1f}% return on equity", "success"))
        elif roe > 10:
            insights.append(("👍", f"Good ROE: {roe:.1f}% return on equity", "info"))
        elif roe > 5:
            insights.append(("📊", f"Fair ROE: {roe:.1f}% return on equity", "warning"))
        else:
            insights.append(("📉", f"Low ROE: {roe:.1f}% return on equity", "danger"))

    # Risk Assessment (COPY FROM ORIGINAL)
    risk_info = details.get('risk_assessment', {})
    if risk_info:
        risk_level = risk_info.get('level', 'Unknown')
        risk_factors = risk_info.get('factors', [])

        if risk_level == 'High':
            insights.append(("🚨", f"High risk profile: {len(risk_factors)} major concerns", "danger"))
        elif risk_level == 'Medium':
            insights.append(("⚠️", f"Moderate risk profile: {len(risk_factors)} areas of concern", "warning"))
        else:
            insights.append(("✅", "Low risk profile: stable financial position", "success"))

    # Limit insights to top 8 most important (AS ORIGINAL)
    insights = insights[:8]

    if not insights:
        return [
            dbc.Alert([
                html.I(className="fas fa-info-circle me-2"),
                "Performance analysis completed, but no specific insights generated from available data."
            ], color="info", className="mb-3")
        ]

    # Create the FULL insights section (AS ORIGINAL)
    return [
        html.Div([
            dbc.Alert([
                html.Span(icon, style={'marginRight': '10px', 'fontSize': '1.2rem'}),
                html.Span(text, style={'fontSize': '0.9rem', 'fontWeight': '500'})
            ], color=color, style={
                'margin': '5px 0',
                'padding': '12px 15px',
                'borderRadius': '8px',
                'border': f'2px solid var(--bs-{color})',
                'backgroundColor': f'rgba(var(--bs-{color}-rgb), 0.6)'
            })
            for icon, text, color in insights
        ])
    ]



def create_high_contrast_metrics_summary(details, metrics_breakdown):
    """Create HIGH CONTRAST key metrics summary table"""
    key_metrics = []

    # Extract key metrics from details and breakdown
    if 'revenue_growth' in details and 'error' not in details['revenue_growth']:
        revenue_data = details['revenue_growth']
        cagr = revenue_data.get('cagr', 0)
        years_analyzed = revenue_data.get('years_analyzed', 'N/A')
        key_metrics.append({"metric": "Revenue CAGR", "value": f"{cagr:.1f}%", "status": f"{years_analyzed}Y Span"})

    if 'profitability' in details and 'error' not in details['profitability']:
        profit_data = details['profitability']
        op_margin = profit_data.get('operating_margin', 0)
        net_margin = profit_data.get('net_margin', 0)
        classification = profit_data.get('classification', 'Unknown')
        key_metrics.extend([
            {"metric": "Operating Margin", "value": f"{op_margin:.1f}%", "status": classification},
            {"metric": "Net Margin", "value": f"{net_margin:.1f}%", "status": classification}
        ])

    if 'cash_generation' in details and 'error' not in details['cash_generation']:
        cash_data = details['cash_generation']
        conversion = cash_data.get('cash_conversion', 0)
        fcf_margin = cash_data.get('fcf_margin', 0)
        quality = cash_data.get('quality', 'Unknown')  # ✅ Fixed cut-off
        key_metrics.extend([
            {"metric": "Cash Conversion", "value": f"{conversion:.2f}x", "status": quality},
            {"metric": "FCF Margin", "value": f"{fcf_margin:.1f}%", "status": quality}
        ])

    if 'financial_stability' in details and 'error' not in details['financial_stability']:
        stability_data = details['financial_stability']
        de_ratio = stability_data.get('debt_equity_ratio', 0)
        current_ratio = stability_data.get('current_ratio', 0)
        key_metrics.extend([
            {"metric": "Debt/Equity Ratio", "value": f"{de_ratio:.2f}", "status": "Stability Check"},
            {"metric": "Current Ratio", "value": f"{current_ratio:.2f}", "status": "Liquidity Check"}
        ])

    # Build the High Contrast Table Component
    table_header = [
        html.Thead(html.Tr([
            html.Th("Metric", scope="col", style={'color': '#00FF88', 'fontWeight': 'bold'}),
            html.Th("Value", scope="col", style={'color': '#00FF88', 'fontWeight': 'bold'}),
            html.Th("Status / Details", scope="col", style={'color': '#00FF88', 'fontWeight': 'bold'})
        ]))
    ]

    rows = []
    for m in key_metrics:
        rows.append(html.Tr([
            html.Td(m['metric'], style={'color': '#FFFFFF', 'fontWeight': '500'}),
            html.Td(m['value'], style={'color': '#00FF88', 'fontWeight': '900', 'fontSize': '1.1rem'}),
            html.Td(m['status'], style={'color': '#CCCCCC'})
        ]))

    return dbc.Table(
        table_header + [html.Tbody(rows)],
        bordered=True,
        hover=True,
        responsive=True,
        striped=True,
        style={'backgroundColor': '#1e2126', 'borderColor': '#444', 'marginTop': '10px'}
    )


# ============================================================================
# UPDATE create_enhanced_trend_indicator FOR WIDER CHART
# ============================================================================

def create_enhanced_trend_indicator(financial_data, details):
    """Create enhanced trend visualization with WIDER chart for better display"""
    try:
        # ✅ ENHANCED: Better data validation and error handling
        revenues = financial_data.get('revenue', []) if financial_data else []
        years = financial_data.get('years', []) if financial_data else []

        print(f"🔧 Trend Indicator: {len(revenues)} revenue points, {len(years)} years")

        if len(revenues) < 2 or len(years) < 2:
            print("❌ Insufficient trend data - showing placeholder")
            return html.Div([
                html.Div([
                    html.I(className="fas fa-chart-line",
                           style={'fontSize': '2rem', 'color': '#c9d1d9', 'marginBottom': '10px'}),
                    html.P("Insufficient data for trend analysis",
                           style={'color': '#888', 'fontSize': '0.9rem', 'textAlign': 'center'}),
                    html.P(f"Available: {len(revenues)} revenue points, {len(years)} years",
                           style={'color': '#666', 'fontSize': '0.8rem', 'textAlign': 'center'})
                ], style={'textAlign': 'center', 'padding': '20px'})
            ], style={
                'backgroundColor': 'rgba(255,255,255,0.04)',
                'borderRadius': '12px',
                'border': '1px solid rgba(255,255,255,0.1)',
                'height': '180px',
                'width': '95%',
                'display': 'flex',
                'alignItems': 'center',
                'justifyContent': 'center',
                'margin': '0 auto'
            })

        # ✅ CLEAN DATA: Remove None values and ensure equal lengths
        clean_revenues = []
        clean_years = []

        for i, (rev, year) in enumerate(zip(revenues, years)):
            if rev is not None and not (isinstance(rev, float) and np.isnan(rev)):
                clean_revenues.append(float(rev))
                clean_years.append(str(year))

        print(f"🧹 Clean data: {len(clean_revenues)} revenue points, {len(clean_years)} years")

        if len(clean_revenues) < 2:
            print("❌ Insufficient clean data - showing placeholder")
            return html.Div([
                html.Div([
                    html.I(className="fas fa-chart-line",
                           style={'fontSize': '2rem', 'color': '#c9d1d9', 'marginBottom': '10px'}),
                    html.P("Insufficient clean data for trend analysis",
                           style={'color': '#888', 'fontSize': '0.9rem', 'textAlign': 'center'}),
                ], style={'textAlign': 'center', 'padding': '20px'})
            ], style={
                'backgroundColor': 'rgba(255,255,255,0.04)',
                'borderRadius': '12px',
                'border': '1px solid rgba(255,255,255,0.1)',
                'height': '180px',
                'width': '95%',
                'display': 'flex',
                'alignItems': 'center',
                'justifyContent': 'center',
                'margin': '0 auto'
            })

        # Use last 6 years or all available data
        display_years = clean_years[-6:] if len(clean_years) > 6 else clean_years
        display_revenues = clean_revenues[-6:] if len(clean_revenues) > 6 else clean_revenues

        # Convert revenues to billions for better display
        display_revenues_billions = [rev / 1_000_000_000 for rev in display_revenues]

        # ✅ SAFE: Handle details parameter
        revenue_growth = details.get('revenue_growth', {}) if details else {}
        cagr = revenue_growth.get('cagr', 0)
        trend_direction = revenue_growth.get('trend', 'Unknown')

        # Determine trend color
        if cagr > 5:
            trend_color = '#00FF88'
        elif cagr > 0:
            trend_color = '#88FF88'
        elif cagr > -5:
            trend_color = '#FFAA00'
        else:
            trend_color = '#FF4444'

        # ✅ CREATE THE CHART
        fig = go.Figure()

        # Main revenue line
        fig.add_trace(go.Scatter(
            x=display_years,
            y=display_revenues_billions,
            mode='lines+markers',
            line=dict(color=trend_color, width=4, shape='spline'),
            marker=dict(color=trend_color, size=8, line=dict(color='white', width=2)),
            name='Revenue',
            hovertemplate='<b>%{x}</b><br>Revenue: $%{y:.1f}B<extra></extra>'
        ))

        # Add trend line if enough data
        if len(display_revenues_billions) >= 3:
            import numpy as np
            z = np.polyfit(range(len(display_revenues_billions)), display_revenues_billions, 1)
            trend_line = np.poly1d(z)(range(len(display_revenues_billions)))

            fig.add_trace(go.Scatter(
                x=display_years,
                y=trend_line,
                mode='lines',
                line=dict(color=trend_color, width=2, dash='dash'),
                name='Trend',
                opacity=0.7,
                hovertemplate='<b>Trend Line</b><extra></extra>'
            ))

        # ✅ ENHANCED LAYOUT
        fig.update_layout(
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            font={'color': "white", 'family': 'Arial'},
            margin=dict(l=30, r=30, t=50, b=40),
            height=180,
            showlegend=False,
            title=dict(
                text=f"<b style='color:{trend_color}'>📈 Revenue Trend</b><br><span style='font-size:12px;color:#ccc'>{trend_direction} • {cagr:+.1f}% CAGR</span>",
                font=dict(size=14),
                x=0.5,
                y=0.92
            ),
            xaxis=dict(
                showgrid=True,
                gridcolor='rgba(255,255,255,0.1)',
                showticklabels=True,
                tickfont=dict(size=10, color='#ccc'),
                color='#ccc',
                tickangle=45
            ),
            yaxis=dict(
                showgrid=True,
                gridcolor='rgba(255,255,255,0.1)',
                showticklabels=True,
                tickfont=dict(size=10, color='#ccc'),
                color='#ccc',
                tickformat='$,.1f',
                title=dict(text='Revenue (B)', font=dict(size=10, color='#ccc'))
            ),
            hovermode='x unified'
        )

        print(f"✅ Chart created successfully with {len(display_revenues_billions)} data points")

        # ✅ RETURN THE CHART COMPONENT
        return html.Div([
            dcc.Graph(
                figure=fig,
                config={'displayModeBar': False, 'staticPlot': False},
                style={'height': '180px', 'width': '100%'}
            )
        ], style={
            'backgroundColor': 'rgba(255,255,255,0.04)',
            'borderRadius': '12px',
            'border': f'1px solid {trend_color}40',
            'padding': '10px',
            'height': '180px',
            'width': '95%',
            'margin': '0 auto'
        })

    except Exception as e:
        print(f"❌ Error creating trend chart: {e}")
        import traceback
        print(f"Full traceback: {traceback.format_exc()}")

        return html.Div([
            html.P(f"Trend analysis error: {str(e)}",
                   style={'textAlign': 'center', 'color': '#FF4444', 'padding': '20px'})
        ], style={
            'backgroundColor': 'rgba(255,255,255,0.04)',
            'borderRadius': '12px',
            'height': '180px',
            'width': '95%',
            'margin': '0 auto'
        })


def create_risk_assessment_section(risk_data):
    """Create enhanced risk assessment visualization"""
    if not risk_data or not risk_data.get('factors'):
        return html.Div()

    risk_level = risk_data.get('level', 'Unknown')
    risk_factors = risk_data.get('factors', [])
    risk_count = len(risk_factors)

    # Risk level styling
    if risk_level == 'High':
        risk_color = '#FF4444'
        risk_icon = '🚨'
        risk_bg = 'rgba(255,68,68,0.1)'
    elif risk_level == 'Medium':
        risk_color = '#FFAA00'
        risk_icon = '⚠️'
        risk_bg = 'rgba(255,170,0,0.1)'
    else:
        risk_color = '#00FF88'
        risk_icon = '✅'
        risk_bg = 'rgba(0,255,136,0.1)'

    return html.Div([
        html.H6([
            html.I(className="fas fa-shield-alt me-2"),
            f"{risk_icon} Risk Assessment"
        ], style={'color': risk_color, 'marginBottom': '15px', 'textAlign': 'center', 'fontWeight': 'bold'}),

        html.Div([
            html.Div([
                html.H4(risk_level, style={'color': risk_color, 'marginBottom': '5px', 'fontWeight': 'bold'}),
                html.P(f"{risk_count} risk factor{'s' if risk_count != 1 else ''} identified",
                       style={'color': '#CCCCCC', 'fontSize': '0.9rem', 'margin': '0'})
            ], style={'textAlign': 'center', 'marginBottom': '15px'}),

            # Risk factors list
            html.Div([
                html.P([
                    html.Span("• ", style={'color': risk_color, 'fontWeight': 'bold'}),
                    factor
                ], style={'color': '#FFFFFF', 'fontSize': '0.85rem', 'margin': '5px 0'})
                for factor in risk_factors[:5]  # Show top 5 risk factors
            ]) if risk_factors else html.Div()
        ], style={
            'backgroundColor': risk_bg,
            'border': f'1px solid {risk_color}40',
            'borderRadius': '10px',
            'padding': '15px'
        })
    ], style={'marginBottom': '25px'})


def create_enhanced_health_error_card(details=None):
    """Create enhanced error card with better diagnostics"""
    error_msg = "Financial health analysis unavailable"
    if details and 'error' in details:
        error_details = details['error']
        if 'insufficient' in error_details.lower():
            error_msg = "Insufficient historical data for comprehensive analysis"
        elif 'missing' in error_details.lower():
            error_msg = "Critical financial data missing"
        else:
            error_msg = f"Analysis error: {error_details}"

    return dbc.Card([
        dbc.CardBody([
            html.Div([
                html.Div([
                    html.I(className="fas fa-exclamation-triangle",
                           style={'fontSize': '3rem', 'color': '#FF6B6B', 'marginBottom': '15px'}),
                    html.H4("Financial Health Analysis Unavailable",
                            style={'color': '#FF6B6B', 'textAlign': 'center', 'marginBottom': '15px'}),
                    html.P(error_msg, style={'color': '#CCCCCC', 'textAlign': 'center', 'fontSize': '1.1rem',
                                             'marginBottom': '20px'}),

                    dbc.Alert([
                        html.I(className="fas fa-info-circle me-2"),
                        "This typically occurs when:",
                        html.Ul([
                            html.Li("Less than 2-3 years of financial data available"),
                            html.Li("Key financial metrics are missing or invalid"),
                            html.Li("Data quality issues prevent reliable calculations")
                        ], style={'marginTop': '10px', 'marginBottom': '0'})
                    ], color="info", style={'textAlign': 'left'})
                ], style={'textAlign': 'center'})
            ])
        ])
    ], style={
        'backgroundColor': '#1e2126',
        'border': '2px solid #FF6B6B',
        'borderRadius': '15px',
        'margin': '20px 0',
        'boxShadow': '0 8px 25px rgba(255,107,107,0.2)'
    })



def create_compact_metric_gauge(name, score, icon, details):
    if score >= 80:
        primary_color = '#00FF88'
        status = 'Excellent'
        glow_color = '#00FF8855'
    elif score >= 60:
        primary_color = '#66DD00'
        status = 'Good'
        glow_color = '#66DD0055'
    elif score >= 40:
        primary_color = '#FFB000'
        status = 'Fair'
        glow_color = '#FFB00055'
    else:
        primary_color = '#FF4444'
        status = 'Poor'
        glow_color = '#FF444455'

    # Calculate angle for the gauge (180 degrees total, from 0 to 180)
    angle = (score / 100) * 180

    # Draw gauge with Plotly (dcc.Graph)
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        domain={'x': [0, 1], 'y': [0, 1]},
        number={
            'suffix': "/100",
            'font': {'size': 26, 'color': primary_color, 'family': 'Arial Black'}
        },
        gauge={
            'axis': {
                'range': [0, 100],
                'tickwidth': 2,
                'tickcolor': "#444",
                'tickfont': {'size': 12, 'color': '#666'}
            },
            'bar': {
                'color': primary_color,
                'thickness': 0.4,
                'line': {'color': primary_color, 'width': 2}
            },
            'bgcolor': "#1a1a1a",
            'borderwidth': 3,
            'bordercolor': "#333",
            'steps': [
                {'range': [0, 20], 'color': '#2d1010'},  # Dark red background
                {'range': [20, 40], 'color': '#331100'},  # Dark orange background
                {'range': [40, 60], 'color': '#2d2200'},  # Dark yellow background
                {'range': [60, 80], 'color': '#112200'},  # Dark green background
                {'range': [80, 100], 'color': '#001122'},  # Dark cyan background
            ],
            'threshold': {
                'line': {'color': '#ffffff', 'width': 4},
                'thickness': 0.9,
                'value': score
            }
        }
    ))

    # Add animation and styling
    fig.update_layout(
        margin=dict(l=6, r=8, t=5, b=5),
        height=97,
        paper_bgcolor="#1a1a1a",
        font={'color': primary_color, 'family': 'Arial Black'},
        transition={'duration': 800, 'easing': 'cubic-in-out'}
    )

    # Compose gauge card with enhanced styling
    card = html.Div([
        html.Div([
            html.Span(icon, style={
                'fontSize': '1.1rem',
                'marginRight': '8px',
                'filter': f'drop-shadow(0 0 4px {primary_color})'
            }),
            html.Span(name, style={
                'fontSize': '1rem',
                'fontWeight': '700',
                'color': '#fff',
                'textShadow': f'0 0 8px {primary_color}66'
            }),
        ], style={
            'textAlign': 'center',
            'marginBottom': '8px',
            'transition': 'all 0.3s ease'
        }),
        dcc.Graph(
            figure=fig,
            config={'displayModeBar': False},
            style={'transition': 'transform 0.3s ease'}
        ),
        html.Div([
            html.Div(f"{score}/100", style={
                'color': primary_color,
                'fontWeight': '900',
                'fontSize': '1rem',
                'textShadow': f'0 0 6px {primary_color}',
                'animation': 'pulse 2s infinite'
            }),
            html.Div(status, style={
                'fontSize': '0.8rem',
                'color': primary_color,
                'fontWeight': '600',
                'marginTop': '2px'
            }),
        ], style={'textAlign': 'center'})
    ], style={
        'background': f'linear-gradient(145deg, #1a1f26, #0f1419)',
        'borderRadius': '15px',
        'padding': '12px',
        'boxShadow': f'0 8px 32px {glow_color}, inset 0 1px 0 rgba(255,255,255,0.1)',
        'border': f'1px solid {primary_color}33',
        'transition': 'all 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
        'cursor': 'pointer',
        'position': 'relative',
        'overflow': 'hidden'
    }, className='gauge-card')

    return card












def create_enhanced_gauge_chart(score, title, color):
    """Create enhanced plotly gauge chart"""
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        domain={'x': [0, 1], 'y': [0, 1]},
        number={
            'valueformat': '.1f',
            'font': {'size': 24, 'color': color, 'family': 'Arial Black'},
            'suffix': ""
        },
        title={
            'text': f"<b style='font-size:14px;color:#fff'>{title}</b>",
            'font': {'size': 14}
        },
        gauge={
            'axis': {
                'range': [0, 100],
                'tickwidth': 1,
                'tickcolor': "rgba(255,255,255,0.3)",
                'tickfont': {'size': 10, 'color': 'rgba(255,255,255,0.6)'}
            },
            'bar': {'color': color, 'thickness': 0.25},
            'bgcolor': 'rgba(30,35,45,0.8)',
            'borderwidth': 2,
            'bordercolor': 'rgba(255,255,255,0.1)',
            'steps': [
                {'range': [0, 30], 'color': "rgba(255,68,68,0.15)"},
                {'range': [30, 55], 'color': "rgba(255,170,0,0.15)"},
                {'range': [55, 75], 'color': "rgba(255,255,136,0.15)"},
                {'range': [75, 100], 'color': "rgba(0,255,136,0.15)"}
            ],
            'threshold': {
                'line': {'color': "white", 'width': 3},
                'thickness': 0.8,
                'value': score
            }
        }
    ))

    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font={'color': "white", 'family': 'Arial'},
        margin=dict(l=10, r=10, t=10, b=10),
        height=200,
        width=150
    )
    return fig






def create_overall_trend_indicator(financial_data):
    """Create an overall trend visualization"""
    try:
        revenues = financial_data.get('revenue', [])
        if len(revenues) < 3:
            return html.Div("Insufficient data", style={'textAlign': 'center', 'color': '#888'})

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
        return html.Div(f"Trend data unavailable", style={'textAlign': 'center', 'color': '#888'})







def create_health_error_card(details=None):
    if details and 'error' in details:
        # Show the error somewhere, or log it
        pass
    """Create error card when health analysis fails"""
    return dbc.Card([
        dbc.CardBody([
            html.Div([
                html.H4([
                    html.Span("❌", style={'fontSize': '2rem', 'marginRight': '10px'}),
                    "Financial Health Analysis Unavailable"
                ], style={'color': '#FF4444', 'textAlign': 'center'}),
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

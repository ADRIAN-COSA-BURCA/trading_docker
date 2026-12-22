# trading_modular/tab_layouts.py

import dash
from dash import html, dcc
from dash import dash_table
import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
import json
from io import StringIO
from functools import lru_cache
import logging
from typing import Dict, List, Optional, Tuple, Any
import gc
import weakref

from uk_stock_utils import is_uk_stock, format_uk_price, convert_uk_price

# Configure logging for performance monitoring
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import all specialized chart and layout helpers just as in your main_code.py

from ui_layouts import create_summary_layout
from ui_components import create_financial_cards_section, create_financial_modal, create_news_tab_content


from charts import (
    create_price_chart, create_macd_chart, create_bollinger_bands_chart,
    create_stochastic_chart, create_aroon_chart, create_mfi_chart, create_ema_chart,
    create_ichimoku_chart, create_atr_chart, create_choppiness_chart,
    create_rolling_correlation_chart, create_correlation_price_chart, create_correlation_heatmap,
    create_macro_risk_gauge, create_multi_asset_comparison_chart, create_uk_comparison_chart
)
from analysis_engine import *
from candlestick_logic import identify_candlestick_patterns, generate_enhanced_pattern_table
from correlation_analysis import (
    fetch_multi_asset_comparison_data, fetch_uk_comparison_data,
    get_macro_risk_gauge_enhanced, detect_regime_shift, calculate_rolling_correlation,
    calculate_diversification_impact
)

from data_processors import create_fibonacci_chart
from data_fetchers import fetch_financial_data
from news_feed import fetch_headlines

# Global cache for expensive computations with memory management
_CACHE = weakref.WeakValueDictionary()
_CACHE_MAX_SIZE = 100


def _manage_cache():
    """Manage cache size to prevent memory bloat"""
    if len(_CACHE) > _CACHE_MAX_SIZE:
        # Remove oldest 20% of entries (simple cleanup)
        keys_to_remove = list(_CACHE.keys())[:int(_CACHE_MAX_SIZE * 0.2)]
        for key in keys_to_remove:
            _CACHE.pop(key, None)
        gc.collect()


@lru_cache(maxsize=50)
def _cached_dataframe_operations(data_hash: str, operation: str) -> Any:
    """Cache expensive DataFrame operations"""
    pass  # Implementation depends on specific operations


def _get_cache_key(*args) -> str:
    """Generate cache key from arguments"""
    return str(hash(str(args)))


def _safe_json_loads(json_str: str, default=None):
    """Safely load JSON with error handling"""
    try:
        if json_str:
            return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        pass
    return default or {}


def _optimize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Optimize DataFrame memory usage"""
    if df.empty:
        return df

    # Optimize dtypes
    for col in df.select_dtypes(include=['float64']).columns:
        df[col] = pd.to_numeric(df[col], downcast='float')

    for col in df.select_dtypes(include=['int64']).columns:
        df[col] = pd.to_numeric(df[col], downcast='integer')

    return df


def render_financials_tab(stored_data, symbol, info=None):
    """
    Render the new Financials tab with Financial Health Analysis and 5-Year Performance
    """
    try:
        if not stored_data:
            return html.Div([
                dbc.Alert([
                    html.I(className="fas fa-info-circle me-2"),
                    "Please analyze a stock first to view financial data."
                ], color="info", className="text-center")
            ], style={'padding': '40px'})

        # Get financial data from stored analysis data
        financial_data = stored_data.get('financial_data', {})

        # Create lazy-loading toggle card for Financial Health Analysis
        financial_health_toggle_card = dbc.Card([
            dbc.CardHeader([
                dbc.Row([
                    dbc.Col([
                        html.H2([
                            "🏥", " ", "Financial Health Analysis"
                        ], className="h6 mb-0", style={'color': 'white'}),
                    ], xs=12, md=8),
                    dbc.Col([
                        dbc.ButtonGroup([
                            dbc.Button([html.Span("📊", **{"aria-hidden": "true"}), html.Span("Load Financial Health Analysis", className="visually-hidden")],
                                       id="financial-health-load-btn",
                                       color="success", size="sm", outline=True,
                                       title="Load Financial Health Analysis"),
                            dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span("Minimize Financial Health Analysis", className="visually-hidden")],
                                       id="financial-health-minimize-btn",
                                       color="warning", size="sm", outline=True,
                                       title="Minimize", disabled=True),
                            dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span("Close Financial Health Analysis", className="visually-hidden")],
                                       id="financial-health-close-btn",
                                       color="danger", size="sm", outline=True,
                                       title="Close Analysis", disabled=True)
                        ], size="sm")
                    ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
                ])
            ]),
            dbc.Collapse([
                dbc.CardBody([
                    dcc.Loading([
                        html.Div(id="financial-health-content",
                                 style={'minHeight': '400px'})
                    ], type="default")
                ])
            ], id="financial-health-collapse", is_open=False)
        ], className="mb-4", style={
            'backgroundColor': '#1e2126',
            'border': '1px solid #8B8B8B',
            'borderRadius': '8px'
        })

        # FIXED: Simple container without duplicate header - let create_financial_cards_section handle everything
        financial_cards_container = html.Div(
            id="financial-cards-section",
            style={'minHeight': '400px'}
        )

        return html.Div([
            html.H3("💰 Comprehensive Financial Analysis",
                    className="text-center mb-4",
                    style={'color': '#00FF88', 'fontWeight': 'bold'}),

            # Financial Health Analysis (lazy-loaded)
            financial_health_toggle_card,

            # 5-Year Financial Performance - NO DUPLICATE HEADER, just the container
            financial_cards_container,

            # Financial modal for detailed charts
            create_financial_modal(),

            # Data storage for financial health
            dcc.Store(id='financial-health-data-store', data={
                'symbol': symbol,
                'financial_data': financial_data,
                'info': info or {},
                'revenue_data': financial_data.get('revenue', []),
                'years_data': financial_data.get('years', []),
                'period': 'annual'
            })
        ])

    except Exception as e:
        print(f"Error rendering financials tab: {e}")
        return html.Div([
            dbc.Alert([
                html.I(className="fas fa-exclamation-triangle me-2"),
                f"Error loading financials tab: {str(e)}"
            ], color="danger", className="text-center")
        ], style={'padding': '40px'})



def render_summary_tab(company_info_dict, data, period, symbol):
    """Render the summary tab with enhanced financial cards section - OPTIMIZED"""

    cache_key = _get_cache_key('summary', symbol, period)

    # Check cache first
    if cache_key in _CACHE:
        logger.info(f"Using cached summary for {symbol}")
        return _CACHE[cache_key]

    try:
        is_uk = is_uk_stock(symbol)
        # ✅ Create base layout without any financial data
        base_summary_layout = create_summary_layout(
            company_info_dict, data, period, symbol,
            financial_data=None,
            is_uk_stock=is_uk  # ✅ FIXED: This parameter was correct
        )

        ai_insights_card = dbc.Card([
            dbc.CardHeader(html.H2("🤖 AI Insights", className="h6 mb-0", style={'color': 'white'})),
            dbc.CardBody(dbc.Spinner(html.Div(id="ai-insights-content", **{"aria-live": "polite"}))),
            dcc.Interval(id="ai-insights-trigger", interval=600, n_intervals=0, max_intervals=1)
        ], id="ai-insights-card", className="mb-4",
            style={'backgroundColor': '#1e2126', 'border': '1px solid #00FF88', 'borderRadius': '8px'})

        
        inserted = False
        if hasattr(base_summary_layout, 'children') and isinstance(base_summary_layout.children, list):
            try:
                base_summary_layout.children.insert(1, ai_insights_card)
                result = base_summary_layout
                inserted = True
                logger.info(f"AI insights card inserted at position 1 for {symbol}")
            except Exception as insert_error:
                logger.warning(f"Could not insert AI card at position 1: {insert_error}")

        if not inserted:
            # Fallback: append as a sibling at the end (previous behavior)
            result = html.Div([base_summary_layout, ai_insights_card])
            logger.info(f"AI insights card appended at end (fallback) for {symbol}")

        # Cache result
        _CACHE[cache_key] = result
        _manage_cache()

        return result

    except Exception as e:
        logger.error(f"Error in render_summary_tab: {e}")
        return html.Div([html.H2("Error loading summary", className="h4", style={'color': 'red'})])






def render_analysis_tab(mtfa_data, summary_data, explanations_data):
    """Optimized analysis tab rendering with lazy loading for specified tables"""

    cache_key = _get_cache_key('analysis', str(mtfa_data), str(summary_data))

    if cache_key in _CACHE:
        return _CACHE[cache_key]

    try:
        # Pre-compute table data more efficiently (same as before)
        mtfa_table = []
        mtfa_columns = [{'name': 'Timeframe', 'id': 'Timeframe'}, {'name': 'Score', 'id': 'Score'}]

        # Get first frame more efficiently
        first_frame = next(iter(mtfa_data.values()), {}) if mtfa_data else {}

        if 'Summary' in first_frame:
            mtfa_columns.extend([
                {'name': indicator_name, 'id': indicator_name}
                for indicator_name in first_frame['Summary'].keys()
            ])

        # Build table data in single pass
        for tf_name, tf_content in mtfa_data.items():
            row = {'Timeframe': tf_name, 'Score': tf_content.get('Score')}
            if 'Summary' in tf_content:
                row.update(tf_content['Summary'])
            mtfa_table.append(row)

        # Pre-define common styles to avoid repetition
        cell_style = {
            'backgroundColor': '#1e2126',
            'color': 'white',
            'border': '1px solid #444',
            'textAlign': 'center',
            'fontFamily': 'Arial',
            'fontSize': '13px'
        }

        header_style = {'backgroundColor': '#2d3139', 'fontWeight': 'bold'}

        # Optimized conditional styling
        score_conditional = [
            {'if': {'column_id': 'Score'}, 'color': '#00FF88', 'fontWeight': 'bold'},
            {'if': {'filter_query': '{Score} < 4.5', 'column_id': 'Score'}, 'color': '#FF4444', 'fontWeight': 'bold'}
        ]

        # Configuration for lazy-loading tables
        analysis_tables_config = [
            {"id": "indicator-scores-table", "name": "Indicator Scores (Primary Timeframe)", "icon": "📋",
             "priority": "high", "data": summary_data},
            {"id": "detailed-explanations-table", "name": "Detailed Explanations", "icon": "💬", "priority": "medium",
             "data": explanations_data}
        ]

        # Create table toggle cards
        analysis_table_cards = []

        for table in analysis_tables_config:
            priority_color = {
                "high": "#00FF88",
                "medium": "#FFB84D",
                "low": "#8B8B8B"
            }.get(table["priority"], "#8B8B8B")

            card = dbc.Card([
                dbc.CardHeader([
                    dbc.Row([
                        dbc.Col([
                            html.H2([
                                table["icon"], " ", table["name"]
                            ], className="h6 mb-0", style={'color': 'white'}),
                            html.Small(f"Priority: {table['priority'].title()} | {len(table['data'])} rows",
                                       style={'color': priority_color})
                        ], xs=12, md=8),
                        dbc.Col([
                            dbc.ButtonGroup([
                                dbc.Button([html.Span("📊", **{"aria-hidden": "true"}), html.Span(f"Load {table['name']}", className="visually-hidden")],
                                           id=f"{table['id']}-load-btn",
                                           color="success", size="sm", outline=True,
                                           title="Load Table"),
                                dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span(f"Minimize {table['name']}", className="visually-hidden")],
                                           id=f"{table['id']}-minimize-btn",
                                           color="warning", size="sm", outline=True,
                                           title="Minimize", disabled=True),
                                dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span(f"Close {table['name']}", className="visually-hidden")],
                                           id=f"{table['id']}-close-btn",
                                           color="danger", size="sm", outline=True,
                                           title="Close Table", disabled=True)
                            ], size="sm")
                        ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
                    ])
                ]),
                dbc.Collapse([
                    dbc.CardBody([
                        dcc.Loading([
                            html.Div(id=f"{table['id']}-content",
                                     style={'minHeight': '300px'})
                        ], type="default")
                    ])
                ], id=f"{table['id']}-collapse", is_open=False)
            ], className="mb-3", style={
                'backgroundColor': '#1e2126',
                'border': f'1px solid {priority_color}',
                'borderRadius': '8px'
            })

            analysis_table_cards.append(card)

        # Build the result with static Multi-Timeframe table + lazy-loading tables
        result = html.Div([
            dbc.Row([
                dbc.Col([
                    html.H2("⏳ Multi-Timeframe Signal Alignment", className="h4 mb-3"),
                    dash_table.DataTable(
                        data=mtfa_table,
                        columns=mtfa_columns,
                        style_table={'overflowX': 'auto'},
                        style_cell=cell_style,
                        style_header=header_style,
                        style_data_conditional=score_conditional,
                        virtualization=True,
                        page_action="native",
                        page_size=20
                    )
                ], width=12)
            ], className="mb-4"),

            html.Hr(style={'borderColor': '#555'}),

            # LAZY LOADING SECTION: Header with bulk controls
            dbc.Row([
                dbc.Col([
                    html.H2("📊 Detailed Analysis Tables", className="h4 mb-3"),
                    html.P(
                        "Click to load analysis tables on demand.",
                        style={'color': '#CCCCCC'})
                ], width=8),
                dbc.Col([
                    dbc.ButtonGroup([
                        dbc.Button("Load High Priority", id="load-high-priority-analysis",
                                   color="success", size="sm"),
                        dbc.Button("Load All Tables", id="load-all-analysis-tables",
                                   color="info", size="sm"),
                        dbc.Button("Close All", id="close-all-analysis-tables",
                                   color="danger", size="sm")
                    ], className="float-end")
                ], width=4)
            ], className="mb-4"),

            # Memory usage indicator
            dbc.Alert([
                html.Span(id="analysis-memory-usage-indicator", children="Memory Usage: Optimal"),
            ], color="info", id="analysis-memory-alert"),

            # Table cards
            html.Div(analysis_table_cards),

            # Hidden data storage
            dcc.Store(id='analysis-tables-data-store', data={
                'summary_data': summary_data,
                'explanations_data': explanations_data
            })
        ])

        _CACHE[cache_key] = result
        _manage_cache()
        return result

    except Exception as e:
        logger.error(f"Error in render_analysis_tab: {e}")
        return html.Div([html.H2("Error loading analysis", className="h4", style={'color': 'red'})])


def render_charts_tab_optimized(data, indicators, rsi_fig):
    """Optimized charts tab with lazy loading and individual chart controls"""

    # Chart configurations with lazy loading
    charts_config = [
        {"id": "price-chart", "name": "Price Chart", "icon": "📈", "priority": "high"},
        {"id": "fibonacci-chart", "name": "Fibonacci Chart", "icon": "🌀", "priority": "high"},
        {"id": "rsi-chart", "name": "RSI Chart", "icon": "📊", "priority": "high"},
        {"id": "choppiness-chart", "name": "Choppiness Chart", "icon": "🌊", "priority": "high"},
        {"id": "macd-chart", "name": "MACD Chart", "icon": "📉", "priority": "medium"},
        {"id": "bollinger-chart", "name": "Bollinger Bands", "icon": "📏", "priority": "medium"},
        {"id": "stochastic-chart", "name": "Stochastic", "icon": "📋", "priority": "medium"},
        {"id": "aroon-chart", "name": "Aroon", "icon": "🔄", "priority": "low"},
        {"id": "mfi-chart", "name": "MFI", "icon": "💰", "priority": "low"},
        {"id": "ema-chart", "name": "EMA", "icon": "📈", "priority": "low"},
        {"id": "ichimoku-chart", "name": "Ichimoku", "icon": "☁️", "priority": "low"},
        {"id": "atr-chart", "name": "ATR", "icon": "📐", "priority": "low"},
    ]

    # Create chart toggle cards
    chart_cards = []

    for chart in charts_config:
        priority_color = {
            "high": "#00FF88",
            "medium": "#FFB84D",
            "low": "#8B8B8B"
        }.get(chart["priority"], "#8B8B8B")

        card = dbc.Card([
            dbc.CardHeader([
                dbc.Row([
                    dbc.Col([
                        html.H2([
                            chart["icon"], " ", chart["name"]
                        ], className="h6 mb-0", style={'color': 'white'}),
                        html.Small(f"Priority: {chart['priority'].title()}",
                                   style={'color': priority_color})
                    ], xs=12, md=8),
                    dbc.Col([
                        dbc.ButtonGroup([
                            dbc.Button([html.Span("📊", **{"aria-hidden": "true"}), html.Span(f"Load {chart['name']}", className="visually-hidden")],
                                       id=f"{chart['id']}-load-btn",
                                       color="success", size="sm", outline=True,
                                       title="Load Chart"),
                            dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span(f"Minimize {chart['name']}", className="visually-hidden")],
                                       id=f"{chart['id']}-minimize-btn",
                                       color="warning", size="sm", outline=True,
                                       title="Minimize", disabled=True),
                            dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span(f"Close {chart['name']}", className="visually-hidden")],
                                       id=f"{chart['id']}-close-btn",
                                       color="danger", size="sm", outline=True,
                                       title="Close Chart", disabled=True)
                        ], size="sm")
                    ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
                ])
            ]),
            dbc.Collapse([
                dbc.CardBody([
                    dcc.Loading([
                        html.Div(id=f"{chart['id']}-content",
                                 style={'minHeight': '400px'})
                    ], type="default")
                ])
            ], id=f"{chart['id']}-collapse", is_open=False)
        ], className="mb-3", style={
            'backgroundColor': '#1e2126',
            'border': f'1px solid {priority_color}',
            'borderRadius': '8px'
        })

        chart_cards.append(card)

    return html.Div([
        # Header with bulk controls
        dbc.Row([
            dbc.Col([
                html.H2("📈 Technical Analysis Charts", className="h4 mb-3"),
                html.P("Click to load charts on demand. Charts are organized by priority to help manage resources.",
                       style={'color': '#CCCCCC'})
            ], width=8),
            dbc.Col([
                dbc.ButtonGroup([
                    dbc.Button("Load High Priority", id="load-high-priority",
                               color="success", size="sm"),
                    dbc.Button("Load All", id="load-all-charts",
                               color="info", size="sm"),
                    dbc.Button("Close All", id="close-all-charts",
                               color="danger", size="sm")
                ], className="float-end")
            ], width=4)
        ], className="mb-4"),

        # Memory usage indicator
        dbc.Alert([
            html.Span(id="memory-usage-indicator", children="Memory Usage: Optimal"),
        ], color="info", id="memory-alert"),

        # Chart cards
        html.Div(chart_cards),

        # Hidden data storage
        dcc.Store(id='charts-data-store', data={
            'data_df': data.to_dict('records') if hasattr(data, 'to_dict') else {},  # Changed from 'data'
            'data_df_index': data.index.astype(str).tolist() if hasattr(data, 'index') else [],
            # Changed from 'data_index'
            'indicators_df': indicators.to_dict('records') if hasattr(indicators, 'to_dict') else {},
            # Changed from 'indicators'
            'indicators_df_index': indicators.index.astype(str).tolist() if hasattr(indicators, 'index') else [],
            # Changed from 'indicators_index'
            'rsi_fig_json': rsi_fig.to_json() if hasattr(rsi_fig, 'to_json') else {}  # Changed from 'rsi_fig'
        })
    ])


def render_candlestick_tab(candlestick_data):
    """Optimized candlestick tab with lazy loading toggle for the pattern table"""

    # Handle None or empty data cases first
    if not candlestick_data or (hasattr(candlestick_data, '__len__') and len(candlestick_data) == 0):
        return html.Div([
            html.Div([
                html.I(className="fas fa-search no-data-icon"),
                html.H2("Enhanced Candlestick Patterns", className="h4 no-data-title"),
                html.P("❌ No high-confidence patterns detected.", className="no-data-message")
            ], className="no-data-container")
        ], className="candlestick-tab-wrapper")

    # Validate and sanitize data
    try:
        if isinstance(candlestick_data, (list, tuple)):
            data_list = list(candlestick_data)
        else:
            logger.warning(f"Unexpected candlestick_data type: {type(candlestick_data)}")
            data_list = []

        # Limit data size to prevent browser freezing
        if len(data_list) > 1000:
            logger.warning(f"Large candlestick dataset ({len(data_list)} patterns), limiting to 1000")
            data_list = data_list[:1000]

        # Validate data structure
        validated_data = []
        for i, row in enumerate(data_list):
            if isinstance(row, dict):
                clean_row = {
                    'Date': row.get('Date', ''),
                    'Pattern': row.get('Pattern', ''),
                    'Price': row.get('Price', 0),
                    'Status': row.get('Status', 'Info'),
                    'Description': str(row.get('Description', ''))[:300]
                }
                validated_data.append(clean_row)
            else:
                logger.warning(f"Invalid row format at index {i}: {type(row)}")
                continue

        if not validated_data:
            return html.Div([
                html.Div([
                    html.I(className="fas fa-exclamation-triangle no-data-icon"),
                    html.H2("Data Processing Error", className="h4 no-data-title"),
                    html.P("❌ Unable to process candlestick pattern data.", className="no-data-message")
                ], className="no-data-container")
            ], className="candlestick-tab-wrapper")

        # Create the lazy-loading toggle card
        candlestick_toggle_card = dbc.Card([
            dbc.CardHeader([
                dbc.Row([
                    dbc.Col([
                        html.H2([
                            "🕯️", " ", "Candlestick Patterns Table"
                        ], className="h6 mb-0", style={'color': 'white'}),
                        html.Small(f"Priority: High | {len(validated_data)} patterns detected",
                                   style={'color': '#00FF88'})
                    ], xs=12, md=8),
                    dbc.Col([
                        dbc.ButtonGroup([
                            dbc.Button([html.Span("📊", **{"aria-hidden": "true"}), html.Span("Load Candlestick Patterns Table", className="visually-hidden")],
                                       id="candlestick-table-load-btn",
                                       color="success", size="sm", outline=True,
                                       title="Load Pattern Table"),
                            dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span("Minimize Candlestick Patterns Table", className="visually-hidden")],
                                       id="candlestick-table-minimize-btn",
                                       color="warning", size="sm", outline=True,
                                       title="Minimize", disabled=True),
                            dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span("Close Candlestick Patterns Table", className="visually-hidden")],
                                       id="candlestick-table-close-btn",
                                       color="danger", size="sm", outline=True,
                                       title="Close Table", disabled=True)
                        ], size="sm")
                    ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
                ])
            ]),
            dbc.Collapse([
                dbc.CardBody([
                    dcc.Loading([
                        html.Div(id="candlestick-table-content",
                                 style={'minHeight': '400px'})
                    ], type="default")
                ])
            ], id="candlestick-table-collapse", is_open=False)
        ], className="mb-3", style={
            'backgroundColor': '#1e2126',
            'border': '1px solid #00FF88',
            'borderRadius': '8px'
        })

        return html.Div([
            # Header Section
            html.Div([
                html.Div([
                    html.I(className="fas fa-chart-candlestick",
                           style={'marginRight': '10px', 'color': '#10B981'}),
                    html.H2("Enhanced Candlestick Pattern Detection",
                            className="h4",
                            style={'display': 'inline', 'color': '#F9FAFB'})
                ], style={'marginBottom': '15px'}),

                html.Div([
                    html.H2("🕯️ Candlestick Pattern Analysis", className="h4 mb-3"),
                    html.P(
                        "Click to load the pattern analysis table on demand. This helps manage memory usage when analyzing large datasets.",
                        style={'color': '#CCCCCC'})
                ], className="mb-4"),

                # Memory usage indicator
                dbc.Alert([
                    html.Span(id="candlestick-memory-usage-indicator", children="Memory Usage: Optimal"),
                ], color="info", id="candlestick-memory-alert"),
            ], style={'padding': '15px', 'backgroundColor': '#1F2937', 'borderRadius': '8px', 'marginBottom': '15px'}),

            # Toggle card for the table
            candlestick_toggle_card,

            # Hidden data storage
            dcc.Store(id='candlestick-data-store', data=validated_data)
        ], style={'padding': '10px'})

    except Exception as e:
        logger.error(f"Error in render_candlestick_tab: {e}")
        import traceback
        logger.error(traceback.format_exc())

        return html.Div([
            html.H2("⚠️ Candlestick Tab Error", className="h4", style={'color': '#EF4444'}),
            html.P(f"Error: {str(e)}", style={'color': '#F9FAFB', 'backgroundColor': '#1F2937', 'padding': '10px'})
        ])


def render_news_tab():
    """Optimized news tab with caching"""
    cache_key = _get_cache_key('news')

    if cache_key in _CACHE:
        return _CACHE[cache_key]

    try:
        result = create_news_tab_content()
        _CACHE[cache_key] = result
        _manage_cache()
        return result
    except Exception as e:
        logger.error(f"Error in render_news_tab: {e}")
        return html.Div([html.H2("Error loading news", className="h4", style={'color': 'red'})])


def render_correlation_tab(stored_data, symbol):
    """Enhanced correlation tab with lazy loading for specified charts"""

    # Chart configurations for correlation analysis - ONLY the charts you specified
    correlation_charts_config = [
        {"id": "multi-asset-comparison-chart", "name": "Multi-Asset Performance", "icon": "🔄", "priority": "high"},
        {"id": "uk-comparison-chart", "name": "UK & Global Indices", "icon": "🇬🇧", "priority": "high"},
        {"id": "spy-correlation-chart", "name": "SPY Correlation", "icon": "📈", "priority": "high"},
        {"id": "vix-correlation-chart", "name": "VIX Correlation", "icon": "📊", "priority": "medium"},
        {"id": "gold-correlation-chart", "name": "Gold Correlation", "icon": "🥇", "priority": "medium"},
        {"id": "rolling-correlation-chart", "name": "Rolling Correlation", "icon": "🔄", "priority": "low"}
    ]

    # Create chart toggle cards (same structure as technical charts)
    correlation_chart_cards = []

    for chart in correlation_charts_config:
        priority_color = {
            "high": "#00FF88",
            "medium": "#FFB84D",
            "low": "#8B8B8B"
        }.get(chart["priority"], "#8B8B8B")

        card = dbc.Card([
            dbc.CardHeader([
                dbc.Row([
                    dbc.Col([
                        html.H2([
                            chart["icon"], " ", chart["name"]
                        ], className="h6 mb-0", style={'color': 'white'}),
                        html.Small(f"Priority: {chart['priority'].title()}",
                                   style={'color': priority_color})
                    ], xs=12, md=8),
                    dbc.Col([
                        dbc.ButtonGroup([
                            dbc.Button([html.Span("📊", **{"aria-hidden": "true"}), html.Span(f"Load {chart['name']}", className="visually-hidden")],
                                       id=f"{chart['id']}-load-btn",
                                       color="success", size="sm", outline=True,
                                       title="Load Chart"),
                            dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span(f"Minimize {chart['name']}", className="visually-hidden")],
                                       id=f"{chart['id']}-minimize-btn",
                                       color="warning", size="sm", outline=True,
                                       title="Minimize", disabled=True),
                            dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span(f"Close {chart['name']}", className="visually-hidden")],
                                       id=f"{chart['id']}-close-btn",
                                       color="danger", size="sm", outline=True,
                                       title="Close Chart", disabled=True)
                        ], size="sm")
                    ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
                ])
            ]),
            dbc.Collapse([
                dbc.CardBody([
                    dcc.Loading([
                        html.Div(id=f"{chart['id']}-content",
                                 style={'minHeight': '400px'})
                    ], type="default")
                ])
            ], id=f"{chart['id']}-collapse", is_open=False)
        ], className="mb-3", style={
            'backgroundColor': '#1e2126',
            'border': f'1px solid {priority_color}',
            'borderRadius': '8px'
        })

        correlation_chart_cards.append(card)

    # Initialize default values efficiently
    defaults = {
        'gauge_val': 50, 'gauge_color': 'grey', 'gauge_text': 'Data N/A', 'gauge_breakdown': {},
        'macro_risk_details': "**No risk decomposition available due to missing data.**"
    }

    # Get macro risk data and insights from stored data
    try:
        corr_prices_json = stored_data.get('correlation_price_data_json', '{}')
        corr_matrix_json = stored_data.get('correlation_matrix_json', '{}')

        if corr_prices_json and corr_matrix_json:
            # Load basic data for heatmap and gauge
            corr_prices = pd.read_json(StringIO(corr_prices_json), orient='split')
            corr_matrix = pd.read_json(StringIO(corr_matrix_json), orient='split')

            # Get or use stored macro risk data
            gauge_val = stored_data.get('gauge_val', 50)
            gauge_color = stored_data.get('gauge_color', 'grey')
            gauge_text = stored_data.get('gauge_text', 'Data N/A')
            gauge_breakdown = stored_data.get('gauge_breakdown', {})
            macro_risk_details = stored_data.get('macro_risk_details', defaults['macro_risk_details'])

            # Load insights
            insights_json = stored_data.get('correlation_insights', '{}')
            insights = _safe_json_loads(insights_json) if insights_json else {}

            if not insights or insights == {} or not any(insights.values()):
                logger.info(f"Generating ENHANCED correlation insights for {symbol}")
                try:
                    from correlation_analysis import generate_correlation_insights

                    # Generate ENHANCED insights including macro risk interpretations
                    insights = generate_correlation_insights(
                        corr_matrix,
                        symbol,
                        gauge_breakdown=gauge_breakdown,  # Pass macro risk breakdown
                        overall_score=gauge_val  # Pass overall macro risk score
                    )
                except ImportError:
                    logger.warning("correlation_analysis module not found, using stored insights")
                    insights = {}
                except Exception as e:
                    logger.warning(f"Insights generation failed: {e}")
                    insights = {}

            # Create static charts (heatmap and gauge)
            charts = {}
            try:
                charts['heatmap'] = create_correlation_heatmap(corr_matrix)
                charts['gauge'] = create_macro_risk_gauge(gauge_val, gauge_color, gauge_text)
            except Exception as e:
                logger.warning(f"Static chart creation failed: {e}")
                charts['heatmap'] = go.Figure().update_layout(title="Heatmap Unavailable", template='plotly_dark')
                charts['gauge'] = go.Figure().update_layout(title="Gauge Unavailable", template='plotly_dark')

        else:
            # No correlation data
            gauge_val, gauge_color, gauge_text, gauge_breakdown = defaults['gauge_val'], defaults['gauge_color'], \
            defaults['gauge_text'], defaults['gauge_breakdown']
            macro_risk_details = defaults['macro_risk_details']
            insights = {}
            charts = {
                'heatmap': go.Figure().update_layout(title="No Data Available", template='plotly_dark'),
                'gauge': go.Figure().update_layout(title="No Data Available", template='plotly_dark')
            }

    except Exception as e:
        logger.error(f"Error loading correlation data: {e}")
        gauge_val, gauge_color, gauge_text, gauge_breakdown = defaults['gauge_val'], defaults['gauge_color'], defaults[
            'gauge_text'], defaults['gauge_breakdown']
        macro_risk_details = defaults['macro_risk_details']
        insights = {}
        charts = {
            'heatmap': go.Figure().update_layout(title="Error Loading Data", template='plotly_dark'),
            'gauge': go.Figure().update_layout(title="Error Loading Data", template='plotly_dark')
        }

    # Build the main layout with lazy-loading section (interpretations are lazy-loaded via callback)
    lazy_charts_section = html.Div([
        # Header with bulk controls
        dbc.Row([
            dbc.Col([
                html.H2("📊 Correlation Analysis Charts", className="h4 mb-3"),
                html.P(
                    "Click to load correlation charts on demand. Charts are organized by priority to help manage resources.",
                    style={'color': '#CCCCCC'})
            ], width=8),
            dbc.Col([
                dbc.ButtonGroup([
                    dbc.Button("Load High Priority", id="load-high-priority-correlation",
                               color="success", size="sm"),
                    dbc.Button("Load All", id="load-all-correlation-charts",
                               color="info", size="sm"),
                    dbc.Button("Close All", id="close-all-correlation-charts",
                               color="danger", size="sm")
                ], className="float-end")
            ], width=4)
        ], className="mb-4"),

        # Memory usage indicator
        dbc.Alert([
            html.Span(id="correlation-memory-usage-indicator", children="Memory Usage: Optimal"),
        ], color="info", id="correlation-memory-alert"),

        # Chart cards
        html.Div(correlation_chart_cards)
    ])

    result = html.Div([
        html.H2("📊 Correlation & Multi-Asset Analysis",
                className="h4 mb-4 text-center", style={'color': '#00FF88'}),

        # Keep your existing static heatmap and gauge (NOT changed)
        dbc.Row([
            dbc.Col(
                dbc.Card([
                    dbc.CardBody([
                        dcc.Graph(figure=charts.get('heatmap', go.Figure()), style={"height": "520px"})
                    ])
                ], style={'minHeight': "550px", 'maxHeight': "550px", 'overflowY': 'auto',
                          'backgroundColor': '#1e2126',
                          'border': '1px solid #444',
                          'borderRadius': '8px'}),
                width=12, lg=7, className="mb-3"
            ),
            dbc.Col(
                dbc.Card([
                    dbc.CardBody([
                        dcc.Graph(figure=charts.get('gauge', go.Figure()), style={"height": "320px"}),
                        html.Div(
                            dcc.Markdown(macro_risk_details),
                            style={'backgroundColor': '#222', 'color': '#88FF88', 'padding': '12px',
                                   'borderRadius': '10px', 'marginTop': '10px'}
                        )
                    ])
                ], style={'minHeight': "550px", 'maxHeight': "550px", 'overflowY': 'auto',
                          'backgroundColor': '#1e2126',
                          'border': '1px solid #444',
                          'borderRadius': '8px'}),
                width=12, lg=5, className="mb-3"
            ),
        ], className="mb-4"),

        html.Hr(style={'borderColor': '#555'}),

        # Replace the old static charts with lazy-loading section
        lazy_charts_section,

        html.Hr(style={'borderColor': '#555'}),

        # Keep your existing interpretations section
        dbc.Card([
            dbc.CardHeader([
                dbc.Row([
                    dbc.Col([
                        html.H2("📑 Key Interpretations", className="h4 mb-0", style={'color': 'white'}),
                        html.Small("Includes Market Relationship, Fear Sensitivity, Macro Influence, etc.",
                                   style={'color': '#c9d1d9'})
                    ], xs=12, md=8),
                    dbc.Col([
                        dbc.ButtonGroup([
                            dbc.Button([html.Span("📑", **{"aria-hidden": "true"}), html.Span("Load Key Interpretations", className="visually-hidden")],
                                       id="load-key-interpretations-btn", color="success", size="sm", outline=True,
                                       title="Load Interpretations"),
                            dbc.Button([html.Span("🗕", **{"aria-hidden": "true"}), html.Span("Minimize Key Interpretations", className="visually-hidden")],
                                       id="minimize-key-interpretations-btn", color="warning", size="sm",
                                       outline=True,
                                       title="Minimize", disabled=True),
                            dbc.Button([html.Span("❌", **{"aria-hidden": "true"}), html.Span("Close Key Interpretations", className="visually-hidden")],
                                       id="close-key-interpretations-btn", color="danger", size="sm", outline=True,
                                       title="Close", disabled=True)
                        ], size="sm")
                    ], xs=12, md=4, className="text-md-end mt-2 mt-md-0")
                ])
            ]),
            dbc.Collapse(
                dbc.CardBody([
                    dcc.Loading([
                        html.Div(id="key-interpretations-content", style={'minHeight': '400px'})
                    ], type="circle")
                ]),
                id="key-interpretations-collapse",
                is_open=False
            )
        ], className="mb-4",
            style={'backgroundColor': '#1e2126', 'border': '1px solid #00FF88', 'borderRadius': '8px'}),

        # Hidden data storage for correlation charts
        dcc.Store(id='correlation-charts-data-store', data=stored_data),
        dcc.Store(id="interpretations-data-store", data=insights)
    ])

    return result


# Additional optimization utilities

def clear_cache():
    """Clear the global cache - useful for memory management"""
    global _CACHE
    _CACHE.clear()
    gc.collect()
    logger.info("Cache cleared")


def get_cache_stats():
    """Get cache statistics for monitoring"""
    return {
        'cache_size': len(_CACHE),
        'max_cache_size': _CACHE_MAX_SIZE
    }


def preload_common_data(symbols: List[str], periods: List[str]):
    """Preload commonly accessed data into cache"""
    logger.info(f"Preloading data for symbols: {symbols}, periods: {periods}")

    for symbol in symbols:
        for period in periods:
            try:
                # Preload summary data
                cache_key = _get_cache_key('summary', symbol, period)
                if cache_key not in _CACHE:
                    logger.info(f"Preloading summary for {symbol}-{period}")
                    # This would trigger the actual data loading and caching

                # Preload correlation data
                cache_key = _get_cache_key('correlation', symbol, period)
                if cache_key not in _CACHE:
                    logger.info(f"Preloading correlation for {symbol}-{period}")
                    # This would trigger the actual data loading and caching

            except Exception as e:
                logger.warning(f"Failed to preload data for {symbol}-{period}: {e}")
                continue


# Memory monitoring decorator
def monitor_memory(func):
    """Decorator to monitor memory usage of functions"""

    def wrapper(*args, **kwargs):
        import psutil
        import os

        process = psutil.Process(os.getpid())
        mem_before = process.memory_info().rss / 1024 / 1024  # MB

        result = func(*args, **kwargs)

        mem_after = process.memory_info().rss / 1024 / 1024  # MB
        mem_diff = mem_after - mem_before

        if mem_diff > 10:  # Log if memory usage increased by more than 10MB
            logger.warning(f"{func.__name__} used {mem_diff:.2f}MB additional memory")

        return result

    return wrapper

# Apply memory monitoring to render functions if needed
# render_correlation_tab = monitor_memory(render_correlation_tab)
# render_charts_tab = monitor_memory(render_charts_tab)




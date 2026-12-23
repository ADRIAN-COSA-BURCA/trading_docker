# trading_modular/main_code.py

from datetime import datetime, timezone
import datetime as dt_module
from io import StringIO
import sqlite3

import pandas as pd
from dotenv import load_dotenv
load_dotenv()
import dash
import dash_bootstrap_components as dbc
import logging
import plotly.graph_objects as go
import yfinance as yf
from dash import dash_table, dcc, html, no_update
from dash.dependencies import Input, Output, State

import analysis_callbacks
import db
from db import (
    get_previous_close_price, get_latest_volume, get_30day_avg_volume, get_financial_metrics, init_db
)
from db_favorites import (
    init_favorites_tables,
    get_favorite_lists,
    add_stock_to_favorites,
    get_favorite_stocks,
    create_favorite_list,
    delete_favorite_stock,
    delete_favorite_list
)

init_db()

init_favorites_tables()


# Import chart functions
from charts import (
    create_choppiness_chart, create_atr_chart,
    create_price_chart, create_macd_chart,
    create_bollinger_bands_chart, create_stochastic_chart, create_aroon_chart,
    create_mfi_chart, create_ema_chart, create_ichimoku_chart, create_rolling_correlation_chart,
    create_correlation_price_chart, create_multi_asset_comparison_chart, create_uk_comparison_chart
)

# Import correlation analysis
from correlation_analysis import (
    fetch_multi_asset_comparison_data,
    fetch_uk_comparison_data,
)

# Import news feed
from news_feed import fetch_headlines

# Import data fetchers
from data_fetchers import (
    get_market_status, ticker_manager,
    format_financial_value,
    update_favorite_stocks_data
)

# Import modularized components
from data_processors import (
    create_fibonacci_chart
)

from market_ticker import (
    fetch_market_data as ticker_fetch_market_data,
    create_ticker_item
)

from ui_layouts import create_main_layout, create_stats_card_grid
from ui_components import create_full_financial_chart, build_news_feed

from tab_layouts import (
    render_summary_tab,
    render_analysis_tab,
    render_charts_tab_optimized,
    render_candlestick_tab,
    render_news_tab,
    render_correlation_tab,
    render_financials_tab
)

# Initialize the Dash app
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP], suppress_callback_exceptions=True)
server = app.server

analysis_callbacks.register_analysis_callbacks(app)

app.title = "Stock Market Analytics Platform"

# Custom CSS styling
app.index_string = '''
<!DOCTYPE html>
<html lang="en">
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        {%css%}          
        
    </head>
    <body>
        <a href="#main-content" class="skip-link">Skip to main content</a>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
'''


# Dash Layout
app.layout = create_main_layout()
logger = logging.getLogger(__name__)

# Ticker update callback
@app.callback(
    [Output('ticker-content', 'children'), Output('market-status', 'children')],
    [Input('ticker-interval', 'n_intervals')]
)
def update_ticker(n):
    """Update ticker with fresh market data"""
    try:
        market_data = ticker_manager.get_data()

        if not market_data:
            market_data = ticker_fetch_market_data()  # Use the imported function

        ticker_items = []
        for item in market_data:
            ticker_items.append(create_ticker_item(item))

        # If no data, show loading message
        if not ticker_items:
            ticker_items = [html.Div("📊 Loading market data...",
                                     style={'color': '#FFFFFF', 'padding': '0 20px'})]

        # Duplicate for seamless scrolling
        ticker_content = ticker_items + ticker_items
        market_status = get_market_status()

        return ticker_content, market_status

    except Exception as e:
        print(f"Error updating ticker: {e}")
        return no_update, no_update


# Callback for updating the summary chart's time period ---
@app.callback(
    [
        Output('summary-chart-graph', 'figure', allow_duplicate=True),
        Output('summary-performance-display', 'children'),
        # Outputs for button styles
        Output('summary-1d', 'outline'), Output('summary-5d', 'outline'),
        Output('summary-1m', 'outline'), Output('summary-6m', 'outline'),
        Output('summary-1y', 'outline'), Output('summary-5y', 'outline'),
        Output('summary-max', 'outline'),
        Output('summary-1d', 'color'), Output('summary-5d', 'color'),
        Output('summary-1m', 'color'), Output('summary-6m', 'color'),
        Output('summary-1y', 'color'), Output('summary-5y', 'color'),
        Output('summary-max', 'color'),
    ],
    [
        Input('summary-1d', 'n_clicks'), Input('summary-5d', 'n_clicks'),
        Input('summary-1m', 'n_clicks'), Input('summary-6m', 'n_clicks'),
        Input('summary-1y', 'n_clicks'), Input('summary-5y', 'n_clicks'),
        Input('summary-max', 'n_clicks'),
    ],
    [State('summary-chart-data-store', 'data'),
     State('summary-chart-collapse', 'is_open')],  # Add collapse state
    prevent_initial_call=True
)
def update_summary_chart_lazy(n1d, n5d, n1m, n6m, n1y, n5y, nmax, stored_data, chart_is_open):
    # Only update if chart is actually loaded
    if not chart_is_open:
        raise dash.exceptions.PreventUpdate

    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]
    symbol = stored_data.get('symbol')
    previous_close = stored_data.get('previous_close')

    if not symbol:
        raise dash.exceptions.PreventUpdate

    period_map = {
        'summary-1d': {'period': '1d', 'interval': '5m'},
        'summary-5d': {'period': '5d', 'interval': '30m'},
        'summary-1m': {'period': '1mo', 'interval': '90m'},
        'summary-6m': {'period': '6mo', 'interval': '1d'},
        'summary-1y': {'period': '1y', 'interval': '1d'},
        'summary-5y': {'period': '5y', 'interval': '1wk'},
        'summary-max': {'period': 'max', 'interval': '1mo'},
    }

    settings = period_map.get(button_id, period_map['summary-1y'])
    chart_period = settings['period']
    interval = settings['interval']

    try:
        import yfinance as yf
        ticker = yf.Ticker(symbol)
        new_data = ticker.history(period=chart_period, interval=interval, auto_adjust=True)

        # Performance calculation (drop trailing NaN close bars common on .L feeds)
        performance_text_element = html.Div()
        valid_close = (
            pd.to_numeric(new_data['Close'], errors='coerce').dropna()
            if not new_data.empty and 'Close' in new_data.columns
            else pd.Series(dtype=float)
        )
        if len(valid_close) > 1:
            start_price = float(valid_close.iloc[0])
            end_price = float(valid_close.iloc[-1])
            perf_pct = ((end_price - start_price) / start_price) * 100 if start_price != 0 else float('nan')

            if np.isfinite(perf_pct):
                perf_color = '#00FF88' if perf_pct >= 0 else '#FF4444'
                perf_symbol = '+' if perf_pct >= 0 else ''

                period_label_map = {
                    'summary-1d': '1 Day', 'summary-5d': '5 Days', 'summary-1m': '1 Month',
                    'summary-6m': '6 Months', 'summary-1y': '1 Year', 'summary-5y': '5 Years',
                    'summary-max': 'Max'
                }
                period_label = period_label_map.get(button_id, 'Selected Period')

                performance_text_element = html.H5(
                    f"Performance ({period_label}): {perf_symbol}{perf_pct:.2f}%",
                    style={
                        'color': perf_color,
                        'fontWeight': 'bold',
                        'textAlign': 'center',
                        'margin': '10px 0'
                    }
                )

        if new_data.empty:
            from charts import create_summary_price_chart
            fig = go.Figure().update_layout(title=f"No data for {symbol} for '{chart_period}'", template='plotly_dark')
            return [fig, html.Div()] + [True] * 7 + ['secondary'] * 7

        from charts import create_summary_price_chart
        fig = create_summary_price_chart(new_data, chart_period, symbol, previous_close)

        # Update button styles
        styles = []
        all_buttons = ['summary-1d', 'summary-5d', 'summary-1m', 'summary-6m', 'summary-1y', 'summary-5y',
                       'summary-max']
        for b_id in all_buttons:
            styles.append(b_id != button_id)
        colors = ['secondary'] * 7
        clicked_index = all_buttons.index(button_id)
        colors[clicked_index] = 'primary'

        return [fig, performance_text_element] + styles + colors

    except Exception as e:
        print(f"Error updating summary chart: {e}")
        fig = go.Figure().update_layout(title=f"Error loading chart data for {symbol}", template='plotly_dark')
        return [fig, html.Div()] + [True] * 7 + ['secondary'] * 7


# Store active tab state (useful if you want to remember the last tab selected)
@app.callback(
    Output('active-tab-store', 'data'),
    Input('main-tabs', 'active_tab')
)
def update_active_tab_store(active_tab):
    return active_tab



# callback for News feed
@app.callback(
    Output('news-scroll-area', 'children'),
    [Input('news-interval', 'n_intervals'),
     Input('main-tabs', 'active_tab')],
    prevent_initial_call=True
)
def update_news_feed(n, active_tab):
    if active_tab != 'news-tab':
        return no_update
    return build_news_feed()



@app.callback(
    Output('tab-content', 'children'),
    Input('main-tabs', 'active_tab'),
    Input('analysis-data-store', 'data'),
    State('active-tab-store', 'data')
)

def update_tab_content_from_store(active_tab, stored_data, stored_active_tab):
    # === TABS THAT DO NOT REQUIRE ANALYSIS DATA, SO RENDER ALWAYS ===

    # --- FAVORITES TAB (Always shows mini-tabs, table, delete, etc.) ---
    if active_tab == "favorites-tab":
        fav_lists = get_favorite_lists()
        first_list_id = fav_lists[0][0] if fav_lists else ""
        tabs_value = f"tab-fav-{first_list_id}" if fav_lists else ""
        tabs_children = []
        if fav_lists:
            for list_id, name in fav_lists:
                tabs_children.append(
                    dcc.Tab(
                        label=name,
                        value=f"tab-fav-{list_id}",
                        style={
                            "color": "#FFFFFF",
                            "backgroundColor": "#1e2126",
                            "padding": "8px 16px",
                            "border": "1px solid #444"
                        },
                        selected_style={
                            "color": "#000",
                            "backgroundColor": "#FFD700",
                            "padding": "8px 16px",
                            "border": "1px solid #FFD700"
                        }
                    )
                )
        else:
            tabs_children.append(
                dcc.Tab(
                    label="No Favorite Lists Yet",
                    value="",
                    disabled=True,
                    style={
                        "color": "#888",
                        "backgroundColor": "#222",
                        "fontStyle": "italic",
                        "padding": "8px 16px",
                        "border": "1px solid #444"
                    }
                )
            )

        # === Unified controls row: Dropdown | Delete | Refresh ===
        controls_row = html.Div([
            dcc.Dropdown(
                id="dropdown-delete-fav-list",
                options=[
                    {"label": name, "value": list_id}
                    for list_id, name in fav_lists if name != "My Favorites"
                ],
                placeholder="Select list to delete",
                style={
                    "width": "300px",
                    "height": "40px",
                    "color": "black",
                    "font-size": "20px",
                    "marginRight": "10px",
                }
            ),
            dbc.Button(
                "Delete List",
                id="btn-delete-fav-list",
                color="danger",
                style={
                    "height": "40px",
                    "font-size": "20px",
                    "marginRight": "10px",
                }
            ),
            dbc.Button([
                html.I(className="fas fa-sync-alt me-2"),
                "🔄 Refresh Data"
            ],
                id="btn-manual-refresh-favorites",
                color="info",
                style={
                    "height": "40px",
                    "font-size": "20px",
                    "backgroundColor": "#17a2b8",
                    "borderColor": "#17a2b8"
                }
            ),
            html.Span(id="refresh-status", style={"color": "#00FF88"}),
        ], style={"display": "flex", "alignItems": "center", "gap": "10px", "marginBottom": "20px"})

        return html.Div([
            controls_row,
            dcc.Tabs(
                id="tabs-favorites",
                value=tabs_value,
                persistence=True,
                children=tabs_children
            ),
            html.Div(
                "No favorite lists yet. Start by adding a favorite stock!"
                if not fav_lists else
                html.Div(id="favorites-table-container")
            )
        ])

    # --- NEWS TAB (Does not require analysis data) ---
    if active_tab == "news-tab":
        return render_news_tab()

    # --- CURRENCY TAB (Does not require analysis data) ---
    if active_tab == "currency-tab":
        return html.Div([
            html.H2("🌍 Currency Dashboard", style={'marginBottom': '24px', 'fontSize': '1.5rem'}),
            html.Iframe(
                src="https://stratelligence.ai/#USD",
                title="Currency Dashboard",
                sandbox="allow-scripts allow-same-origin allow-popups",
                style={
                    "width": "100%",
                    "height": "1000px",
                    "border": "none",
                    "backgroundColor": "#0e1117"
                }
            )
        ])

    # ==== TABS THAT REQUIRE ANALYSIS DATA ====

    if not stored_data:
        if stored_active_tab:
            return html.Div(html.P("Please analyze a stock first.",
                                  style={'textAlign': 'center', 'marginTop': '20px'}))
        raise dash.exceptions.PreventUpdate

    # Deserialize only the payloads needed by the active tab
    import json

    company_info_dict = stored_data['company_info_dict']
    symbol = stored_data['symbol']
    period = stored_data['period']

    if active_tab == "summary-tab":
        data = pd.DataFrame.from_records(stored_data['data_df'], index=pd.to_datetime(stored_data['data_df_index']))
        return render_summary_tab(company_info_dict, data, period, symbol)
    elif active_tab == "financials-tab":
        return render_financials_tab(stored_data, symbol, company_info_dict)
    elif active_tab == "analysis-tab":
        return render_analysis_tab(
            stored_data['mtfa_data'],
            stored_data['summary_data'],
            stored_data['explanations_data'],
        )
    elif active_tab == "charts-tab":
        data = pd.DataFrame.from_records(stored_data['data_df'], index=pd.to_datetime(stored_data['data_df_index']))
        indicators = pd.DataFrame.from_records(stored_data['indicators_df'], index=pd.to_datetime(stored_data['indicators_df_index']))
        rsi_fig = go.Figure(json.loads(stored_data['rsi_fig_json']))
        return render_charts_tab_optimized(data, indicators, rsi_fig)
    elif active_tab == "candlestick-tab":
        return render_candlestick_tab(stored_data['candlestick_data'])
    elif active_tab == "correlation-tab":
        return render_correlation_tab(stored_data, symbol)
    else:
        return html.Div("Tab not implemented.")


# 6 stats-cards
@app.callback(
    Output('stats-cards-container', 'children'),
    Input('stats-cards-interval', 'n_intervals'),
    State('stock-symbol', 'value'),
    prevent_initial_call=True
)
def update_stats_cards(n_intervals, symbol):
    if not symbol or not isinstance(symbol, str) or not symbol.strip():
        return no_update
    try:
        ticker = yf.Ticker(symbol.strip().upper())
        info = ticker.info or {}
        return create_stats_card_grid(info, None)
    except Exception as e:
        logger.warning("Failed to refresh stats cards for %s: %s", symbol, e)
        return no_update


# financial functions 10y

@app.callback(
    Output('financial-data-store', 'data'),
    [Input("financial-period-store", "data"),
     Input("analysis-data-store", "data")]
)
def store_active_financial_data(period, analysis_data):
    if not analysis_data or not analysis_data.get("symbol"):
        return {}

    # Default to annual if period is None
    if period is None:
        period = "annual"

    # Reuse annual financial data already fetched during handle_analysis_trigger
    if period == "annual" and analysis_data.get("financial_data"):
        return analysis_data["financial_data"]

    symbol = analysis_data["symbol"]
    logger.info("Fetching %s financial data for %s", period, symbol)

    try:
        from data_fetchers import fetch_financial_data
        financial_data = fetch_financial_data(symbol, period)
        return financial_data
    except Exception as e:
        logger.error("Error fetching %s data for %s: %s", period, symbol, e)
        return {}


# Dynamic Value Update Callbacks for each card
@app.callback(
    [Output('revenue-card-main-value', 'children'),
     Output('revenue-card-change-indicator', 'children'),
     Output('revenue-card-change-indicator', 'style')],
    [Input('revenue-card-mini-chart', 'hoverData')],
    [State('financial-data-store', 'data')],
    prevent_initial_call=True
)
def update_revenue_card_hover(hover_data, financial_data):
    """Update revenue card values on hover"""
    return update_card_on_hover(hover_data, financial_data, 'revenue')

# operating-income-card
@app.callback(
    [Output('operating-income-card-main-value', 'children'),
     Output('operating-income-card-change-indicator', 'children'),
     Output('operating-income-card-change-indicator', 'style')],
    [Input('operating-income-card-mini-chart', 'hoverData')],
    [State('financial-data-store', 'data')],
    prevent_initial_call=True
)
def update_operating_income_card_hover(hover_data, financial_data):
    """Update operating income card values on hover"""
    return update_card_on_hover(hover_data, financial_data, 'operating_income')


# net-income-card
@app.callback(
    [Output('net-income-card-main-value', 'children'),
     Output('net-income-card-change-indicator', 'children'),
     Output('net-income-card-change-indicator', 'style')],
    [Input('net-income-card-mini-chart', 'hoverData')],
    [State('financial-data-store', 'data')],
    prevent_initial_call=True
)
def update_net_income_card_hover(hover_data, financial_data):
    """Update net income card values on hover"""
    return update_card_on_hover(hover_data, financial_data, 'net_income')


# eps-card
@app.callback(
    [Output('eps-card-main-value', 'children'),
     Output('eps-card-change-indicator', 'children'),
     Output('eps-card-change-indicator', 'style')],
    [Input('eps-card-mini-chart', 'hoverData')],
    [State('financial-data-store', 'data')],
    prevent_initial_call=True
)
def update_eps_card_hover(hover_data, financial_data):
    """Update EPS card values on hover"""
    return update_card_on_hover(hover_data, financial_data, 'eps')


# operating-cash-flow-card
@app.callback(
    [Output('operating-cash-flow-card-main-value', 'children'),
     Output('operating-cash-flow-card-change-indicator', 'children'),
     Output('operating-cash-flow-card-change-indicator', 'style')],
    [Input('operating-cash-flow-card-mini-chart', 'hoverData')],
    [State('financial-data-store', 'data')],
    prevent_initial_call=True
)
def update_operating_cash_flow_card_hover(hover_data, financial_data):
    """Update operating cash flow card values on hover"""
    return update_card_on_hover(hover_data, financial_data, 'operating_cash_flow')


# free-cash-flow-card
@app.callback(
    [Output('free-cash-flow-card-main-value', 'children'),
     Output('free-cash-flow-card-change-indicator', 'children'),
     Output('free-cash-flow-card-change-indicator', 'style')],
    [Input('free-cash-flow-card-mini-chart', 'hoverData')],
    [State('financial-data-store', 'data')],
    prevent_initial_call=True
)
def update_free_cash_flow_card_hover(hover_data, financial_data):
    """Update free cash flow card values on hover"""
    return update_card_on_hover(hover_data, financial_data, 'free_cash_flow')


# Helper function for hover updates
def update_card_on_hover(hover_data, financial_data, metric_key):
    if not hover_data or not financial_data:
        raise dash.exceptions.PreventUpdate

    try:
        point_index = hover_data['points'][0]['pointIndex']
        values = financial_data.get(metric_key, [])
        yoy_changes = financial_data.get(f"{metric_key}_yoy_changes", [])

        if point_index >= len(values) or point_index >= len(yoy_changes):
            raise dash.exceptions.PreventUpdate

        hovered_value = values[point_index]
        hovered_change = yoy_changes[point_index]

        # Defensive for None/NaN
        if hovered_value is None:
            hovered_value = 0
        if hovered_change is None:
            hovered_change = 0

        # Format as before...
        if metric_key == 'eps':
            formatted_value = f"{hovered_value:.2f}" if hovered_value != 0 else "0.00"
            unit_suffix = ""
        else:
            formatted_value = format_financial_value(hovered_value, 'currency')
            unit_suffix = "M" if "M" not in formatted_value and "B" not in formatted_value and "T" not in formatted_value else ""

        main_value_children = [
            html.Span(formatted_value, style={'fontSize': '2.8rem', 'fontWeight': '900'}),
            html.Span(unit_suffix, style={'fontSize': '1.8rem', 'marginLeft': '5px'}) if unit_suffix else ""
        ]

        # Robust comparison for hovered_change
        if isinstance(hovered_change, (int, float)):
            change_color = '#FF4444' if hovered_change < 0 else '#00FF88'
            change_icon = '↓' if hovered_change < 0 else '↑'
        else:
            change_color = '#CCCCCC'
            change_icon = ''

        change_indicator_children = f"{change_icon} {abs(hovered_change):.1f}%" if change_icon else "--"
        change_indicator_style = {
            'color': change_color,
            'fontSize': '1.0rem',
            'fontWeight': 'bold',
            'backgroundColor': f'{change_color}20',
            'padding': '4px 8px',
            'borderRadius': '12px',
            'border': f'1px solid {change_color}'
        }

        return main_value_children, change_indicator_children, change_indicator_style

    except Exception as e:
        print(f"Error in hover update for {metric_key}: {e}")
        raise dash.exceptions.PreventUpdate


# financial 3 tabs: annual, quarterly, ttm
@app.callback(
    Output("financial-period-store", "data"),
    [
        Input("financial-annual-btn", "n_clicks"),
        Input("financial-quarterly-btn", "n_clicks"),
        Input("financial-ttm-btn", "n_clicks"),
    ],
    [State("financial-period-store", "data")],
    prevent_initial_call=True
)
def set_financial_cards_period(n_annual, n_quarterly, n_ttm, current_period):
    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate

    triggered_value = ctx.triggered[0]['value']
    if triggered_value is None or triggered_value == 0:
        raise dash.exceptions.PreventUpdate

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if button_id == "financial-annual-btn":
        return "annual"
    elif button_id == "financial-quarterly-btn":
        return "quarterly"
    elif button_id == "financial-ttm-btn":
        return "ttm"

    raise dash.exceptions.PreventUpdate



# CALLBACK: Update cards section when period or symbol changes
@app.callback(
    Output("financial-cards-section", "children"),
    [Input("financial-data-store", "data")],
    [State("financial-period-store", "data")],
)
def update_financial_cards_section(financial_data, period):
    if not financial_data:
        return html.Div()

    if period is None:
        period = "annual"

    try:
        from ui_components import create_financial_cards_section
        return create_financial_cards_section(financial_data, period_type=period)
    except Exception as e:
        logger.error("Error creating financial cards section: %s", e, exc_info=True)
        return html.Div("Error loading financial data. Please try again.")



# Handle clicks on financial cards and modal close
@app.callback(
    [Output("financial-modal", "is_open"),
     Output("financial-modal-title", "children"),
     Output("financial-modal-chart", "figure")],
    [Input("revenue-card-wrapper", "n_clicks"),
     Input("operating-income-card-wrapper", "n_clicks"),
     Input("net-income-card-wrapper", "n_clicks"),
     Input("eps-card-wrapper", "n_clicks"),
     Input("operating-cash-flow-card-wrapper", "n_clicks"),
     Input("free-cash-flow-card-wrapper", "n_clicks"),
     Input("financial-modal-close", "n_clicks")],
    [State("financial-modal", "is_open"),
     State("financial-data-store", "data"),
     State("financial-period-store", "data")],
    prevent_initial_call=True
)
def handle_financial_card_clicks(rev_clicks, op_inc_clicks, net_inc_clicks, eps_clicks,
                                 op_cf_clicks, fcf_clicks, close_clicks,
                                 is_open, financial_data, period):
    """Handle clicks on financial cards and modal close"""

    ctx = dash.callback_context
    if not ctx.triggered:
        return False, "", go.Figure()

    trigger_id = ctx.triggered[0]['prop_id'].split('.')[0]
    triggered_value = ctx.triggered[0]['value']

    # *** ADD THIS CHECK TO PREVENT AUTOMATIC TRIGGERS ***
    # Only respond to actual clicks (value > 0), not initial loads
    if triggered_value is None or triggered_value <= 0:
        raise dash.exceptions.PreventUpdate

    # Close modal
    if trigger_id == "financial-modal-close":
        return False, "", go.Figure()

    # Open modal with specific chart - ONLY for actual clicks
    if trigger_id.endswith("-wrapper") and financial_data and triggered_value > 0:
        # Map wrapper IDs to metric information
        card_mapping = {
            "revenue-card-wrapper": {"name": "Revenue", "key": "revenue", "title": "📈 Revenue Analysis"},
            "operating-income-card-wrapper": {"name": "Operating Income", "key": "operating_income",
                                              "title": "⚙️ Operating Income Analysis"},
            "net-income-card-wrapper": {"name": "Net Income", "key": "net_income", "title": "💰 Net Income Analysis"},
            "eps-card-wrapper": {"name": "Earnings Per Share", "key": "eps", "title": "📊 EPS Analysis"},
            "operating-cash-flow-card-wrapper": {"name": "Operating Cash Flow", "key": "operating_cash_flow",
                                                 "title": "💸 Operating Cash Flow Analysis"},
            "free-cash-flow-card-wrapper": {"name": "Free Cash Flow", "key": "free_cash_flow",
                                            "title": "🆓 Free Cash Flow Analysis"}
        }

        if trigger_id in card_mapping:
            card_info = card_mapping[trigger_id]

            # Create full-size chart
            modal_chart = create_full_financial_chart(
                financial_data,
                card_info["key"],
                card_info["name"],
                period or 'annual'
            )

            return True, card_info["title"], modal_chart

    # If we get here, don't update anything
    raise dash.exceptions.PreventUpdate


# button-add-favorite
@app.callback(
    Output("btn-add-favorite", "disabled"),
    Input("analysis-data-store", "data")
)
def enable_fav_button(data):
    # Only enable if a symbol is present from analysis
    return not (data and "symbol" in data)



# Open/Close Add to Favorites modal, handle Confirm (DB insert), and set a refresh flag
@app.callback(
    [Output("modal-add-favorite", "is_open"),
     Output("dropdown-fav-lists", "options"),
     Output("favorites-refresh", "data")],
    [Input("btn-add-favorite", "n_clicks"),
     Input("btn-close-add-favorite", "n_clicks"),
     Input("btn-confirm-add-favorite", "n_clicks")],
    [State("modal-add-favorite", "is_open"),
     State("dropdown-fav-lists", "value"),
     State("input-new-fav-list", "value"),
     State("analysis-data-store", "data"),
     State("stock-symbol", "value")],
    prevent_initial_call=True
)
def toggle_fav_modal(open_click, close_click, confirm_click,
                     is_open, selected_list_id, new_list_name,
                     stored_data, stock_symbol):
    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate

    try:
        triggered_id = ctx.triggered[0]['prop_id'].split('.')[0]
    except (IndexError, KeyError) as e:
        print(f"Error getting triggered_id: {e}")
        raise dash.exceptions.PreventUpdate

    # Open modal: populate lists for dropdown
    if triggered_id == "btn-add-favorite":
        opts = [{"label": name, "value": list_id} for list_id, name in get_favorite_lists()]
        return True, opts, no_update

    # Close (user cancelled)
    if triggered_id == "btn-close-add-favorite":
        return False, no_update, no_update

    # Confirm -> work
    if triggered_id == "btn-confirm-add-favorite":
        # 1) Ensure list id (create if user typed a new name)
        if new_list_name and new_list_name.strip():
            clean_name = new_list_name.strip()
            try:
                selected_list_id = create_favorite_list(clean_name)
            except sqlite3.IntegrityError:
                existing_lists = get_favorite_lists()
                matched = next((lid for lid, lname in existing_lists if lname == clean_name), None)
                if matched is not None:
                    selected_list_id = matched
                else:
                    logger.warning("Duplicate favorite list name could not be resolved: %s", clean_name)
                    return False, no_update, no_update

        lists = get_favorite_lists()
        if not selected_list_id:
            if lists:
                # pick first list_id from (list_id, name) tuples
                selected_list_id = lists[0][0]  # FIX: Get the list_id from first tuple
            else:
                selected_list_id = create_favorite_list("My Favorites")

        # 2) Determine symbol
        symbol = (stored_data or {}).get("symbol") or stock_symbol
        if not symbol:
            return False, no_update, no_update
        symbol = symbol.upper()

        # 3) Prefill price_series (~2 months daily) so current/avg volume are available
        ticker = None
        info = {}
        try:
            import yfinance as yf, pandas as pd, numpy as np
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2mo", interval="1d", auto_adjust=False)
            info = ticker.info  # Get yfinance info

            print(f"📊 Fetched yfinance data for {symbol}: {len(hist)} days, info keys: {len(info.keys())}")

        except Exception as e:
            print(f"❌ Error fetching yfinance data for {symbol}: {e}")

        # 4) Upsert stock row (so we have stock_id) - now with proper info access
        company_info = (stored_data or {}).get("company_info_dict", {}) or {}
        latest_price = (stored_data or {}).get("current_price")

        # Enhanced volume data extraction with multiple fallbacks
        avg_volume = None
        if info:  # Use fresh yfinance info if available
            avg_volume = (info.get('averageVolume') or
                          info.get('averageVolume10days') or
                          info.get('averageDailyVolume10Day') or
                          info.get('regularMarketAverageVolume'))

        # Fallback to stored company_info
        if not avg_volume and company_info:
            avg_volume = (company_info.get("averageVolume") or
                          company_info.get("averageVolume10days") or
                          company_info.get("averageDailyVolume10Day"))

        print(f"📊 Volume data for {symbol}: avg_volume={avg_volume}")

        try:
            stock_id = db.upsert_stock(
                symbol=symbol,
                name=(stored_data or {}).get("company_name") or company_info.get("shortName") or info.get(
                    "shortName") or symbol,
                exchange=company_info.get("exchange") or info.get("exchange"),
                sector=company_info.get("sector") or info.get("sector"),
                industry=company_info.get("industry") or info.get("industry"),
                market_cap=company_info.get("marketCap") or info.get("marketCap"),
                shares_outstanding=company_info.get("sharesOutstanding") or info.get("sharesOutstanding"),
                latest_price=latest_price or info.get("currentPrice") or info.get("previousClose"),
                latest_price_ts=datetime.now(timezone.utc).isoformat(),
                raw_info=company_info if company_info else info,
                fifty_two_week_high=company_info.get("fiftyTwoWeekHigh") or info.get("fiftyTwoWeekHigh"),
                fifty_two_week_low=company_info.get("fiftyTwoWeekLow") or info.get("fiftyTwoWeekLow"),
                pe_ratio=company_info.get("trailingPE") or info.get("trailingPE"),
                forward_pe=company_info.get("forwardPE") or info.get("forwardPE"),
                avg_volume=avg_volume,  # Now properly defined
                beta=company_info.get("beta") or info.get("beta"),
                dividend_yield=company_info.get("dividendYield") or info.get("dividendYield"),
            )
            print(f"✅ Successfully upserted stock {symbol} with stock_id={stock_id}, avg_volume={avg_volume}")

        except Exception as e:
            print(f"❌ Error upserting stock {symbol}: {e}")
            stock_id = db.upsert_stock(symbol=symbol, name=symbol)

        # 5) Prevent duplicates in this list
        for r in get_favorite_stocks(selected_list_id):
            existing_symbol = r["symbol"] if hasattr(r, "keys") else r
            if existing_symbol == symbol:
                print(f"⚠️ {symbol} already exists in favorites list {selected_list_id}")
                return False, no_update, datetime.now(timezone.utc).isoformat()

        # 6) Insert price history with volume data
        if ticker and 'hist' in locals() and not hist.empty:
            try:
                price_rows = []
                for idx, row in hist.iterrows():
                    def safe_float(v):
                        try:
                            return None if v is None or (hasattr(v, "__float__") and np.isnan(v)) else float(v)
                        except Exception:
                            return None

                    def safe_int(v):
                        try:
                            if v is None or (hasattr(v, "__float__") and np.isnan(v)):
                                return None
                            val = int(v)
                            return val if val > 0 else None  # Only store positive volume
                        except Exception:
                            return None

                    volume_val = safe_int(row.get("Volume"))
                    price_rows.append({
                        "dt": pd.to_datetime(idx).isoformat(),
                        "open": safe_float(row.get("Open")),
                        "high": safe_float(row.get("High")),
                        "low": safe_float(row.get("Low")),
                        "close": safe_float(row.get("Close")),
                        "adj_close": safe_float(row.get("Adj Close", row.get("Close"))),
                        "volume": volume_val,
                    })

                if price_rows:
                    inserted_count = db.bulk_insert_price_series(stock_id, price_rows)
                    print(f"✅ Inserted {inserted_count} price records for {symbol}")

                    # Debug: Check volume data insertion
                    volume_records = [r for r in price_rows if r.get("volume") is not None]
                    print(f"📊 Volume records inserted: {len(volume_records)}/{len(price_rows)}")

            except Exception as e:
                print(f"❌ Failed to prefill price_series for {symbol}: {e}")
                import traceback
                traceback.print_exc()

        # 7) Prefill latest annual financials (so EPS/ROE are available)
        try:
            from data_fetchers import fetch_financial_data

            def _safe_num(value):
                """Convert value to float, return None if invalid"""
                if value is None:
                    return None
                try:
                    if isinstance(value, (int, float)) and not (isinstance(value, float) and (
                            value != value or value == float('inf') or value == float('-inf'))):
                        return float(value)
                    return None
                except (ValueError, TypeError, OverflowError):
                    return None

            fin = fetch_financial_data(symbol, period="annual") or {}
            years = fin.get("years", [])
            print(f"📊 Financial data for {symbol}: {len(years)} years available")

            N = min(3, len(years))
            for i in range(len(years) - N, len(years)):
                payload = {
                    "stock_id": stock_id,
                    "period_label": str(years[i]),
                    "period_type": "annual",
                    "revenue": _safe_num(fin.get("revenue", [None] * len(years))[i]),
                    "net_income": _safe_num(fin.get("net_income", [None] * len(years))[i]),
                    "eps": _safe_num(fin.get("eps", [None] * len(years))[i]),
                    "operating_cash_flow": _safe_num(fin.get("operating_cash_flow", [None] * len(years))[i]),
                    "free_cash_flow": _safe_num(fin.get("free_cash_flow", [None] * len(years))[i]),
                    "total_assets": _safe_num(fin.get("total_assets", [None] * len(years))[i]),
                    "total_equity": _safe_num(fin.get("total_equity", [None] * len(years))[i]),
                    "total_debt": _safe_num(fin.get("total_debt", [None] * len(years))[i]),
                    "raw_json": None,
                    "reported_date": f"{years[i]}-12-31",
                }
                print(
                    f"💾 Inserting financial data: EPS={payload['eps']}, NI={payload['net_income']}, TE={payload['total_equity']}")
                db._insert_financial_row_full(payload)

            print(f"✅ Successfully inserted financial data for {symbol}")

        except Exception as e:
            print(f"❌ Failed to prefill financials for {symbol}: {e}")
            import traceback
            traceback.print_exc()

        # 8) Gather display info and add to favorites
        if stored_data:
            info_name = stored_data.get("company_name") or company_info.get("shortName") or info.get(
                "shortName") or symbol
            info_price = stored_data.get("current_price") or info.get("currentPrice") or info.get("previousClose")
            week52_high = company_info.get("fiftyTwoWeekHigh") or info.get("fiftyTwoWeekHigh")
            week52_low = company_info.get("fiftyTwoWeekLow") or info.get("fiftyTwoWeekLow")
            sector = company_info.get("sector") or info.get("sector")
            market_cap = company_info.get("marketCap") or info.get("marketCap")
            pe_ratio = company_info.get("trailingPE") or info.get("trailingPE")
        else:
            try:
                from market_ticker import get_live_stock_info
                live = get_live_stock_info(symbol)
                info_name = live.get("name", info.get("shortName", symbol))
                info_price = live.get("price", info.get("currentPrice", info.get("previousClose")))
                week52_high = live.get("week52_high", info.get("fiftyTwoWeekHigh"))
                week52_low = live.get("week52_low", info.get("fiftyTwoWeekLow"))
                sector = live.get("sector", info.get("sector"))
                market_cap = live.get("market_cap", info.get("marketCap"))
                pe_ratio = live.get("pe_ratio", info.get("trailingPE"))
            except Exception as e:
                print(f"⚠️ Could not get live stock info for {symbol}: {e}")
                # Fallback to yfinance info
                info_name = info.get("shortName", symbol)
                info_price = info.get("currentPrice", info.get("previousClose"))
                week52_high = info.get("fiftyTwoWeekHigh")
                week52_low = info.get("fiftyTwoWeekLow")
                sector = info.get("sector")
                market_cap = info.get("marketCap")
                pe_ratio = info.get("trailingPE")

        # Add to favorites with enriched data
        add_stock_to_favorites(
            selected_list_id,
            stock_id,
            symbol,
            info_name,
            current_price=info_price,
            week52_high=week52_high,
            week52_low=week52_low,
            sector=sector,
            market_cap=market_cap,
            pe_ratio=pe_ratio
        )

        print(f"✅ Successfully added {symbol} to favorites list {selected_list_id}")

        # Emit refresh token
        return False, no_update, datetime.now(timezone.utc).isoformat()

    # default
    return is_open, no_update, no_update


@app.callback(
    Output("favorites-table-container", "children"),
    [Input("tabs-favorites", "value"),
     Input("favorites-refresh", "data")],  # ✅ This should trigger on refresh
    prevent_initial_call=True
)
def update_favorites_table(tab_value, refresh_signal):
    """Update favorites table when tab changes OR when refresh is triggered"""
    import pandas as pd
    import yfinance as yf

    print(f"🔘 TABLE UPDATE TRIGGERED: tab={tab_value}, refresh_signal={refresh_signal}")

    if not tab_value or not tab_value.startswith("tab-fav-"):
        return html.Div("No favorites list selected.")

    try:
        list_id = int(tab_value.split("-")[-1])
        print(f"🔍 Fetching stocks for list_id: {list_id}")
    except (ValueError, IndexError):
        return html.Div("Invalid favorites list.")

    rows = get_favorite_stocks(list_id)
    print(f"📊 Retrieved {len(rows)} favorite stocks from database")

    if not rows:
        return html.Div("No stocks in this list.")

    # ✅ ADD DEBUG LOG TO CONFIRM REFRESH IS WORKING
    if refresh_signal:
        print(f"🔄 FAVORITES TABLE REFRESHING due to signal: {refresh_signal}")

    def fmt_volume(x):
        """Format volume data"""
        if x is None or pd.isna(x) or x == 0:
            return "-"
        try:
            x_float = float(x)
            if x_float >= 1_000_000_000:
                return f"{x_float / 1_000_000_000:.1f}B"
            elif x_float >= 1_000_000:
                return f"{x_float / 1_000_000:.1f}M"
            elif x_float >= 1_000:
                return f"{x_float / 1_000:.1f}K"
            else:
                return f"{int(x_float):,}"
        except (ValueError, TypeError):
            return "-"

    def fmt_number(x, ndig=2):
        if x is None or pd.isna(x):
            return "-"
        try:
            return f"{x:.{ndig}f}"
        except (ValueError, TypeError):
            return "-"

    def fmt_market_cap(x):
        if x is None or pd.isna(x):
            return "-"
        try:
            x = float(x)
            if x >= 1_000_000_000_000:
                return f"{x / 1_000_000_000_000:.1f}T"
            elif x >= 1_000_000_000:
                return f"{x / 1_000_000_000:.1f}B"
            elif x >= 1_000_000:
                return f"{x / 1_000_000:.1f}M"
            else:
                return f"{int(x):,}"
        except (ValueError, TypeError):
            return "-"

    # Process each stock
    enriched = []
    for fav in rows:
        try:
            symbol = fav["symbol"]
            stock_id = fav["stock_id"]
            name = fav["name"]
        except KeyError:
            continue

        # Get volume data from yfinance
        current_volume = None
        avg_volume_30d = None

        try:
            ticker = yf.Ticker(symbol)
            info = ticker.info

            current_volume = (info.get('volume') or
                              info.get('regularMarketVolume') or
                              info.get('regularMarketVolume24Hr'))

            avg_volume_30d = (info.get('averageVolume') or
                              info.get('averageVolume10days') or
                              info.get('regularMarketAverageVolume') or
                              info.get('averageDailyVolume10Day'))

            if current_volume is not None:
                current_volume = float(current_volume) if float(current_volume) > 0 else None
            if avg_volume_30d is not None:
                avg_volume_30d = float(avg_volume_30d) if float(avg_volume_30d) > 0 else None

        except Exception:
            current_volume = None
            avg_volume_30d = None

        # Database fallback for volume
        if current_volume is None or avg_volume_30d is None:
            try:
                if current_volume is None:
                    db_current = get_latest_volume(stock_id)
                    if db_current:
                        current_volume = float(db_current) if float(db_current) > 0 else None

                if avg_volume_30d is None:
                    db_avg = get_30day_avg_volume(stock_id)
                    if db_avg:
                        avg_volume_30d = float(db_avg) if float(db_avg) > 0 else None
            except Exception:
                pass

        # Get other data
        try:
            prev_close = get_previous_close_price(stock_id)
            current_price = fav["current_price"]
            week52_high = fav["week52_high"]
            week52_low = fav["week52_low"]
            sector = fav["sector"]
            market_cap = fav["market_cap"]
            pe_ratio = fav["pe_ratio"]
        except Exception:
            prev_close = None
            current_price = None
            week52_high = None
            week52_low = None
            sector = None
            market_cap = None
            pe_ratio = None

        # Get financial metrics
        try:
            financial_metrics = get_financial_metrics(stock_id)
            eps = financial_metrics.get("eps") if financial_metrics else None
            roe = financial_metrics.get("roe") if financial_metrics else None
        except Exception:
            eps = None
            roe = None

        # Format volume data immediately
        formatted_current_volume = fmt_volume(current_volume)
        formatted_avg_volume = fmt_volume(avg_volume_30d)

        # Create clean record structure
        clean_record = {
            "symbol": symbol,
            "name": name,
            "current_price": fmt_number(current_price, 2) if current_price else "-",
            "previous_close": fmt_number(prev_close, 2) if prev_close else "-",
            "current_volume": formatted_current_volume,
            "avg_volume_30d": formatted_avg_volume,
            "week52_high": fmt_number(week52_high, 2) if week52_high else "-",
            "week52_low": fmt_number(week52_low, 2) if week52_low else "-",
            "sector": str(sector) if sector and str(sector) != 'nan' else "-",
            "market_cap": fmt_market_cap(market_cap),
            "pe_ratio": fmt_number(pe_ratio, 2) if pe_ratio else "-",
            "eps": fmt_number(eps, 2) if eps else "-",
            "roe": fmt_number(roe, 2) + "%" if roe else "-",
            "fav_id": fav["fav_id"],
            "Action": "❌ Delete"
        }

        enriched.append(clean_record)

    if not enriched:
        return html.Div("No valid stocks found.")

    # Column definitions that match data structure exactly
    columns = [
        {"name": "Symbol", "id": "symbol"},
        {"name": "Name", "id": "name"},
        {"name": "Current Price", "id": "current_price"},
        {"name": "Previous Close", "id": "previous_close"},
        {"name": "Current Volume", "id": "current_volume"},
        {"name": "Avg Volume 30d", "id": "avg_volume_30d"},
        {"name": "52W High", "id": "week52_high"},
        {"name": "52W Low", "id": "week52_low"},
        {"name": "Sector", "id": "sector"},
        {"name": "Market Cap", "id": "market_cap"},
        {"name": "P/E Ratio", "id": "pe_ratio"},
        {"name": "EPS", "id": "eps"},
        {"name": "ROE", "id": "roe"},
        {"name": "Action", "id": "Action", "presentation": "markdown"}
    ]

    return dash_table.DataTable(
        id="favorites-table",
        data=enriched,
        columns=columns,
        sort_action="native",
        filter_action="native",
        page_action="native",
        page_size=10,
        style_table={"overflowX": "auto", "border": "1px solid #444"},
        style_header={
            "backgroundColor": "#1e2126",
            "color": "#FFFFFF",
            "fontWeight": "bold",
            "border": "1px solid #444"
        },
        style_cell={
            "backgroundColor": "#0e1117",
            "color": "#FFFFFF",
            "border": "1px solid #444",
            "textAlign": "left",
            "padding": "8px"
        },
        style_data_conditional=[
            {
                "if": {"state": "selected"},
                "backgroundColor": "#444",
                "color": "white"
            }
        ]
    )


# handle delete fav list
@app.callback(
    Output("tabs-favorites", "children", allow_duplicate=True),
    Input("btn-delete-fav-list", "n_clicks"),
    State("dropdown-delete-fav-list", "value"),
    prevent_initial_call=True
)
def handle_delete_fav_list(n_clicks, list_id):
    if not n_clicks or not list_id:
        raise dash.exceptions.PreventUpdate

    # Delete the list
    delete_favorite_list(list_id)

    # Rebuild tabs (force to "My Favorites" as first tab)
    return [
        dcc.Tab(
            label=name,
            value=f"tab-fav-{lid}",
            style={"color": "#FFFFFF", "backgroundColor": "#1e2126"},
            selected_style={"color": "#000", "backgroundColor": "#FFD700", "padding": "8px 16px",
                            "border": "1px solid #FFD700"}
        )
        for lid, name in get_favorite_lists()
    ]


# handle delete stock from fav list
@app.callback(
    [Output("tabs-favorites", "children", allow_duplicate=True),
     Output("favorites-table-container", "children", allow_duplicate=True)],
    Input("favorites-table", "active_cell"),
    State("favorites-table", "data"),
    State("tabs-favorites", "value"),
    prevent_initial_call=True
)
def delete_stock(active_cell, table_data, current_tab):
    """
    Deletes a stock from the current favorites list when the 'Action' column is clicked.
    Uses the SAME formatting logic as update_favorites_table.
    """

    if not active_cell or active_cell.get("column_id") != "Action" or not table_data or not current_tab:
        raise dash.exceptions.PreventUpdate

    row = table_data[active_cell["row"]]
    fav_id = row.get("fav_id")
    logger.info("Deleting favorite fav_id=%s", fav_id)
    if fav_id:
        delete_favorite_stock(fav_id)

    # Get current list id from tab value
    try:
        list_id = int(current_tab.split("-")[-1])
    except (ValueError, TypeError, AttributeError):
        raise dash.exceptions.PreventUpdate
    rows = get_favorite_stocks(list_id)

    def fmt_volume(x):
        """Format volume data - SAME as update_favorites_table"""
        if x is None or pd.isna(x) or x == 0:
            return "-"
        try:
            x_float = float(x)
            if x_float >= 1_000_000_000:
                return f"{x_float / 1_000_000_000:.1f}B"
            elif x_float >= 1_000_000:
                return f"{x_float / 1_000_000:.1f}M"
            elif x_float >= 1_000:
                return f"{x_float / 1_000:.1f}K"
            else:
                return f"{int(x_float):,}"
        except (ValueError, TypeError):
            return "-"

    def fmt_number(x, ndig=2):
        if x is None or pd.isna(x):
            return "-"
        try:
            return f"{x:.{ndig}f}"
        except (ValueError, TypeError):
            return "-"

    def fmt_market_cap(x):
        if x is None or pd.isna(x):
            return "-"
        try:
            x = float(x)
            if x >= 1_000_000_000_000:
                return f"{x / 1_000_000_000_000:.1f}T"
            elif x >= 1_000_000_000:
                return f"{x / 1_000_000_000:.1f}B"
            elif x >= 1_000_000:
                return f"{x / 1_000_000:.1f}M"
            else:
                return f"{int(x):,}"
        except (ValueError, TypeError):
            return "-"

    # Process each stock with SAME logic as update_favorites_table
    enriched = []
    for fav in rows:
        try:
            symbol = fav["symbol"]
            stock_id = fav["stock_id"]
            name = fav["name"]
        except KeyError:
            continue

        # Get volume data from yfinance - SAME as update_favorites_table
        current_volume = None
        avg_volume_30d = None

        try:
            ticker = yf.Ticker(symbol)
            info = ticker.info

            current_volume = (info.get('volume') or
                              info.get('regularMarketVolume') or
                              info.get('regularMarketVolume24Hr'))

            avg_volume_30d = (info.get('averageVolume') or
                              info.get('averageVolume10days') or
                              info.get('regularMarketAverageVolume') or
                              info.get('averageDailyVolume10Day'))

            if current_volume is not None:
                current_volume = float(current_volume) if float(current_volume) > 0 else None
            if avg_volume_30d is not None:
                avg_volume_30d = float(avg_volume_30d) if float(avg_volume_30d) > 0 else None

        except Exception:
            current_volume = None
            avg_volume_30d = None

        # Database fallback - SAME as update_favorites_table
        if current_volume is None or avg_volume_30d is None:
            try:
                if current_volume is None:
                    db_current = get_latest_volume(stock_id)
                    if db_current:
                        current_volume = float(db_current) if float(db_current) > 0 else None

                if avg_volume_30d is None:
                    db_avg = get_30day_avg_volume(stock_id)
                    if db_avg:
                        avg_volume_30d = float(db_avg) if float(db_avg) > 0 else None
            except Exception:
                pass

        # Get other data
        try:
            prev_close = get_previous_close_price(stock_id)
            current_price = fav["current_price"]
            week52_high = fav["week52_high"]
            week52_low = fav["week52_low"]
            sector = fav["sector"]
            market_cap = fav["market_cap"]
            pe_ratio = fav["pe_ratio"]
        except Exception:
            prev_close = None
            current_price = None
            week52_high = None
            week52_low = None
            sector = None
            market_cap = None
            pe_ratio = None

        # Get financial metrics
        try:
            financial_metrics = get_financial_metrics(stock_id)
            eps = financial_metrics.get("eps") if financial_metrics else None
            roe = financial_metrics.get("roe") if financial_metrics else None
        except Exception:
            eps = None
            roe = None

        formatted_current_volume = fmt_volume(current_volume)
        formatted_avg_volume = fmt_volume(avg_volume_30d)

        enriched.append({
            "symbol": symbol,
            "name": name,
            "current_price": fmt_number(current_price, 2) if current_price else "-",
            "previous_close": fmt_number(prev_close, 2) if prev_close else "-",
            "current_volume": formatted_current_volume,    # ✅ PROPERLY FORMATTED
            "avg_volume_30d": formatted_avg_volume,        # ✅ PROPERLY FORMATTED
            "week52_high": fmt_number(week52_high, 2) if week52_high else "-",
            "week52_low": fmt_number(week52_low, 2) if week52_low else "-",
            "sector": str(sector) if sector and str(sector) != 'nan' else "-",
            "market_cap": fmt_market_cap(market_cap),
            "pe_ratio": fmt_number(pe_ratio, 2) if pe_ratio else "-",
            "eps": fmt_number(eps, 2) if eps else "-",
            "roe": fmt_number(roe, 2) + "%" if roe else "-",
            "fav_id": fav["fav_id"],
            "Action": "❌ Delete"
        })

    if not enriched:
        table = html.Div("No stocks in this list.")
    else:
        columns = [
            {"name": "Symbol", "id": "symbol"},
            {"name": "Name", "id": "name"},
            {"name": "Current Price", "id": "current_price"},
            {"name": "Previous Close", "id": "previous_close"},
            {"name": "Current Volume", "id": "current_volume"},     # ✅ WILL NOW WORK
            {"name": "Avg Volume 30d", "id": "avg_volume_30d"},    # ✅ WILL NOW WORK
            {"name": "52W High", "id": "week52_high"},
            {"name": "52W Low", "id": "week52_low"},
            {"name": "Sector", "id": "sector"},
            {"name": "Market Cap", "id": "market_cap"},
            {"name": "P/E Ratio", "id": "pe_ratio"},
            {"name": "EPS", "id": "eps"},
            {"name": "ROE", "id": "roe"},
            {"name": "Action", "id": "Action", "presentation": "markdown"}
        ]

        table = dash_table.DataTable(
            id="favorites-table",
            data=enriched,  # ✅ SAME DATA STRUCTURE
            columns=columns,  # ✅ SAME COLUMN STRUCTURE
            sort_action="native",
            filter_action="native",
            page_action="native",
            page_size=10,
            style_table={"overflowX": "auto", "border": "1px solid #444"},
            style_header={
                "backgroundColor": "#1e2126",
                "color": "#FFFFFF",
                "fontWeight": "bold",
                "border": "1px solid #444"
            },
            style_cell={
                "backgroundColor": "#0e1117",
                "color": "#FFFFFF",
                "border": "1px solid #444",
                "textAlign": "left",
                "padding": "8px"
            },
            style_data_conditional=[
                {
                    "if": {"state": "selected"},
                    "backgroundColor": "#444",
                    "color": "white"
                }
            ]
        )

    # Rebuild tabs
    tabs = [
        dcc.Tab(
            label=name,
            value=f"tab-fav-{lid}",
            style={
                "color": "#FFFFFF",
                "backgroundColor": "#1e2126",
                "padding": "8px 16px",
                "border": "1px solid #444"
            },
            selected_style={
                "color": "#000",
                "backgroundColor": "#FFD700",
                "padding": "8px 16px",
                "border": "1px solid #FFD700"
            }
        )
        for lid, name in get_favorite_lists()
    ]

    return tabs, table


def load_specific_chart(chart_id, stored_data):
    """Load a specific chart based on chart_id - FIXED VERSION"""
    try:
        # Reconstruct data from stored_data
        if not stored_data:
            return html.Div("No data available", style={'color': 'red'})

        import pandas as pd
        import plotly.graph_objects as go
        import json

        # FIXED: Properly reconstruct DataFrames with correct index handling
        data_records = stored_data.get('data_df', [])
        data_index = stored_data.get('data_df_index', [])

        indicators_records = stored_data.get('indicators_df', [])
        indicators_index = stored_data.get('indicators_df_index', [])

        if not data_records or not indicators_records:
            return html.Div("No chart data available", style={'color': 'orange'})

        # Reconstruct DataFrames with proper error handling
        try:
            data = pd.DataFrame.from_records(data_records)
            if data_index:
                data.index = pd.to_datetime(data_index)
            for col in data.columns:
                data[col] = pd.to_numeric(data[col], errors='coerce')

            indicators = pd.DataFrame.from_records(indicators_records)
            if indicators_index:
                indicators.index = pd.to_datetime(indicators_index)
            for col in indicators.columns:
                indicators[col] = pd.to_numeric(indicators[col], errors='coerce')

        except Exception as e:
            return html.Div(f"Error reconstructing data: {str(e)}", style={'color': 'red'})


        # FIXED: Add data validation before chart creation
        def validate_columns(df, required_cols, df_name):
            missing = [col for col in required_cols if col not in df.columns]
            if missing:
                return False, f"Missing columns in {df_name}: {missing}"
            return True, ""

        # Chart creation mapping with validation
        try:
            if chart_id == 'price-chart':
                required_cols = ['Open', 'High', 'Low', 'Close', 'Volume']
                valid, error_msg = validate_columns(data, required_cols, 'price data')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_price_chart(data, indicators)

            elif chart_id == 'fibonacci-chart':
                required_cols = ['High', 'Low', 'Close']
                valid, error_msg = validate_columns(data, required_cols, 'price data')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_fibonacci_chart(data)

            elif chart_id == 'rsi-chart':
                rsi_fig_json = stored_data.get('rsi_fig_json', '{}')
                if rsi_fig_json and rsi_fig_json != '{}':
                    fig = go.Figure(json.loads(rsi_fig_json))
                else:
                    return html.Div("RSI chart data not available", style={'color': 'orange'})

            elif chart_id == 'choppiness-chart':
                required_cols = ['CHOP']
                valid, error_msg = validate_columns(indicators, required_cols, 'indicators')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_choppiness_chart(indicators)

            elif chart_id == 'macd-chart':
                required_cols = ['MACD', 'MACDs']
                valid, error_msg = validate_columns(indicators, required_cols, 'indicators')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_macd_chart(indicators)

            elif chart_id == 'bollinger-chart':
                required_data_cols = ['Close']
                required_indicator_cols = ['BBU', 'BBL', 'BBM']
                valid1, error_msg1 = validate_columns(data, required_data_cols, 'price data')
                valid2, error_msg2 = validate_columns(indicators, required_indicator_cols, 'indicators')
                if not valid1:
                    return html.Div(error_msg1, style={'color': 'red'})
                if not valid2:
                    return html.Div(error_msg2, style={'color': 'red'})
                fig = create_bollinger_bands_chart(data, indicators)

            elif chart_id == 'stochastic-chart':
                required_cols = ['STOCHK', 'STOCHD']
                valid, error_msg = validate_columns(indicators, required_cols, 'indicators')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_stochastic_chart(indicators)

            elif chart_id == 'aroon-chart':
                required_cols = ['AROONU_25', 'AROOND_25']
                valid, error_msg = validate_columns(indicators, required_cols, 'indicators')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_aroon_chart(indicators)

            elif chart_id == 'mfi-chart':
                required_cols = ['MFI']
                valid, error_msg = validate_columns(indicators, required_cols, 'indicators')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_mfi_chart(indicators)

            elif chart_id == 'ema-chart':
                required_data_cols = ['Close']
                required_indicator_cols = ['EMA_short', 'EMA_long']
                valid1, error_msg1 = validate_columns(data, required_data_cols, 'price data')
                valid2, error_msg2 = validate_columns(indicators, required_indicator_cols, 'indicators')
                if not valid1:
                    return html.Div(error_msg1, style={'color': 'red'})
                if not valid2:
                    return html.Div(error_msg2, style={'color': 'red'})
                fig = create_ema_chart(data, indicators)

            elif chart_id == 'ichimoku-chart':
                required_data_cols = ['Close']
                required_indicator_cols = ['ICHIMOKU_SPANA', 'ICHIMOKU_SPANB']
                valid1, error_msg1 = validate_columns(data, required_data_cols, 'price data')
                valid2, error_msg2 = validate_columns(indicators, required_indicator_cols, 'indicators')
                if not valid1:
                    return html.Div(error_msg1, style={'color': 'red'})
                if not valid2:
                    return html.Div(error_msg2, style={'color': 'red'})
                fig = create_ichimoku_chart(data, indicators)

            elif chart_id == 'atr-chart':
                required_cols = ['ATR']
                valid, error_msg = validate_columns(indicators, required_cols, 'indicators')
                if not valid:
                    return html.Div(error_msg, style={'color': 'red'})
                fig = create_atr_chart(indicators)

            else:
                return html.Div(f"Chart {chart_id} not found", style={'color': 'red'})

            # Return the chart if successfully created
            return dcc.Graph(figure=fig, style={'height': '500px'})

        except Exception as chart_error:
            return html.Div(f"Error creating {chart_id}: {str(chart_error)}", style={'color': 'red'})

    except Exception as e:
        print(f"Error loading chart {chart_id}: {e}")
        import traceback
        print(f"Full traceback: {traceback.format_exc()}")
        return html.Div(f"Error loading chart: {str(e)}", style={'color': 'red'})


# Chart IDs list
chart_ids = ["price-chart", "fibonacci-chart", "rsi-chart", "choppiness-chart",
             "macd-chart", "bollinger-chart", "stochastic-chart", "aroon-chart",
             "mfi-chart", "ema-chart", "ichimoku-chart", "atr-chart"]

# Individual chart loading callbacks
for chart_id in chart_ids:
    @app.callback(
        [Output(f'{chart_id}-content', 'children'),
         Output(f'{chart_id}-collapse', 'is_open'),
         Output(f'{chart_id}-load-btn', 'disabled'),
         Output(f'{chart_id}-minimize-btn', 'disabled'),
         Output(f'{chart_id}-close-btn', 'disabled')],
        [Input(f'{chart_id}-load-btn', 'n_clicks'),
         Input(f'{chart_id}-minimize-btn', 'n_clicks'),
         Input(f'{chart_id}-close-btn', 'n_clicks')],
        [State('charts-data-store', 'data'),
         State(f'{chart_id}-collapse', 'is_open')],
        prevent_initial_call=True
    )
    def handle_chart_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open, chart_id=chart_id):
        ctx = dash.callback_context
        if not ctx.triggered:
            return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        button_id = ctx.triggered[0]['prop_id'].split('.')[0]

        if 'load-btn' in button_id and load_clicks:
            # Load the specific chart
            chart_content = load_specific_chart(chart_id, stored_data)
            return chart_content, True, True, False, False

        elif 'minimize-btn' in button_id and minimize_clicks:
            # Minimize chart
            return dash.no_update, False, False, False, False

        elif 'close-btn' in button_id and close_clicks:
            # Close/unload chart
            return html.Div(), False, False, True, True

        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


# Load High Priority
@app.callback(
    [Output(f'{chart_id}-load-btn', 'n_clicks', allow_duplicate=True) for chart_id in
     ["price-chart", "fibonacci-chart", "rsi-chart", "choppiness-chart"]],
    [Input('load-high-priority', 'n_clicks')],
    [State(f'{chart_id}-load-btn', 'n_clicks') for chart_id in
     ["price-chart", "fibonacci-chart", "rsi-chart", "choppiness-chart"]],
    prevent_initial_call=True
)
def load_high_priority_charts(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


# Load All callback
@app.callback(
    [Output(f'{chart_id}-load-btn', 'n_clicks', allow_duplicate=True) for chart_id in chart_ids],
    [Input('load-all-charts', 'n_clicks')],
    [State(f'{chart_id}-load-btn', 'n_clicks') for chart_id in chart_ids],
    prevent_initial_call=True
)
def load_all_charts(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


# Close All callback
@app.callback(
    [Output(f'{chart_id}-close-btn', 'n_clicks', allow_duplicate=True) for chart_id in chart_ids],
    [Input('close-all-charts', 'n_clicks')],
    [State(f'{chart_id}-close-btn', 'n_clicks') for chart_id in chart_ids],
    prevent_initial_call=True
)
def close_all_charts(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)




def load_specific_correlation_chart(chart_id, stored_data):
    """Load a specific correlation chart based on chart_id"""
    try:
        if not stored_data:
            return html.Div("No correlation data available", style={'color': 'red'})

        # Reconstruct correlation data
        correlation_price_data = pd.read_json(StringIO(stored_data.get('correlation_price_data_json', '{}')),
                                              orient='split')
        correlation_matrix = pd.read_json(StringIO(stored_data.get('correlation_matrix_json', '{}')), orient='split')
        symbol = stored_data.get('symbol', 'UNKNOWN')
        period = stored_data.get('period', '1y')

        # Chart creation mapping
        correlation_chart_functions = {
            'multi-asset-comparison-chart': lambda: create_multi_asset_comparison_chart_safe(symbol, period),
            'uk-comparison-chart': lambda: create_uk_comparison_chart_safe(symbol, period),
            'spy-correlation-chart': lambda: create_correlation_price_chart(correlation_price_data, symbol, 'SPY'),
            'vix-correlation-chart': lambda: create_correlation_price_chart(correlation_price_data, symbol, '^VIX'),
            'gold-correlation-chart': lambda: create_correlation_price_chart(correlation_price_data, symbol, 'GC=F'),
            'rolling-correlation-chart': lambda: create_rolling_correlation_chart(correlation_price_data, symbol, 'SPY')
        }

        def create_multi_asset_comparison_chart_safe(symbol, period):
            try:
                multi_asset_data = fetch_multi_asset_comparison_data(symbol, period)
                return create_multi_asset_comparison_chart(multi_asset_data, symbol)
            except Exception as e:
                logger.warning(f"Multi-asset chart creation failed: {e}")
                fig = go.Figure()
                fig.update_layout(title="Multi-Asset Comparison - Data Unavailable", template='plotly_dark', height=500)
                return fig

        def create_uk_comparison_chart_safe(symbol, period):
            try:
                uk_comparison_data = fetch_uk_comparison_data(symbol, period)
                return create_uk_comparison_chart(uk_comparison_data, symbol)
            except Exception as e:
                logger.warning(f"UK comparison chart creation failed: {e}")
                fig = go.Figure()
                fig.update_layout(title="UK & Global Index Comparison - Data Unavailable", template='plotly_dark',
                                  height=500)
                return fig

        if chart_id in correlation_chart_functions:
            fig = correlation_chart_functions[chart_id]()
            return dcc.Graph(figure=fig, style={'height': '500px'})
        else:
            return html.Div(f"Correlation chart {chart_id} not found", style={'color': 'red'})

    except Exception as e:
        print(f"Error loading correlation chart {chart_id}: {e}")
        return html.Div(f"Error loading chart: {str(e)}", style={'color': 'red'})


# Correlation chart IDs
correlation_chart_ids = ["multi-asset-comparison-chart", "uk-comparison-chart", "spy-correlation-chart",
                         "vix-correlation-chart", "gold-correlation-chart", "rolling-correlation-chart"]

# Individual correlation chart loading callbacks
for chart_id in correlation_chart_ids:
    @app.callback(
        [Output(f'{chart_id}-content', 'children'),
         Output(f'{chart_id}-collapse', 'is_open'),
         Output(f'{chart_id}-load-btn', 'disabled'),
         Output(f'{chart_id}-minimize-btn', 'disabled'),
         Output(f'{chart_id}-close-btn', 'disabled')],
        [Input(f'{chart_id}-load-btn', 'n_clicks'),
         Input(f'{chart_id}-minimize-btn', 'n_clicks'),
         Input(f'{chart_id}-close-btn', 'n_clicks')],
        [State('correlation-charts-data-store', 'data'),
         State(f'{chart_id}-collapse', 'is_open')],
        prevent_initial_call=True
    )
    def handle_correlation_chart_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open,
                                          chart_id=chart_id):
        ctx = dash.callback_context
        if not ctx.triggered:
            return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        button_id = ctx.triggered[0]['prop_id'].split('.')[0]

        if 'load-btn' in button_id and load_clicks:
            # Load the specific correlation chart
            chart_content = load_specific_correlation_chart(chart_id, stored_data)
            return chart_content, True, True, False, False

        elif 'minimize-btn' in button_id and minimize_clicks:
            # Minimize chart
            return dash.no_update, False, False, False, False

        elif 'close-btn' in button_id and close_clicks:
            # Close/unload chart
            return html.Div(), False, False, True, True

        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


# Bulk operations for correlation charts
@app.callback(
    [Output(f'{chart_id}-load-btn', 'n_clicks', allow_duplicate=True) for chart_id in
     ["multi-asset-comparison-chart", "uk-comparison-chart", "spy-correlation-chart"]],
    [Input('load-high-priority-correlation', 'n_clicks')],
    [State(f'{chart_id}-load-btn', 'n_clicks') for chart_id in
     ["multi-asset-comparison-chart", "uk-comparison-chart", "spy-correlation-chart"]],
    prevent_initial_call=True
)
def load_high_priority_correlation_charts(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


@app.callback(
    [Output(f'{chart_id}-load-btn', 'n_clicks', allow_duplicate=True) for chart_id in correlation_chart_ids],
    [Input('load-all-correlation-charts', 'n_clicks')],
    [State(f'{chart_id}-load-btn', 'n_clicks') for chart_id in correlation_chart_ids],
    prevent_initial_call=True
)
def load_all_correlation_charts(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


@app.callback(
    [Output(f'{chart_id}-close-btn', 'n_clicks', allow_duplicate=True) for chart_id in correlation_chart_ids],
    [Input('close-all-correlation-charts', 'n_clicks')],
    [State(f'{chart_id}-close-btn', 'n_clicks') for chart_id in correlation_chart_ids],
    prevent_initial_call=True
)
def close_all_correlation_charts(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)




def load_candlestick_table(stored_data):
    """Load the candlestick patterns table"""
    try:
        if not stored_data:
            return html.Div("No candlestick data available", style={'color': 'red'})

        # Base table style (same as your original)
        base_table_style = {
            'overflowX': 'auto',
            'borderRadius': '12px',
            'border': '1px solid #374151',
            'boxShadow': '0 4px 12px rgba(0,0,0,0.2)',
            'backgroundColor': '#1F2937'
        }

        base_header_style = {
            'backgroundColor': '#111827',
            'fontWeight': '600',
            'color': '#F9FAFB',
            'textAlign': 'center',
            'border': '1px solid #374151',
            'fontSize': '14px',
            'fontFamily': '"Inter", -apple-system, BlinkMacSystemFont, sans-serif',
            'textTransform': 'uppercase',
            'letterSpacing': '0.5px',
            'padding': '12px 8px',
            'background': '#111827'
        }

        base_cell_style = {
            'backgroundColor': '#1F2937',
            'color': '#F9FAFB',
            'border': '1px solid #374151',
            'textAlign': 'left',
            'fontFamily': '"Inter", -apple-system, BlinkMacSystemFont, sans-serif',
            'fontSize': '13px',
            'padding': '12px 8px',
            'maxWidth': '200px',
            'overflow': 'hidden',
            'textOverflow': 'ellipsis'
        }

        # Comprehensive conditional styling
        conditional_styles = [
            # Status-based styling
            {
                'if': {'filter_query': '{Status} contains "Confirmed"'},
                'backgroundColor': 'rgba(16, 185, 129, 0.15)',
                'border': '1px solid rgba(16, 185, 129, 0.4)',
                'color': '#10B981',
                'fontWeight': '500'
            },
            {
                'if': {'filter_query': '{Status} contains "Pending"'},
                'backgroundColor': 'rgba(245, 158, 11, 0.15)',
                'border': '1px solid rgba(245, 158, 11, 0.4)',
                'color': '#F59E0B',
                'fontWeight': '500'
            },
            {
                'if': {'filter_query': '{Status} contains "Failed"'},
                'backgroundColor': 'rgba(239, 68, 68, 0.15)',
                'border': '1px solid rgba(239, 68, 68, 0.4)',
                'color': '#EF4444',
                'fontWeight': '500'
            },
            {
                'if': {'filter_query': '{Status} contains "Info"'},
                'backgroundColor': 'rgba(59, 130, 246, 0.15)',
                'border': '1px solid rgba(59, 130, 246, 0.4)',
                'color': '#3B82F6',
                'fontWeight': '500'
            },
            # Column-specific styling
            {
                'if': {'column_id': 'Pattern'},
                'fontWeight': '600',
                'color': '#E5E7EB',
                'backgroundColor': 'rgba(75, 85, 99, 0.1)'
            },
            {
                'if': {'column_id': 'Price'},
                'textAlign': 'right',
                'fontFamily': 'monospace',
                'fontWeight': '600',
                'color': '#FBBF24',
                'backgroundColor': 'rgba(251, 191, 36, 0.05)'
            },
            {
                'if': {'column_id': 'Date'},
                'fontFamily': 'monospace',
                'color': '#9CA3AF',
                'fontSize': '12px'
            },
            # Pattern-specific styling
            {
                'if': {'filter_query': '{Pattern} contains "Bullish"'},
                'borderLeft': '4px solid #10B981'
            },
            {
                'if': {'filter_query': '{Pattern} contains "Bearish"'},
                'borderLeft': '4px solid #EF4444'
            },
            {
                'if': {'filter_query': '{Pattern} contains "Doji"'},
                'borderLeft': '4px solid #F59E0B'
            }
        ]

        # Create tooltip data for longer descriptions
        tooltip_data = []
        for row in stored_data:
            desc = row.get('Description', '')
            if len(desc) > 100:
                tooltip_data.append({
                    'Description': {'value': desc, 'type': 'text'}
                })
            else:
                tooltip_data.append({})

        # Create the DataTable
        table = dash_table.DataTable(
            id='candlestick-patterns-table',
            data=stored_data,
            columns=[
                {'name': 'Date', 'id': 'Date', 'type': 'datetime'},
                {'name': 'Pattern', 'id': 'Pattern', 'type': 'text'},
                {'name': 'Price', 'id': 'Price', 'type': 'numeric', 'format': {'specifier': ',.2f'}},
                {'name': 'Status', 'id': 'Status', 'type': 'text'},
                {'name': 'Description', 'id': 'Description', 'type': 'text'}
            ],
            style_table=base_table_style,
            style_header=base_header_style,
            style_cell=base_cell_style,
            style_data={
                'whiteSpace': 'normal',
                'height': 'auto',
                'lineHeight': '1.4',
                'borderBottom': '1px solid #374151'
            },
            style_data_conditional=conditional_styles,
            sort_action="native",
            filter_action="native",
            page_action="native",
            page_current=0,
            page_size=25,
            virtualization=len(stored_data) > 100,
            tooltip_data=tooltip_data if len(stored_data) < 200 else None,
            tooltip_duration=3000,
            css=[{
                'selector': '.dash-table-tooltip',
                'rule': '''
                    background-color: #111827 !important;
                    border: 1px solid #374151 !important;
                    color: #F9FAFB !important;
                    border-radius: 6px !important;
                    max-width: 300px !important;
                '''
            }] if len(stored_data) < 200 else []
        )

        return html.Div([
            # Statistics header
            html.Div([
                html.Span(f"📊 {len(stored_data)} patterns detected",
                          style={'color': '#9CA3AF', 'marginRight': '20px'}),
                html.Div([
                    html.Span("✅ Confirmed",
                              style={'marginRight': '10px', 'padding': '4px 8px',
                                     'backgroundColor': 'rgba(16, 185, 129, 0.2)',
                                     'borderRadius': '4px', 'fontSize': '12px'}),
                    html.Span("⏳ Pending",
                              style={'marginRight': '10px', 'padding': '4px 8px',
                                     'backgroundColor': 'rgba(245, 158, 11, 0.2)',
                                     'borderRadius': '4px', 'fontSize': '12px'}),
                    html.Span("❌ Failed",
                              style={'marginRight': '10px', 'padding': '4px 8px',
                                     'backgroundColor': 'rgba(239, 68, 68, 0.2)',
                                     'borderRadius': '4px', 'fontSize': '12px'}),
                    html.Span("ℹ️ Info",
                              style={'padding': '4px 8px',
                                     'backgroundColor': 'rgba(59, 130, 246, 0.2)',
                                     'borderRadius': '4px', 'fontSize': '12px'})
                ], style={'display': 'flex', 'flexWrap': 'wrap'})
            ], style={'marginBottom': '20px'}),

            # The table
            table
        ])

    except Exception as e:
        print(f"Error loading candlestick table: {e}")
        return html.Div(f"Error loading table: {str(e)}", style={'color': 'red'})


# Candlestick table loading callback
@app.callback(
    [Output('candlestick-table-content', 'children'),
     Output('candlestick-table-collapse', 'is_open'),
     Output('candlestick-table-load-btn', 'disabled'),
     Output('candlestick-table-minimize-btn', 'disabled'),
     Output('candlestick-table-close-btn', 'disabled')],
    [Input('candlestick-table-load-btn', 'n_clicks'),
     Input('candlestick-table-minimize-btn', 'n_clicks'),
     Input('candlestick-table-close-btn', 'n_clicks')],
    [State('candlestick-data-store', 'data'),
     State('candlestick-table-collapse', 'is_open')],
    prevent_initial_call=True
)
def handle_candlestick_table_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if 'load-btn' in button_id and load_clicks:
        # Load the candlestick table
        table_content = load_candlestick_table(stored_data)
        return table_content, True, True, False, False

    elif 'minimize-btn' in button_id and minimize_clicks:
        # Minimize table
        return dash.no_update, False, False, False, False

    elif 'close-btn' in button_id and close_clicks:
        # Close/unload table
        return html.Div(), False, False, True, True

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


def load_specific_analysis_table(table_id, stored_data):
    """Load a specific analysis table based on table_id"""
    try:
        if not stored_data:
            return html.Div("No analysis data available", style={'color': 'red'})

        # Pre-define common styles to avoid repetition
        cell_style = {
            'backgroundColor': '#1e2126',
            'color': 'white',
            'border': '1px solid #444',
            'textAlign': 'left',
            'fontFamily': 'Arial',
            'fontSize': '14px'
        }

        header_style = {'backgroundColor': '#2d3139', 'fontWeight': 'bold', 'border': '1px solid #444'}

        # Table creation mapping
        if table_id == 'indicator-scores-table':
            summary_data = stored_data.get('summary_data', [])
            if not summary_data:
                return html.Div("No indicator scores data available", style={'color': 'orange'})

            table = dash_table.DataTable(
                data=summary_data,
                columns=[
                    {"name": "Indicator", "id": "Indicator"},
                    {"name": "Score (/10)", "id": "Score"},
                    {"name": "Weight (%)", "id": "Weight (%)"},
                    {"name": "Contribution", "id": "Contribution"}
                ],
                style_cell={**cell_style, 'fontSize': '14px'},
                style_header=header_style,
                style_data_conditional=[
                    {'if': {'filter_query': '{Indicator} = TOTAL'},
                     'backgroundColor': '#00FF88', 'color': 'black', 'fontWeight': 'bold'}
                ],
                virtualization=True,
                page_action="native",
                page_size=15,
                sort_action="native",
                filter_action="native"
            )

            return html.Div([
                html.Div([
                    html.Span(f"📊 {len(summary_data)} indicators analyzed",
                              style={'color': '#9CA3AF', 'marginRight': '20px'}),
                    html.Div([
                        html.Span("High Impact",
                                  style={'marginRight': '10px', 'padding': '4px 8px',
                                         'backgroundColor': 'rgba(0, 255, 136, 0.2)',
                                         'borderRadius': '4px', 'fontSize': '12px'}),
                        html.Span("Medium Impact",
                                  style={'marginRight': '10px', 'padding': '4px 8px',
                                         'backgroundColor': 'rgba(255, 184, 77, 0.2)',
                                         'borderRadius': '4px', 'fontSize': '12px'}),
                        html.Span("Low Impact",
                                  style={'padding': '4px 8px',
                                         'backgroundColor': 'rgba(139, 139, 139, 0.2)',
                                         'borderRadius': '4px', 'fontSize': '12px'})
                    ], style={'display': 'flex', 'flexWrap': 'wrap'})
                ], style={'marginBottom': '20px'}),
                table
            ])

        elif table_id == 'detailed-explanations-table':
            explanations_data = stored_data.get('explanations_data', [])
            if not explanations_data:
                return html.Div("No explanations data available", style={'color': 'orange'})

            table = dash_table.DataTable(
                data=explanations_data,
                columns=[
                    {"name": "Indicator", "id": "Indicator"},
                    {"name": "Explanation", "id": "Explanation"}
                ],
                style_cell={
                    **cell_style,
                    'whiteSpace': 'normal',
                    'height': 'auto'
                },
                style_header=header_style,
                style_data={'whiteSpace': 'normal', 'height': 'auto', 'lineHeight': '15px'},
                virtualization=True,
                page_action="native",
                page_size=10,
                sort_action="native",
                filter_action="native"
            )

            return html.Div([
                html.Div([
                    html.Span(f"💬 {len(explanations_data)} detailed explanations",
                              style={'color': '#9CA3AF', 'marginBottom': '20px'}),
                ], style={'marginBottom': '20px'}),
                table
            ])

        else:
            return html.Div(f"Analysis table {table_id} not found", style={'color': 'red'})

    except Exception as e:
        print(f"Error loading analysis table {table_id}: {e}")
        return html.Div(f"Error loading table: {str(e)}", style={'color': 'red'})


# Analysis table IDs
analysis_table_ids = ["indicator-scores-table", "detailed-explanations-table"]

# Individual analysis table loading callbacks
for table_id in analysis_table_ids:
    @app.callback(
        [Output(f'{table_id}-content', 'children'),
         Output(f'{table_id}-collapse', 'is_open'),
         Output(f'{table_id}-load-btn', 'disabled'),
         Output(f'{table_id}-minimize-btn', 'disabled'),
         Output(f'{table_id}-close-btn', 'disabled')],
        [Input(f'{table_id}-load-btn', 'n_clicks'),
         Input(f'{table_id}-minimize-btn', 'n_clicks'),
         Input(f'{table_id}-close-btn', 'n_clicks')],
        [State('analysis-tables-data-store', 'data'),
         State(f'{table_id}-collapse', 'is_open')],
        prevent_initial_call=True
    )
    def handle_analysis_table_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open,
                                       table_id=table_id):
        ctx = dash.callback_context
        if not ctx.triggered:
            return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

        button_id = ctx.triggered[0]['prop_id'].split('.')[0]

        if 'load-btn' in button_id and load_clicks:
            # Load the specific analysis table
            table_content = load_specific_analysis_table(table_id, stored_data)
            return table_content, True, True, False, False

        elif 'minimize-btn' in button_id and minimize_clicks:
            # Minimize table
            return dash.no_update, False, False, False, False

        elif 'close-btn' in button_id and close_clicks:
            # Close/unload table
            return html.Div(), False, False, True, True

        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


# Bulk operations for analysis tables
@app.callback(
    [Output(f'{table_id}-load-btn', 'n_clicks', allow_duplicate=True) for table_id in
     ["indicator-scores-table"]],
    [Input('load-high-priority-analysis', 'n_clicks')],
    [State(f'{table_id}-load-btn', 'n_clicks') for table_id in ["indicator-scores-table"]],
    prevent_initial_call=True
)
def load_high_priority_analysis_tables(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


@app.callback(
    [Output(f'{table_id}-load-btn', 'n_clicks', allow_duplicate=True) for table_id in analysis_table_ids],
    [Input('load-all-analysis-tables', 'n_clicks')],
    [State(f'{table_id}-load-btn', 'n_clicks') for table_id in analysis_table_ids],
    prevent_initial_call=True
)
def load_all_analysis_tables(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


@app.callback(
    [Output(f'{table_id}-close-btn', 'n_clicks', allow_duplicate=True) for table_id in analysis_table_ids],
    [Input('close-all-analysis-tables', 'n_clicks')],
    [State(f'{table_id}-close-btn', 'n_clicks') for table_id in analysis_table_ids],
    prevent_initial_call=True
)
def close_all_analysis_tables(n_clicks, *current_clicks):
    if n_clicks:
        return [(c or 0) + 1 for c in current_clicks]
    return [no_update] * len(current_clicks)


def load_summary_chart(stored_data):
    """Load the summary price chart"""
    try:
        if not stored_data:
            return html.Div("No chart data available", style={'color': 'red'})

        import pandas as pd

        # Reconstruct data from stored_data
        data_records = stored_data.get('data', [])
        data_index = stored_data.get('data_index', [])
        period = stored_data.get('period', '1y')
        symbol = stored_data.get('symbol', 'UNKNOWN')
        previous_close = stored_data.get('previous_close')

        if not data_records:
            return html.Div("No price data available", style={'color': 'orange'})

        # Reconstruct DataFrame
        data = pd.DataFrame.from_records(data_records)
        if data_index:
            data.index = pd.to_datetime(data_index)

        # Create the chart
        from charts import create_summary_price_chart
        fig = create_summary_price_chart(data, period, symbol, previous_close)

        return dcc.Graph(
            id='summary-chart-graph',
            figure=fig,
            style={'height': '450px'}
        )

    except Exception as e:
        print(f"Error loading summary chart: {e}")
        return html.Div(f"Error loading chart: {str(e)}", style={'color': 'red'})


# Summary chart loading callback
@app.callback(
    [Output('summary-chart-content', 'children'),
     Output('summary-chart-collapse', 'is_open'),
     Output('summary-chart-load-btn', 'disabled'),
     Output('summary-chart-minimize-btn', 'disabled'),
     Output('summary-chart-close-btn', 'disabled')],
    [Input('summary-chart-load-btn', 'n_clicks'),
     Input('summary-chart-minimize-btn', 'n_clicks'),
     Input('summary-chart-close-btn', 'n_clicks')],
    [State('summary-chart-data-store', 'data'),
     State('summary-chart-collapse', 'is_open')],
    prevent_initial_call=True
)
def handle_summary_chart_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if 'load-btn' in button_id and load_clicks:
        # Load the summary chart
        chart_content = load_summary_chart(stored_data)
        return chart_content, True, True, False, False

    elif 'minimize-btn' in button_id and minimize_clicks:
        # Minimize chart
        return dash.no_update, False, False, False, False

    elif 'close-btn' in button_id and close_clicks:
        # Close/unload chart
        return html.Div(), False, False, True, True

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


def load_intrinsic_value_analysis(stored_data):
    """Load the enhanced intrinsic value analysis"""
    try:
        if not stored_data:
            return html.Div("No valuation data available", style={'color': 'red'})

        symbol = stored_data.get('symbol', 'UNKNOWN')
        info = stored_data.get('info', {})

        if not info:
            return html.Div("No company information available for valuation", style={'color': 'orange'})

        # Import and use the existing intrinsic value creation function
        from ui_layouts import create_intrinsic_value_card

        # Create the full intrinsic value analysis
        intrinsic_value_content = create_intrinsic_value_card(symbol, info)

        return intrinsic_value_content

    except Exception as e:
        print(f"Error loading intrinsic value analysis: {e}")
        import traceback
        print(f"Full traceback: {traceback.format_exc()}")
        return html.Div(f"Error loading valuation analysis: {str(e)}", style={'color': 'red'})


# Intrinsic value loading callback
@app.callback(
    [Output('intrinsic-value-content', 'children'),
     Output('intrinsic-value-collapse', 'is_open'),
     Output('intrinsic-value-load-btn', 'disabled'),
     Output('intrinsic-value-minimize-btn', 'disabled'),
     Output('intrinsic-value-close-btn', 'disabled')],
    [Input('intrinsic-value-load-btn', 'n_clicks'),
     Input('intrinsic-value-minimize-btn', 'n_clicks'),
     Input('intrinsic-value-close-btn', 'n_clicks')],
    [State('intrinsic-value-data-store', 'data'),
     State('intrinsic-value-collapse', 'is_open')],
    prevent_initial_call=True
)
def handle_intrinsic_value_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if 'load-btn' in button_id and load_clicks:
        # Load the intrinsic value analysis
        analysis_content = load_intrinsic_value_analysis(stored_data)
        return analysis_content, True, True, False, False

    elif 'minimize-btn' in button_id and minimize_clicks:
        # Minimize analysis
        return dash.no_update, False, False, False, False

    elif 'close-btn' in button_id and close_clicks:
        # Close/unload analysis
        return html.Div(), False, False, True, True

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


def load_financial_health_analysis(stored_data):
    """Load the financial health analysis with 2x2 grid layout - FIXED VERSION"""
    try:
        if not stored_data:
            return html.Div("No financial data available", style={'color': 'red'})

        symbol = stored_data.get('symbol', 'UNKNOWN')
        financial_data = stored_data.get('financial_data')

        # ✅ ENHANCED: Check for trend-specific data first
        revenue_data = stored_data.get('revenue_data', [])
        years_data = stored_data.get('years_data', [])

        # ✅ FIX: If financial_data is missing OR trend data is missing, fetch fresh data
        if not financial_data or not revenue_data or not years_data:
            try:
                from data_fetchers import fetch_financial_data
                print(f"🔄 Fetching financial data for {symbol} (lazy loading - trend fix)")
                financial_data = fetch_financial_data(symbol, period='annual')

                if not financial_data:
                    return html.Div("Unable to fetch financial health data for analysis", style={'color': 'orange'})

                # ✅ ENSURE: Update trend data for chart rendering
                revenue_data = financial_data.get('revenue', [])
                years_data = financial_data.get('years', [])

                print(f"✅ Trend data available: {len(revenue_data)} revenue points, {len(years_data)} years")

            except Exception as e:
                print(f"❌ Error fetching financial data: {e}")
                return html.Div("No financial health data available for analysis", style={'color': 'orange'})

        # ✅ VALIDATION: Ensure trend data is sufficient
        if len(revenue_data) < 2 or len(years_data) < 2:
            print(f"⚠️ Insufficient trend data: {len(revenue_data)} revenue, {len(years_data)} years")
            # Create a minimal financial_data dict for other components
            if not financial_data:
                financial_data = {
                    'revenue': revenue_data,
                    'years': years_data,
                    'revenue_growth': {'cagr': 0, 'trend': 'Insufficient Data'}
                }

        # Import and use the existing financial health creation function
        from ui_layouts import create_enhanced_financial_health_indicator

        # Create the full financial health analysis
        financial_health_content = create_enhanced_financial_health_indicator(financial_data, symbol)

        return financial_health_content

    except Exception as e:
        print(f"Error loading financial health analysis: {e}")
        import traceback
        print(f"Full traceback: {traceback.format_exc()}")
        return html.Div(f"Error loading financial health analysis: {str(e)}", style={'color': 'red'})


# Financial health loading callback
@app.callback(
    [Output('financial-health-content', 'children'),
     Output('financial-health-collapse', 'is_open'),
     Output('financial-health-load-btn', 'disabled'),
     Output('financial-health-minimize-btn', 'disabled'),
     Output('financial-health-close-btn', 'disabled')],
    [Input('financial-health-load-btn', 'n_clicks'),
     Input('financial-health-minimize-btn', 'n_clicks'),
     Input('financial-health-close-btn', 'n_clicks')],
    [State('financial-health-data-store', 'data'),
     State('financial-health-collapse', 'is_open')],
    prevent_initial_call=True
)
def handle_financial_health_controls(load_clicks, minimize_clicks, close_clicks, stored_data, is_open):
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    print(f"🔧 Loading Financial Health - Data keys: {list(stored_data.keys()) if stored_data else 'None'}")
    if stored_data:
        print(f"🔧 Revenue data length: {len(stored_data.get('revenue_data', []))}")
        print(f"🔧 Years data length: {len(stored_data.get('years_data', []))}")

    if 'load-btn' in button_id and load_clicks:
        # Load the financial health analysis
        analysis_content = load_financial_health_analysis(stored_data)
        return analysis_content, True, True, False, False

    elif 'minimize-btn' in button_id and minimize_clicks:
        # Minimize analysis
        return dash.no_update, False, False, False, False

    elif 'close-btn' in button_id and close_clicks:
        # Close/unload analysis
        return html.Div(), False, False, True, True

    return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update


# Try Different Symbol
@app.callback(
    Output('stock-symbol', 'value'),
    Output('stock-symbol', 'style'),
    Input('btn-try-again', 'n_clicks'),
    prevent_initial_call=True
)
def handle_try_again_button(n_clicks):
    """Clear the symbol input and focus it when 'Try Different Symbol' is clicked"""
    if n_clicks:
        # Clear the input and highlight it
        return "", {
            'width': '300px',
            'height': '45px',
            'fontSize': '16px',
            'borderRadius': '8px',
            'border': '2px solid #00FF88',  # Highlight with green border
            'backgroundColor': '#2d3139',
            'color': '#FFFFFF',
            'paddingLeft': '10px',
            'boxShadow': '0 0 10px rgba(0, 255, 136, 0.3)'  # Glow effect
        }
    raise dash.exceptions.PreventUpdate


@app.callback(
    Output('symbol-help-modal', 'is_open'),
    [Input('btn-symbol-help', 'n_clicks'),
     Input('close-symbol-help', 'n_clicks')],
    [State('symbol-help-modal', 'is_open')],
    prevent_initial_call=True
)
def handle_symbol_help_button(help_clicks, close_clicks, is_open):
    """Simply show/hide symbol lookup help modal - content is defined in layout"""

    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate

    button_id = ctx.triggered[0]['prop_id'].split('.')[0]

    if button_id == 'btn-symbol-help' and help_clicks:
        return True  # Just open the modal

    elif button_id == 'close-symbol-help':
        return False  # Just close the modal

    raise dash.exceptions.PreventUpdate


# update favorite stocks data
@app.callback(
    [Output('favorites-update-status', 'data'),
     Output('favorites-refresh', 'data', allow_duplicate=True)],
    [Input('favorites-update-interval', 'n_intervals')],
    prevent_initial_call=True
)
def update_favorites_periodically(n_intervals):
    """Periodic callback to update favorite stocks data"""
    if n_intervals > 0:
        try:
            updated_count = update_favorite_stocks_data()

            status = {
                'last_update': dt_module.datetime.now().isoformat(),
                'updated_count': updated_count,
                'interval_count': n_intervals
            }

            logger.info("Periodic favorites update completed: %s stocks updated", updated_count)
            return status, n_intervals

        except Exception as e:
            logger.error("Periodic favorites update failed: %s", e)
            return {
                'last_update': dt_module.datetime.now().isoformat(),
                'error': 'Update failed',
                'interval_count': n_intervals
            }, n_intervals

    return dash.no_update, dash.no_update


# Manual refresh callback for favorites
@app.callback(
    [Output('refresh-status', 'children'),
     Output('favorites-refresh', 'data', allow_duplicate=True)],
    Input('btn-manual-refresh-favorites', 'n_clicks'),
    State('tabs-favorites', 'value'),
    prevent_initial_call=True
)
def manual_refresh_favorites(n_clicks, active_tab_value):
    if not n_clicks or not active_tab_value:
        raise dash.exceptions.PreventUpdate

    print(f"🔘 MANUAL REFRESH TRIGGERED: n_clicks={n_clicks}, tab={active_tab_value}")

    try:
        from datetime import datetime, timezone  # ADD THIS IMPORT

        # Trigger data update
        updated_count = update_favorite_stocks_data()

        print(f"🔄 Update completed: {updated_count} stocks updated")

        # Create refresh signal with timestamp
        refresh_signal = datetime.now().isoformat()

        print(f"🎯 EMITTING REFRESH SIGNAL: {refresh_signal}")

        status_msg = f"✅ Updated {updated_count} stocks at {datetime.now().strftime('%H:%M:%S')}"
        return status_msg, refresh_signal

    except Exception as e:
        from datetime import datetime, timezone  # ADD THIS IMPORT HERE TOO
        error_msg = f"❌ Refresh failed: {str(e)}"
        print(f"❌ REFRESH ERROR: {e}")
        return error_msg, dash.no_update



@app.callback(
    Output("key-interpretations-collapse", "is_open"),
    Output("key-interpretations-content", "children"),
    Output("minimize-key-interpretations-btn", "disabled"),
    Output("close-key-interpretations-btn", "disabled"),
    Input("load-key-interpretations-btn", "n_clicks"),
    Input("minimize-key-interpretations-btn", "n_clicks"),
    Input("close-key-interpretations-btn", "n_clicks"),
    State("key-interpretations-collapse", "is_open"),
    State("interpretations-data-store", "data"),
    prevent_initial_call=True
)
def toggle_key_interpretations(load_click, minimize_click, close_click, is_open, insights):
    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate

    button_id = ctx.triggered[0]["prop_id"].split(".")[0]

    if button_id == "load-key-interpretations-btn":
        # Build interpretation cards from insights
        if not insights:
            cards = dbc.Alert("No interpretations available", color="info")
        else:
            cards = []
            for asset_key, asset_insights in insights.items():
                if not asset_insights:
                    continue
                # Choose color/icon
                if asset_key in ['market_beta', 'idiosyncratic', 'safe_haven', 'volatility', 'overall']:
                    card_color = '#FF8C00'
                    border_style = '2px solid #FF8C00'
                    icon = '🎯' if asset_key == 'overall' else '📊'
                else:
                    card_color = '#00FF88'
                    border_style = '2px solid #00FF88'
                    icon = '📈'

                cards.append(
                    dbc.Card(
                        dbc.CardBody([
                            html.H5(f"{icon} {asset_insights.get('title', '')}",
                                    style={'color': card_color}),
                            dcc.Markdown(f"**Bottom Line:** {asset_insights.get('summary', '')}",
                                         style={'color': 'white'}),
                            html.Hr(style={'borderColor': '#444'}),
                            dcc.Markdown("\n".join(asset_insights.get('details', [])),
                                         style={'color': '#DDDDDD'})
                        ]),
                        className="mb-3",
                        style={'backgroundColor': '#1e2126', 'border': border_style, 'borderRadius': '8px'}
                    )
                )

        return True, cards, False, False

    elif button_id == "minimize-key-interpretations-btn":
        return False, dash.no_update, False, False
    elif button_id == "close-key-interpretations-btn":
        return False, "", True, True

    return is_open, dash.no_update, False, False






@app.callback(
    Output('live-time', 'children'),
    Output('location-info', 'children'),
    Input('widget-ticker-interval', 'n_intervals')
)
def update_time_location(n_intervals):
    now = dt_module.datetime.now()
    time_str = now.strftime('%H:%M:%S')
    location_str = "London, UK"
    return time_str, location_str



if __name__ == '__main__':
    # Initialize ticker data on startup
    try:
        db_path = db.init_db()  # creates trading_data.db in the project folder (or uses TRADING_DB_PATH)
        print(f"SQLite DB initialised at: {db_path}")
        ticker_manager.refresh_data()
        print("✅ Initial ticker data loaded")
    except Exception as e:
        print(f"❌ Error loading initial ticker data: {e}")

    app.run(host="0.0.0.0", port=8080, debug=False)

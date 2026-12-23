# trading_modular/charts.py

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np


def _finite_numeric(series_list):
    """Concatenate series, coerce object/None values to float, and keep finite entries only."""
    vals = pd.to_numeric(pd.concat(series_list), errors='coerce').dropna()
    return vals[np.isfinite(vals)]




def create_correlation_price_chart(price_data, primary_symbol, comparison_symbol):
    """
    Creates a line chart comparing the normalized percentage change of two assets.
    Normalization allows for an apples-to-apples comparison of performance.
    """
    df = price_data[[primary_symbol, comparison_symbol]].dropna().copy()
    if df.empty or (df.iloc[0] == 0).any():
        fig = go.Figure()
        fig.update_layout(
            title=f"Insufficient data: {primary_symbol} vs. {comparison_symbol}",
            template='plotly_dark',
            height=350,
        )
        return fig
    # Normalize data to start at a common baseline (100)
    normalized_df = (df / df.iloc[0]) * 100

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=normalized_df.index, y=normalized_df[primary_symbol],
        mode='lines', name=primary_symbol, line=dict(color='#00FF88', width=2)
    ))
    fig.add_trace(go.Scatter(
        x=normalized_df.index, y=normalized_df[comparison_symbol],
        mode='lines', name=comparison_symbol, line=dict(color='orange', width=2)
    ))

    fig.update_layout(
        title=f"Performance: {primary_symbol} vs. {comparison_symbol}",
        template='plotly_dark',
        height=350,
        yaxis_title="Normalized Performance (%)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    return fig


def create_correlation_heatmap(correlation_matrix):
    """
    Creates a visually appealing heatmap of the correlation matrix.
    """
    fig = go.Figure(data=go.Heatmap(
        z=correlation_matrix.values,
        x=correlation_matrix.columns,
        y=correlation_matrix.index,
        colorscale='Viridis',  # A colorblind-friendly scale
        zmin=-1,
        zmax=1,
        text=correlation_matrix.round(2).astype(str).values,
        texttemplate="%{text}",
        hoverongaps=False
    ))
    fig.update_layout(
        title='Asset Correlation Matrix (Daily Returns)',
        template='plotly_dark',
        height=400,
    )
    return fig


def create_uk_comparison_chart(price_data, primary_symbol):
    """
    Creates a comparison chart showing primary stock vs UK indices:
    FTSE 100 (^FTSE), FTSE 250 (^FTMC), FTSE AIM UK 50 (^FTAI), S&P 500 (SPY), VIX (^VIX).
    Normalizes all assets to show percentage performance from a common starting point.
    """
    uk_assets = {
        '^FTSE': {'name': 'FTSE 100', 'color': '#026e00', 'width': 2},
        '^FTMC': {'name': 'FTSE 250', 'color': '#2a9fd6', 'width': 2},
        '^FTAI': {'name': 'FTSE AIM', 'color': '#7f3c8d', 'width': 2},
        'SPY': {'name': 'S&P 500', 'color': '#FF8800', 'width': 2},
        '^VIX': {'name': 'VIX (Fear Index)', 'color': '#FF4444', 'width': 2}
    }

    available_assets = [col for col in price_data.columns if col in [primary_symbol] + list(uk_assets.keys())]
    if len(available_assets) < 2:
        fig = go.Figure()
        fig.update_layout(
            title="Insufficient data for UK Comparisons",
            template='plotly_dark',
            height=450
        )
        return fig

    comparison_data = price_data[available_assets].dropna()
    if comparison_data.empty:
        fig = go.Figure()
        fig.update_layout(
            title="No overlapping data available for UK comparison",
            template='plotly_dark',
            height=500
        )
        return fig

    normalized_data = (comparison_data / comparison_data.iloc[0]) * 100
    fig = go.Figure()

    # Primary stock
    if primary_symbol in normalized_data.columns:
        fig.add_trace(go.Scatter(
            x=normalized_data.index,
            y=normalized_data[primary_symbol],
            mode='lines',
            name=f'{primary_symbol.upper()} (Primary)',
            line=dict(color='#00FF88', width=3),
            hovertemplate=f'{primary_symbol.upper()}<br>Date: %{{x}}<br>Performance: %{{y:.2f}}%<extra></extra>'
        ))

    # Add comparison indices
    for symbol, config in uk_assets.items():
        if symbol in normalized_data.columns:
            fig.add_trace(go.Scatter(
                x=normalized_data.index,
                y=normalized_data[symbol],
                mode='lines',
                name=config['name'],
                line=dict(color=config['color'], width=config['width']),
                hovertemplate=f'{config["name"]}<br>Date: %{{x}}<br>Performance: %{{y:.2f}}%<extra></extra>'
            ))

    # Reference line
    fig.add_hline(
        y=100,
        line_dash="dot",
        line_color="rgba(255,255,255,0.3)",
        annotation_text="Starting Point (100%)",
        annotation_position="right"
    )

    # Performance subtitle
    if len(normalized_data) > 1:
        latest_perf = normalized_data.iloc[-1]
        performance_text = []
        if primary_symbol in latest_perf:
            primary_perf = latest_perf[primary_symbol] - 100
            performance_text.append(f"{primary_symbol.upper()}: {primary_perf:+.1f}%")
        for symbol, config in uk_assets.items():
            if symbol in latest_perf:
                asset_perf = latest_perf[symbol] - 100
                performance_text.append(f"{config['name']}: {asset_perf:+.1f}%")
        subtitle = " | Current Performance: " + " | ".join(performance_text)
    else:
        subtitle = ""

    fig.update_layout(
        title=dict(
            text=f"UK & US Indices Performance Comparison{subtitle}",
            font=dict(size=16, color='#FFFFFF'),
            x=0.5,
            xanchor='center'
        ),
        template='plotly_dark',
        height=500,
        yaxis_title="Normalized Performance (%)",
        xaxis_title="Date",
        hovermode='x unified',
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.2,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(0,0,0,0.5)",
            bordercolor="rgba(255,255,255,0.2)",
            borderwidth=1
        ),
        margin=dict(l=50, r=50, t=80, b=100),
        plot_bgcolor='#20232a',
        paper_bgcolor='#20232a',
        xaxis=dict(showgrid=True, gridcolor='rgba(255,255,255,0.1)', zeroline=False),
        yaxis=dict(showgrid=True, gridcolor='rgba(255,255,255,0.1)', zeroline=False, ticksuffix='%')
    )

    return fig


def create_multi_asset_comparison_chart(price_data, primary_symbol):
    """
    Creates a comprehensive comparison chart showing the primary stock vs VIX, Gold, and Oil.
    Normalizes all assets to show percentage performance from a common starting point.

    Args:
        price_data (pd.DataFrame): DataFrame containing price data for all assets
        primary_symbol (str): The main stock symbol being analyzed

    Returns:
        plotly.graph_objects.Figure: Multi-asset comparison chart
    """
    # Define the assets to compare (ensure we have the right symbols)
    comparison_assets = {
        '^VIX': {'name': 'VIX (Fear Index)', 'color': '#FF4444', 'width': 2},
        'GC=F': {'name': 'Gold Futures', 'color': '#FFD700', 'width': 2},
        'CL=F': {'name': 'Crude Oil (WTI)', 'color': '#8B4513', 'width': 2}
    }

    # Add Brent oil as backup if WTI not available
    if 'BZ=F' in price_data.columns:
        comparison_assets['BZ=F'] = {'name': 'Brent Oil', 'color': '#654321', 'width': 2}

    # Ensure primary symbol is included
    available_assets = [col for col in price_data.columns if col in [primary_symbol] + list(comparison_assets.keys())]

    if len(available_assets) < 2:
        # Return empty figure if insufficient data
        subtitle = "Insufficient data for comparison"
        fig = go.Figure()
        fig.update_layout(
            title=dict(
                text=f"Multi-Asset Performance Comparison<br><sub>{subtitle}</sub>",
                font=dict(size=16, color='#FFFFFF'),
                x=0.5,
                xanchor='center'
            ),
            template='plotly_dark',
            height=450,  # Match other charts' height
            width=None,
            yaxis_title="Normalized Performance (%)",
            xaxis_title="Date",
            hovermode='x unified',
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.2,
                xanchor="center",
                x=0.5,
                bgcolor="rgba(0,0,0,0.5)",
                bordercolor="rgba(255,255,255,0.2)",
                borderwidth=1
            ),
            margin=dict(l=40, r=40, t=50, b=40),
            plot_bgcolor='#20232a',  # The "internal" box color
            paper_bgcolor='#20232a',  # The same, for framing effect
            xaxis=dict(
                showgrid=True,
                gridcolor='rgba(255,255,255,0.1)',
                zeroline=False
            ),
            yaxis=dict(
                showgrid=True,
                gridcolor='rgba(255,255,255,0.1)',
                zeroline=False,
                ticksuffix='%'
            )
        )

        return fig

    # Select data for available assets
    comparison_data = price_data[available_assets].dropna()

    if comparison_data.empty:
        fig = go.Figure()
        fig.update_layout(
            title="No overlapping data available for comparison",
            template='plotly_dark',
            height=500
        )
        return fig

    # Normalize all data to percentage change from first available point
    normalized_data = (comparison_data / comparison_data.iloc[0]) * 100

    # Create the figure
    fig = go.Figure()

    # Add primary stock line (most prominent)
    if primary_symbol in normalized_data.columns:
        fig.add_trace(go.Scatter(
            x=normalized_data.index,
            y=normalized_data[primary_symbol],
            mode='lines',
            name=f'{primary_symbol.upper()} (Primary)',
            line=dict(color='#00FF88', width=3),
            hovertemplate=f'<b>{primary_symbol.upper()}</b><br>' +
                          'Date: %{x}<br>' +
                          'Performance: %{y:.2f}%<br>' +
                          '<extra></extra>'
        ))

    # Add comparison asset lines
    for symbol, config in comparison_assets.items():
        if symbol in normalized_data.columns:
            fig.add_trace(go.Scatter(
                x=normalized_data.index,
                y=normalized_data[symbol],
                mode='lines',
                name=config['name'],
                line=dict(color=config['color'], width=config['width']),
                hovertemplate=f'<b>{config["name"]}</b><br>' +
                              'Date: %{x}<br>' +
                              'Performance: %{y:.2f}%<br>' +
                              '<extra></extra>'
            ))

    # Add horizontal reference line at 100% (starting point)
    fig.add_hline(
        y=100,
        line_dash="dot",
        line_color="rgba(255,255,255,0.3)",
        annotation_text="Starting Point (100%)",
        annotation_position="right"
    )

    # Calculate performance statistics for subtitle
    if len(normalized_data) > 1:
        latest_performance = normalized_data.iloc[-1]
        performance_text = []

        if primary_symbol in latest_performance:
            primary_perf = latest_performance[primary_symbol] - 100
            performance_text.append(f"{primary_symbol}: {primary_perf:+.1f}%")

        for symbol, config in comparison_assets.items():
            if symbol in latest_performance:
                asset_perf = latest_performance[symbol] - 100
                performance_text.append(f"{config['name'].split()[0]}: {asset_perf:+.1f}%")

        subtitle = "Current Performance: " + " | ".join(performance_text[:4])  # Limit to 4 items
    else:
        subtitle = "Multi-Asset Performance Comparison"

    # Update layout with wider design
    fig.update_layout(
        title=dict(
            text=f"Multi-Asset Performance Comparison<br><sub>{subtitle}</sub>",
            font=dict(size=16, color='#FFFFFF'),
            x=0.5,
            xanchor='center'
        ),
        template='plotly_dark',
        height=500,  # Increased height for better visibility
        width=None,  # Let it use full available width
        yaxis_title="Normalized Performance (%)",
        xaxis_title="Date",
        hovermode='x unified',
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.2,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(0,0,0,0.5)",
            bordercolor="rgba(255,255,255,0.2)",
            borderwidth=1
        ),
        margin=dict(l=50, r=50, t=80, b=100),
        plot_bgcolor='#20232a',
        paper_bgcolor='#20232a',
        xaxis=dict(
            showgrid=True,
            gridcolor='rgba(255,255,255,0.1)',
            zeroline=False
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor='rgba(255,255,255,0.1)',
            zeroline=False,
            ticksuffix='%'
        )
    )

    return fig


def create_macro_risk_gauge(gauge_value, gauge_color, gauge_text):
    """
    Creates a gauge to visualize the current macro risk environment.
    """
    display_text = str(gauge_text or "")
    if " | " in display_text and "<br>" not in display_text:
        parts = display_text.split(" | ")
        if len(parts) >= 3:
            display_text = " | ".join(parts[:2]) + "<br>" + " | ".join(parts[2:])

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=gauge_value,
        title={'text': display_text, 'font': {'size': 11}},
        domain={'x': [0, 1], 'y': [0, 1]},
        gauge={
            'axis': {'range': [0, 100], 'tickwidth': 1, 'tickcolor': "darkblue"},
            'bar': {'color': gauge_color},
            'steps': [
                {'range': [0, 35], 'color': 'rgba(255, 68, 68, 0.7)'},  # Risk-Off
                {'range': [35, 65], 'color': 'rgba(255, 170, 0, 0.7)'},  # Neutral
                {'range': [65, 100], 'color': 'rgba(0, 255, 136, 0.7)'}  # Risk-On
            ],
            'threshold': {
                'line': {'color': '#FFFFFF', 'width': 4},
                'thickness': 0.8,
                'value': gauge_value
            },
        }
    ))
    fig.update_layout(
        title={
            'text': 'Macro Risk Environment',
            'font': {'size': 18, 'color': '#00FF88'},
            'x': 0.5,
            'xanchor': 'center'
        },
        template='plotly_dark',
        height=400,
        margin=dict(l=20, r=20, t=60, b=10),
    )
    return fig


def create_summary_price_chart(data, period, symbol, previous_close):
    """Creates a price chart for the summary tab based on the selected period."""
    if data.empty:
        return go.Figure().update_layout(title="No data available for this period.", template='plotly_dark')

    period_map = {
        '1d': '1 Day', '5d': '5 Days',
        '1mo': '1 Month', '3mo': '3 Months', '6mo': '6 Months',
        '1y': '1 Year', '2y': '2 Years', '5y': '5 Years', 'max': 'Max'
    }
    chart_title = f"{symbol.upper()} - Price Movement ({period_map.get(period, period.capitalize())})"

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=data.index,
        y=data['Close'],
        mode='lines',
        line=dict(color='#00FF88', width=2),
        fill='tozeroy',
        fillcolor='rgba(0, 255, 136, 0.1)',
        name='Price'
    ))

    if previous_close:
        fig.add_hline(
            y=previous_close,
            line_dash="dot",
            line_color="grey",
            annotation_text=f"Previous Close: {previous_close:.2f}",
            annotation_position="bottom right"
        )

    fig.update_layout(
        title=chart_title,
        template='plotly_dark',
        height=450,
        xaxis_title="Date",
        yaxis_title="Price",
        showlegend=False,
        margin=dict(l=40, r=40, t=50, b=40)
    )
    return fig


def create_price_chart(data, indicators):
    """Create the main price chart with moving averages and volume"""
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1,
        subplot_titles=('Price & Moving Averages', 'Volume'), row_heights=[0.7, 0.3]
    )

    fig.add_trace(go.Candlestick(
        x=data.index, open=data['Open'], high=data['High'], low=data['Low'], close=data['Close'],
        name="Price", increasing_line_color='#00FF88', decreasing_line_color='#FF4444'
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=data.index, y=indicators['SMA_50'], line=dict(color='orange', width=2), name='SMA 50'
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=data.index, y=indicators['SMA_200'], line=dict(color='red', width=2), name='SMA 200'
    ), row=1, col=1)

    # Y-Axis Padding
    combined_vals = _finite_numeric([data['Low'], data['High'], indicators['SMA_50'], indicators['SMA_200']])
    y_range = None
    if not combined_vals.empty:
        min_val = float(combined_vals.min())
        max_val = float(combined_vals.max())
        padding = (max_val - min_val) * 0.15 if max_val != min_val else abs(max_val) * 0.05 or 1.0
        y_range = [min_val - padding, max_val + padding]

    close_num = pd.to_numeric(data['Close'], errors='coerce')
    open_num = pd.to_numeric(data['Open'], errors='coerce')
    colors = np.where(close_num < open_num, 'red', 'green')
    fig.add_trace(go.Bar(x=data.index, y=data['Volume'], name='Volume', marker_color=colors), row=2, col=1)

    fig.update_layout(
        title="Price Chart with Moving Averages",
        xaxis_rangeslider_visible=False,
        height=600,
        template='plotly_dark',
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
        margin=dict(b=100)
    )
    if y_range is not None:
        fig.update_yaxes(range=y_range, row=1, col=1)

    return fig


# In trading_modular/charts.py

def create_rsi_chart(indicators, all_divergences=None):
    """Create RSI chart with clean markers and a single legend entry per divergence type."""
    fig = go.Figure()

    # Add the main RSI line
    fig.add_trace(go.Scatter(
        x=indicators.index, y=indicators['RSI_14'],
        line=dict(color='purple', width=2), name='RSI'
    ))

    # Add overbought/oversold lines
    fig.add_hline(y=70, line_dash="dash", line_color="red", annotation_text="Overbought (70)")
    fig.add_hline(y=30, line_dash="dash", line_color="green", annotation_text="Oversold (30)")

    # --- LEGEND FIX: Flags to ensure legend items appear only once ---
    bullish_legend_added = False
    bearish_legend_added = False

    if all_divergences:
        for div in all_divergences:
            points = div.get('divergence_points', [])
            div_type = div.get('divergence_type', 'Unknown')

            if len(points) == 2 and all(p in indicators.index for p in points):
                y_values = [indicators.loc[p, 'RSI_14'] for p in points]
                is_bullish = (div_type == 'Bullish')

                # Determine properties based on divergence type
                if is_bullish:
                    color = 'lime'
                    symbol = 'triangle-up'
                    legend_group = 'bullish_div'
                    # Check if the legend for this type has been added
                    show_legend_flag = not bullish_legend_added
                    # If we are showing it, update the flag
                    if show_legend_flag:
                        bullish_legend_added = True
                else:  # Bearish
                    color = 'red'
                    symbol = 'triangle-down'
                    legend_group = 'bearish_div'
                    # Check if the legend for this type has been added
                    show_legend_flag = not bearish_legend_added
                    # If we are showing it, update the flag
                    if show_legend_flag:
                        bearish_legend_added = True

                # Add the trace for the divergence line and markers
                fig.add_trace(go.Scatter(
                    x=points,
                    y=y_values,
                    mode='lines+markers',
                    name=f'{div_type} Divergence',
                    line=dict(color=color, width=1.5, dash='dash'),
                    marker=dict(size=10, symbol=symbol),
                    legendgroup=legend_group,
                    showlegend=show_legend_flag  # <-- CRITICAL CHANGE
                ))

    # Update the layout with the visual enhancements
    fig.update_layout(
        title="RSI (Relative Strength Index) with Divergence",
        yaxis_title="RSI",
        height=400,
        template='plotly_dark',
        yaxis=dict(range=[-15, 115]),
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig



def create_macd_chart(indicators):
    """Create MACD chart"""
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1,
                        subplot_titles=('MACD Line & Signal', 'MACD Histogram'), row_heights=[0.6, 0.4])

    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['MACD'], line=dict(color='blue', width=2), name='MACD'),
                  row=1, col=1)
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['MACDs'], line=dict(color='red', width=2), name='Signal'),
                  row=1, col=1)

    macdh_num = pd.to_numeric(indicators['MACDh'], errors='coerce')
    colors = np.where(macdh_num >= 0, 'green', 'red')
    fig.add_trace(go.Bar(x=indicators.index, y=indicators['MACDh'], name='Histogram', marker_color=colors), row=2,
                  col=1)

    fig.update_layout(
        title="MACD (Moving Average Convergence Divergence)",
        height=500,
        template='plotly_dark',
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=100)
    )

    # Y-Axis Padding for MACD lines
    combined_series = _finite_numeric([indicators['MACD'], indicators['MACDs']])
    if not combined_series.empty:
        min_val, max_val = float(combined_series.min()), float(combined_series.max())
        padding = (max_val - min_val) * 0.15 if max_val != min_val else abs(max_val) * 0.05 or 1.0
        fig.update_yaxes(range=[min_val - padding, max_val + padding], row=1, col=1)

    # Y-Axis Padding for Histogram
    hist_series = _finite_numeric([indicators['MACDh']])
    if not hist_series.empty:
        min_hist, max_hist = float(hist_series.min()), float(hist_series.max())
        padding_hist = (max_hist - min_hist) * 0.15 if max_hist != min_hist else abs(max_hist) * 0.05 or 1.0
        fig.update_yaxes(range=[min_hist - padding_hist, max_hist + padding_hist], row=2, col=1)

    return fig


def create_bollinger_bands_chart(data, indicators):
    """Create Bollinger Bands chart"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=data.index, y=data['Close'], line=dict(color='white', width=2), name='Close Price'))
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['BBU'], line=dict(color='red', width=1), name='Upper Band',
                   fill=None))
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['BBL'], line=dict(color='red', width=1), name='Lower Band',
                   fill='tonexty', fillcolor='rgba(255, 0, 0, 0.1)'))
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['BBM'], line=dict(color='orange', width=1, dash='dot'),
                             name='Middle Band (SMA 20)'))

    # Y-Axis Padding
    combined_bb = _finite_numeric([data['Low'], data['High'], indicators['BBL'], indicators['BBU']])
    yaxis_cfg = {}
    if not combined_bb.empty:
        min_val, max_val = float(combined_bb.min()), float(combined_bb.max())
        padding = (max_val - min_val) * 0.15 if max_val != min_val else abs(max_val) * 0.05 or 1.0
        yaxis_cfg = dict(range=[min_val - padding, max_val + padding])

    fig.update_layout(
        title="Bollinger Bands",
        yaxis_title="Price",
        height=400,
        template='plotly_dark',
        yaxis=yaxis_cfg,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def create_stochastic_chart(indicators):
    """Create Stochastic chart"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['STOCHK'], line=dict(color='blue', width=2), name='%K'))
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['STOCHD'], line=dict(color='red', width=2), name='%D'))
    fig.add_hline(y=80, line_dash="dash", line_color="red", annotation_text="Overbought (80)")
    fig.add_hline(y=20, line_dash="dash", line_color="green", annotation_text="Oversold (20)")

    fig.update_layout(
        title="Stochastic Oscillator",
        yaxis_title="Stochastic",
        height=400,
        template='plotly_dark',
        yaxis=dict(range=[-15, 115]),
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def create_aroon_chart(indicators):
    """Create Aroon chart"""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['AROONU_25'], line=dict(color='green', width=2), name='Aroon Up'))
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['AROOND_25'], line=dict(color='red', width=2), name='Aroon Down'))
    fig.add_hline(y=70, line_dash="dash", line_color="gray", annotation_text="Strong Trend (70)")
    fig.add_hline(y=30, line_dash="dash", line_color="gray", annotation_text="Weak Trend (30)")

    fig.update_layout(
        title="Aroon Indicator",
        yaxis_title="Aroon",
        height=400,
        template='plotly_dark',
        yaxis=dict(range=[-15, 115]),
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def create_mfi_chart(indicators):
    """Create Money Flow Index chart"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['MFI'], line=dict(color='orange', width=2), name='MFI'))
    fig.add_hline(y=80, line_dash="dash", line_color="red", annotation_text="Overbought (80)")
    fig.add_hline(y=20, line_dash="dash", line_color="green", annotation_text="Oversold (20)")
    fig.add_hline(y=50, line_dash="dot", line_color="gray", annotation_text="Neutral (50)")

    fig.update_layout(
        title="Money Flow Index (MFI)",
        yaxis_title="MFI",
        height=400,
        template='plotly_dark',
        yaxis=dict(range=[-15, 115]),
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def create_ema_chart(data, indicators):
    """Create EMA chart"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=data.index, y=data['Close'], line=dict(color='white', width=2), name='Close Price'))
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['EMA_short'], line=dict(color='blue', width=2), name='EMA 12'))
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['EMA_long'], line=dict(color='red', width=2), name='EMA 26'))

    # Y-Axis Padding
    combined_series = _finite_numeric([data['Close'], indicators['EMA_short'], indicators['EMA_long']])
    yaxis_cfg = {}
    if not combined_series.empty:
        min_val, max_val = float(combined_series.min()), float(combined_series.max())
        padding = (max_val - min_val) * 0.15 if max_val != min_val else abs(max_val) * 0.05 or 1.0
        yaxis_cfg = dict(range=[min_val - padding, max_val + padding])

    fig.update_layout(
        title="Exponential Moving Averages (EMA)",
        yaxis_title="Price",
        height=400,
        template='plotly_dark',
        yaxis=yaxis_cfg,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def create_ichimoku_chart(data, indicators):
    """Create Ichimoku chart"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=data.index, y=data['Close'], line=dict(color='white', width=3), name='Close Price'))
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['ICHIMOKU_CONV'], line=dict(color='blue', width=1),
                             name='Conversion Line'))
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['ICHIMOKU_BASE'], line=dict(color='red', width=1),
                             name='Base Line'))
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['ICHIMOKU_SPANA'], line=dict(color='green', width=1),
                             name='Leading Span A', fill=None))
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['ICHIMOKU_SPANB'], line=dict(color='red', width=1),
                             name='Leading Span B', fill='tonexty', fillcolor='rgba(0, 255, 0, 0.1)'))

    # Y-Axis Padding
    combined_series = _finite_numeric([
        data['Close'],
        indicators['ICHIMOKU_CONV'],
        indicators['ICHIMOKU_BASE'],
        indicators['ICHIMOKU_SPANA'],
        indicators['ICHIMOKU_SPANB']
    ])
    yaxis_cfg = {}
    if not combined_series.empty:
        min_val, max_val = float(combined_series.min()), float(combined_series.max())
        padding = (max_val - min_val) * 0.15 if max_val != min_val else abs(max_val) * 0.05 or 1.0
        yaxis_cfg = dict(range=[min_val - padding, max_val + padding])

    fig.update_layout(
        title="Ichimoku Cloud",
        yaxis_title="Price",
        height=500,
        template='plotly_dark',
        yaxis=yaxis_cfg,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=100)
    )
    return fig


def create_choppiness_chart(indicators):
    """Create Choppiness Index chart with regime zones"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=indicators.index, y=indicators['CHOP'], line=dict(color='purple', width=2),
                             name='Choppiness Index'))
    fig.add_hline(y=61.8, line_dash="dash", line_color="red", annotation_text="Choppy Zone (61.8)")
    fig.add_hline(y=38.2, line_dash="dash", line_color="green", annotation_text="Trending Zone (38.2)")
    fig.add_hrect(y0=61.8, y1=100, fillcolor="red", opacity=0.1)
    fig.add_hrect(y0=0, y1=38.2, fillcolor="green", opacity=0.1)

    fig.update_layout(
        title="Choppiness Index (CHOP)",
        yaxis_title="CHOP",
        height=400,
        template='plotly_dark',
        yaxis=dict(range=[-15, 115]),
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def create_atr_chart(indicators):
    """Create Average True Range (ATR) chart"""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=indicators.index, y=indicators['ATR'], line=dict(color='orange', width=2), name='ATR (14)'))

    # Y-Axis Padding
    atr_series = _finite_numeric([indicators['ATR']])
    yaxis_cfg = {}
    if not atr_series.empty:
        min_val, max_val = float(atr_series.min()), float(atr_series.max())
        padding = (max_val - min_val) * 0.15 if max_val != min_val else abs(max_val) * 0.05 or 1.0
        yaxis_cfg = dict(range=[min_val - padding, max_val + padding])

    fig.update_layout(
        title="Average True Range (ATR)",
        yaxis_title="ATR",
        height=400,
        template='plotly_dark',
        yaxis=yaxis_cfg,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(b=80)
    )
    return fig


def calculate_rolling_correlation(price_data, base_symbol, compare_symbol, window=63):
    """
    Returns a pd.Series of rolling correlation between base_symbol and compare_symbol (window ~3 months).
    """
    returns = price_data[[base_symbol, compare_symbol]].pct_change().dropna()
    return returns[base_symbol].rolling(window).corr(returns[compare_symbol])

def create_rolling_correlation_chart(price_data, base_symbol, compare_symbol, window=63):
    rcorr = calculate_rolling_correlation(price_data, base_symbol, compare_symbol, window)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=rcorr.index, y=rcorr,
                             mode='lines', line=dict(color='orange'),
                             name=f"Rolling Corr ({window}d)"))
    fig.update_layout(
        title=f"Rolling {window}-Day Correlation: {base_symbol} vs {compare_symbol}",
        height=300,
        yaxis_title="Correlation",
        xaxis_title="Date",
        template='plotly_dark'
    )
    return fig

# trading_modular/analysis_controller.py

import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from dash import html
import dash_bootstrap_components as dbc
from datetime import datetime, timedelta

from divergence import detect_all_divergences
from candlestick_logic import identify_candlestick_patterns, generate_enhanced_pattern_table
from charts import create_rsi_chart
from data_fetchers import fetch_data, calculate_price_change
from data_processors import ensure_float_columns, calculate_all_indicators, get_fibonacci_table_row
from analysis_engine import (
    analyze_golden_death_cross, analyze_ema, analyze_ichimoku,
    analyze_bollinger_bands, analyze_rsi, analyze_macd,
    analyze_price_trend, analyze_aroon, analyze_mfi,
    analyze_stochastic, analyze_support_resistance,
    analyze_atr, analyze_choppiness, adaptive_scoring_with_chop
)



# Multi-timeframe analysis function
def multi_timeframe_analysis(symbol):
    """Run analysis across Daily, Weekly, and Monthly timeframes"""
    timeframes = {'Daily': '1mo', 'Weekly': '6mo', 'Monthly': '2y'}
    formatted = {}

    for label, period in timeframes.items():
        try:
            result = perform_analysis(symbol, period)

            # Now expecting 16 elements from perform_analysis()
            if result and isinstance(result, tuple) and len(result) >= 13 and result[2] is not None:
                _, _, summary_data, _, _, score, _, _, _, _, _, _, _ = result

                print(f"🧪 MTF [{label}] → Score: {score}, Summary length: {len(summary_data)}")

                if summary_data and isinstance(summary_data, list):
                    indicator_scores = {
                        row['Indicator']: row['Score']
                        for row in summary_data
                        if isinstance(row, dict) and row.get('Indicator') != 'TOTAL'
                    }
                    formatted[label] = {
                        'Score': score,
                        'Summary': indicator_scores
                    }

        except Exception as e:
            print(f"❌ MTF analysis error in {label}: {e}")
            continue

    return formatted



# Main analysis function
def perform_analysis(symbol, period):
    """Perform complete technical analysis and fetch summary data with enhanced error handling."""
    try:
        # Validate symbol format first
        if not symbol or not isinstance(symbol, str) or len(symbol.strip()) == 0:
            return create_analysis_error_response("Invalid Symbol", "Please enter a valid stock symbol.")

        symbol = symbol.upper().strip()

        # Check if symbol looks valid (allow ^ for index tickers)
        if len(symbol) > 10 or not symbol.replace('.', '').replace('-', '').replace('=', '').replace('^', '').isalnum():
            return create_analysis_error_response(
                "Invalid Symbol Format",
                f"'{symbol}' doesn't appear to be a valid stock symbol format."
            )

        ticker = yf.Ticker(symbol)
        now = datetime.now()

        # First, try to get basic info to validate the symbol exists
        try:
            company_info = ticker.info

            # Check if this is a valid stock by looking for key indicators
            if (not company_info or
                    len(company_info) < 5 or  # yfinance returns minimal dict for invalid symbols
                    company_info.get('regularMarketPrice') is None and
                    company_info.get('currentPrice') is None and
                    company_info.get('previousClose') is None):
                return create_analysis_error_response(
                    "Symbol Not Found",
                    f"Stock symbol '{symbol}' was not found. Please check the spelling and try again.",
                    suggestions=get_symbol_suggestions(symbol)
                )

        except Exception as info_error:
            return create_analysis_error_response(
                "Data Retrieval Error",
                f"Unable to retrieve information for '{symbol}'. The symbol may not exist or there may be a network issue.",
                technical_details=str(info_error)
            )

        company_name = (company_info.get('longName') or
                        company_info.get('shortName') or
                        f"{symbol} (Name not available)")

        # Fetch historical data with better error handling
        data = fetch_data(symbol, period)

        # Enhanced data validation
        if data is None or data.empty:
            return create_analysis_error_response(
                "No Historical Data",
                f"No historical price data available for '{symbol}' over the {period} period.",
                suggestions=["Try a different time period", "Verify the symbol is actively traded"]
            )

        if 'Close' not in data.columns:
            return create_analysis_error_response(
                "Incomplete Data",
                f"Price data for '{symbol}' is incomplete or corrupted.",
                technical_details="Missing 'Close' price column in data"
            )

        # Check for sufficient data points
        if len(data) < 10:
            return create_analysis_error_response(
                "Insufficient Data",
                f"Not enough historical data for '{symbol}' ({len(data)} days). Need at least 10 days for analysis.",
                suggestions=["Try a longer time period", "Check if this is a newly listed stock"]
            )

        # Fetch intraday data for the summary chart
        try:
            intraday_data = ticker.history(period='1d', interval='5m')
            if intraday_data.empty:
                # Fallback to daily data if intraday fails
                intraday_data = data.tail(1)
        except Exception:
            intraday_data = data.tail(1)

        current_price, change_percent, market_open = calculate_price_change(data)
        data = ensure_float_columns(data)

        # Validate processed data
        if data.empty or 'Close' not in data.columns or 'Volume' not in data.columns:
            return create_analysis_error_response(
                "Data Processing Error",
                f"Unable to process price data for '{symbol}'. The data may be corrupted or incomplete.",
                technical_details="Missing required price or volume data after processing"
            )

        # Calculate indicators with error handling
        try:
            indicators = calculate_all_indicators(data)
            if indicators.empty:
                return create_analysis_error_response(
                    "Indicator Calculation Error",
                    f"Unable to calculate technical indicators for '{symbol}'.",
                    suggestions=["Try a longer time period for more data points"]
                )
        except Exception as indicator_error:
            return create_analysis_error_response(
                "Technical Analysis Error",
                f"Error calculating technical indicators for '{symbol}'.",
                technical_details=str(indicator_error)
            )

        # Static Balanced Weights
        weights_dict = {
            'Golden/Death Cross': 0.052,
            'EMA': 0.190,
            'Ichimoku': 0.147,
            'MACD': 0.113,
            'Support/Resistance': 0.103,
            'Bollinger Bands': 0.079,
            'RSI': 0.061,
            'Price Trend': 0.052,
            'Choppiness Index': 0.065,
            'Aroon': 0.035,
            'MFI': 0.017,
            'Stochastic': 0.017,
            'ATR': 0.045,
            'RSI Divergence': 0.036
        }

        # Indicator Score Calculation with error handling
        try:
            golden_death_score, gd_explain = analyze_golden_death_cross(data)
            ema_score, ema_explain = analyze_ema(indicators, data)
            ichimoku_score, ichimoku_explain = analyze_ichimoku(indicators, data)
            bollinger_score, bollinger_explain = analyze_bollinger_bands(data, indicators)
            rsi_score, rsi_explain = analyze_rsi(indicators, data)
            macd_score, macd_explain = analyze_macd(indicators)
            price_trend_score, price_explain = analyze_price_trend(data)
            aroon_score, aroon_explain = analyze_aroon(indicators)
            mfi_score, mfi_explain = analyze_mfi(indicators)
            stoch_score, stoch_explain = analyze_stochastic(indicators)
            support_res_score, supres_val, supres_explain = analyze_support_resistance(data)
            atr_score, atr_explain = analyze_atr(indicators)
            chop_score, chop_explain = analyze_choppiness(indicators)
        except Exception as analysis_error:
            return create_analysis_error_response(
                "Analysis Calculation Error",
                f"Error during technical analysis calculations for '{symbol}'.",
                technical_details=str(analysis_error)
            )

        # Divergence Detection with error handling
        try:
            divergence_data = pd.DataFrame(index=data.index)
            divergence_data['Close'] = data['Close']
            divergence_data['RSI_14'] = indicators['RSI_14']
            divergence_data = divergence_data.dropna()

            all_divergences = detect_all_divergences(divergence_data, lookback=0, order=5)

            # Update scoring and explanation based on the most recent divergence
            div_score = 0
            div_explain = f"No RSI divergence detected in the last {len(data)} bars."
            if all_divergences:
                latest_divergence = all_divergences[-1]
                div_explain = f"{len(all_divergences)} divergences found. Latest is {latest_divergence['divergence_type']}."
                if latest_divergence['divergence_type'] == 'Bullish':
                    div_score = 1
                elif latest_divergence['divergence_type'] == 'Bearish':
                    div_score = -1
        except Exception:
            div_score = 0
            div_explain = "Divergence analysis unavailable."
            all_divergences = []

        # Aggregated Scoring
        indicator_names = [
            "Golden/Death Cross", "EMA", "Ichimoku", "Bollinger Bands",
            "RSI", "MACD", "Price Trend", "Aroon", "MFI", "Stochastic",
            "Support/Resistance", "ATR", "RSI Divergence", "Choppiness Index"
        ]

        scores = [
            golden_death_score, ema_score, ichimoku_score, bollinger_score,
            rsi_score, macd_score, price_trend_score, aroon_score,
            mfi_score, stoch_score, support_res_score, atr_score, div_score, chop_score
        ]

        weights_dict = adaptive_scoring_with_chop(indicators, scores, weights_dict)
        weights = [weights_dict[k] for k in indicator_names]
        contributions = [round(s * w, 2) for s, w in zip(scores, weights)]
        total_score = round(sum(contributions), 2)

        # Group-Based Amplification Strategy
        try:
            bull_flags = sum([
                indicators['EMA_short'].iloc[-1] > indicators['EMA_long'].iloc[-1] and
                indicators['EMA_short'].iloc[-1] - indicators['EMA_short'].iloc[-8] > 0,
                indicators['MACD'].iloc[-1] > indicators['MACDs'].iloc[-1],
                data['Close'].iloc[-1] > max(indicators['ICHIMOKU_SPANA'].iloc[-1],
                                             indicators['ICHIMOKU_SPANB'].iloc[-1]),
                indicators['AROONU_25'].iloc[-1] > 70 and indicators['AROOND_25'].iloc[-1] < 30
            ])

            bear_flags = sum([
                indicators['EMA_short'].iloc[-1] < indicators['EMA_long'].iloc[-1] and
                indicators['EMA_short'].iloc[-1] - indicators['EMA_short'].iloc[-8] < 0,
                indicators['MACD'].iloc[-1] < indicators['MACDs'].iloc[-1],
                data['Close'].iloc[-1] < min(indicators['ICHIMOKU_SPANA'].iloc[-1],
                                             indicators['ICHIMOKU_SPANB'].iloc[-1]),
                indicators['AROONU_25'].iloc[-1] < 30 and indicators['AROOND_25'].iloc[-1] > 70
            ])

            if bull_flags >= 3:
                total_score = min(10.0, round(total_score * 1.15, 2))
            elif bear_flags >= 3:
                total_score = max(0.0, round(total_score * 0.85, 2))
        except Exception:
            pass  # Skip amplification if there's an error

        # Summary Table Creation
        summary_data = []
        for i, name in enumerate(indicator_names):
            summary_data.append({
                'Indicator': name,
                'Score': scores[i],
                'Weight (%)': int(weights[i] * 100),
                'Contribution': contributions[i]
            })
        summary_data.append({
            'Indicator': 'TOTAL',
            'Score': '',
            'Weight (%)': 100,
            'Contribution': total_score
        })

        # Explanation Texts
        explanations_data = [
            {'Indicator': 'Golden/Death Cross', 'Explanation': gd_explain},
            {'Indicator': 'EMA', 'Explanation': ema_explain},
            {'Indicator': 'Ichimoku', 'Explanation': ichimoku_explain},
            {'Indicator': 'Bollinger Bands', 'Explanation': bollinger_explain},
            {'Indicator': 'RSI', 'Explanation': rsi_explain},
            {'Indicator': 'MACD', 'Explanation': macd_explain},
            {'Indicator': 'Price Trend', 'Explanation': price_explain},
            {'Indicator': 'Aroon', 'Explanation': aroon_explain},
            {'Indicator': 'MFI', 'Explanation': mfi_explain},
            {'Indicator': 'Stochastic', 'Explanation': stoch_explain},
            {'Indicator': 'Support/Resistance', 'Explanation': supres_explain},
            {'Indicator': 'ATR', 'Explanation': atr_explain},
            {'Indicator': 'RSI Divergence', 'Explanation': div_explain},
            {'Indicator': 'Choppiness Index', 'Explanation': chop_explain}
        ]

        # Add Fibonacci row
        try:
            fib_levels = get_fibonacci_table_row(data)
            explanations_data.append({
                'Indicator': 'Fibonacci Levels',
                'Explanation': ' | '.join([f"{k}: {v}" for k, v in fib_levels.items()])
            })
        except Exception:
            explanations_data.append({
                'Indicator': 'Fibonacci Levels',
                'Explanation': 'Fibonacci analysis unavailable'
            })

        # Candlestick Analysis with error handling
        try:
            candlestick_patterns = identify_candlestick_patterns(data)
            candlestick_data = generate_enhanced_pattern_table(candlestick_patterns, data)
            print(
                f"✅ Candlestick detection: {len(candlestick_patterns)} patterns detected → {len(candlestick_data)} validated entries.")
        except Exception as candlestick_error:
            print(f"⚠️ Candlestick analysis failed: {candlestick_error}")
            candlestick_data = []

        # Create RSI chart with real divergence data
        try:
            rsi_fig = create_rsi_chart(indicators, all_divergences)
        except Exception as rsi_error:
            print(f"⚠️ RSI chart creation failed: {rsi_error}")
            # Create a basic empty figure
            rsi_fig = go.Figure()
            rsi_fig.update_layout(title="RSI Chart Unavailable", template='plotly_dark')

        return (data, indicators, summary_data, explanations_data, company_name,
                total_score, candlestick_data, rsi_fig, current_price, change_percent,
                market_open, company_info, intraday_data)

    except Exception as e:
        print(f"❌ Critical error in perform_analysis for {symbol}: {e}")
        return create_analysis_error_response(
            "Critical Analysis Error",
            f"A critical error occurred while analyzing '{symbol}'. Please try again or contact support if the issue persists.",
            technical_details=str(e)
        )



def create_analysis_error_response(error_title, error_message, suggestions=None, technical_details=None):
    """Create a structured error response for analysis failures"""

    # Create enhanced error message with styling
    error_content = html.Div([
        # Error icon and title
        html.Div([
            html.I(className="fas fa-exclamation-triangle",
                   style={'fontSize': '3rem', 'color': '#FF6B6B', 'marginBottom': '20px'}),
            html.H2(error_title,
                    style={'color': '#FF6B6B', 'marginBottom': '15px', 'fontWeight': 'bold'})
        ], style={'textAlign': 'center'}),

        # Main error message
        html.Div([
            html.P(error_message,
                   style={'fontSize': '1.2rem', 'color': '#FFFFFF', 'marginBottom': '20px', 'textAlign': 'center'})
        ]),

        # Suggestions if provided
        html.Div([
            html.H4("💡 Suggestions:", style={'color': '#00FF88', 'marginBottom': '10px'}),
            html.Ul([
                html.Li(suggestion, style={'color': '#CCCCCC', 'marginBottom': '5px'})
                for suggestion in (suggestions or [])
            ])
        ], style={'marginTop': '20px'}) if suggestions else html.Div(),

        # Action buttons
        html.Div([
            dbc.Button("📝 Try Different Symbol", color="primary", className="me-2",
                       id="btn-try-again", style={'marginTop': '20px'}),
            dbc.Button("📚 Symbol Lookup Help", color="secondary",
                       id="btn-symbol-help", style={'marginTop': '20px'})
        ], style={'textAlign': 'center', 'marginTop': '30px'})

    ], style={
        'padding': '40px',
        'backgroundColor': '#1e2126',
        'border': '2px solid #FF6B6B',
        'borderRadius': '15px',
        'margin': '20px',
        'boxShadow': '0 8px 25px rgba(255,107,107,0.3)'
    })

    # Return the error response in the expected format (15 elements with error content as last)
    return [None] * 12 + [error_content]



def get_symbol_suggestions(invalid_symbol):
    """Get suggestions for potentially misspelled symbols"""
    suggestions = []

    # Common ticker patterns and suggestions
    common_mappings = {
        'APPL': 'AAPL',  # Apple
        'MSFT': 'MSFT',  # Microsoft (correct)
        'GOOGL': 'GOOGL',  # Google (correct)
        'GOGL': 'GOOGL',  # Common misspelling
        'TSLA': 'TSLA',  # Tesla (correct)
        'TESLA': 'TSLA',  # Full name
        'AMZN': 'AMZN',  # Amazon (correct)
        'AMAZON': 'AMZN',  # Full name
        'NFLX': 'NFLX',  # Netflix (correct)
        'NETFLIX': 'NFLX',  # Full name
        'META': 'META',  # Meta (correct)
        'FB': 'META',  # Old Facebook ticker
        'FACEBOOK': 'META'  # Full name
    }

    # Check for close matches
    invalid_upper = invalid_symbol.upper()
    for wrong, correct in common_mappings.items():
        if wrong == invalid_upper:
            suggestions.append(f"Did you mean '{correct}'?")
            break

    # General suggestions
    if not suggestions:
        suggestions.extend([
            "Check the spelling of the stock symbol",
            "Try searching for the company name online to find the correct ticker",
            "Make sure the stock is traded on major exchanges (NYSE, NASDAQ, etc.)",
            "For international stocks, you may need to add exchange suffix (e.g., '.L' for London)",
            "Verify the company is still publicly traded"
        ])

    return suggestions
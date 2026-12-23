# trading_modular/analysis_callbacks.py

import dash
from dash import html, Input, Output, State
import dash_bootstrap_components as dbc
import logging
import pandas as pd
import csv
import os
import threading
import time
from datetime import datetime, timezone
import math
import re
import json
from ai_engine import DIVIDEND_YIELD_MIN_PCT, INSIDER_MIN_SHARES

import db
from data_fetchers import fetch_financial_data, normalize_dividend_yield_pct
from correlation_analysis import (
    fetch_correlation_assets,
    calculate_correlation_matrix,
    get_macro_risk_gauge_enhanced,
    generate_correlation_insights,
)
from analysis_controller import perform_analysis, multi_timeframe_analysis
from uk_stock_utils import is_uk_stock, convert_uk_price
import ai_engine

logger = logging.getLogger(__name__)

# Thread-safe TTL cache for AI insights to prevent redundant OpenAI & yfinance calls on tab switch
_AI_CACHE_TTL_SECONDS = 900  # 15 minutes
_AI_CACHE_MAX_SIZE = 128
_ai_insights_cache = {}
_ai_cache_lock = threading.Lock()


_TIMING_LOG_PATH = os.path.join("logs", "timing.csv")
_timing_lock = threading.Lock()


def _log_timing(symbol, stage, duration_ms):
    """Append per-stage latency measurement to logs/timing.csv."""
    try:
        os.makedirs("logs", exist_ok=True)
        with _timing_lock:
            write_header = not os.path.exists(_TIMING_LOG_PATH)
            with open(_TIMING_LOG_PATH, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if write_header:
                    writer.writerow(["timestamp_utc", "symbol", "stage", "duration_ms"])
                writer.writerow([datetime.now(timezone.utc).isoformat(), symbol, stage, round(duration_ms, 2)])
    except Exception:
        pass


def _get_cached_ai_insights(cache_key):
    with _ai_cache_lock:
        entry = _ai_insights_cache.get(cache_key)
        if not entry:
            return None
        ts, bullets = entry
        if time.time() - ts > _AI_CACHE_TTL_SECONDS:
            _ai_insights_cache.pop(cache_key, None)
            return None
        return bullets


def _set_cached_ai_insights(cache_key, bullets):
    with _ai_cache_lock:
        if len(_ai_insights_cache) >= _AI_CACHE_MAX_SIZE:
            oldest_key = min(_ai_insights_cache, key=lambda k: _ai_insights_cache[k][0])
            _ai_insights_cache.pop(oldest_key, None)
        _ai_insights_cache[cache_key] = (time.time(), bullets)


def build_macro_risk_details(gauge_breakdown):
    """Builds the Risk Decomposition markdown using the real breakdown keys."""
    if not gauge_breakdown:
        return "**No risk decomposition available due to missing data.**"

    def fmt(key, suffix="", decimals=1, scale=1):
        val = gauge_breakdown.get(key)
        if isinstance(val, (int, float)) and val == val:  # excludes NaN
            return f"{val * scale:.{decimals}f}{suffix}"
        return "N/A"

    text = (
        "**Risk Decomposition (selected period):**\n"
        f"- Market Risk (R²): {fmt('Market_Beta_%', '%')}\n"
        f"- Idiosyncratic: {fmt('Idiosyncratic_%', '%')}\n"
        f"- Safe Haven score: {fmt('Safe_Haven_%', '', 0)}/50\n"
        f"- Beta: {fmt('Rolling_Beta', '', 2)}, "
        f"Volatility: {fmt('Volatility', '%', 1, 100)}"
    )

    beta_r2 = gauge_breakdown.get('Beta_R2')
    if isinstance(beta_r2, (int, float)) and beta_r2 == beta_r2 and beta_r2 < 0.15:
        text += "\n\n*Low market link (R² < 0.15): beta is not statistically reliable and may change sign between periods.*"

    return text


def register_analysis_callbacks(app):

    @app.callback(
        Output('analysis-data-store', 'data'),
        Output('company-info', 'children'),
        Output('main-tabs', 'active_tab'),
        Input('analyze-button', 'n_clicks'),
        State('stock-symbol', 'value'),
        State('period-dropdown', 'value'),
        prevent_initial_call=True
    )
    def handle_analysis_trigger(n_clicks, symbol, period):
        if not n_clicks or not symbol:
            raise dash.exceptions.PreventUpdate

        print(f"--- Running analysis for {symbol} ({period}) ---")

        is_uk = is_uk_stock(symbol)
        print(f"🌍 Stock type detected: {'UK 🇬🇧' if is_uk else 'US 🇺🇸'} for {symbol}")

        _t_total0 = time.perf_counter()
        result = perform_analysis(symbol.upper(), period)
        _log_timing(symbol.upper(), "analysis_core", (time.perf_counter() - _t_total0) * 1000)

        if len(result) >= 13 and result[0] is None and hasattr(result[-1], '_namespace'):
            error_content = result[-1]
            return {}, error_content, "summary-tab"

        if isinstance(result[-1], str) and "error" in result[-1].lower():
            error_message = result[-1]
            error_alert = dbc.Alert([
                html.I(className="fas fa-exclamation-triangle me-2"),
                error_message
            ], color="danger", style={'margin': '20px'})
            return {}, error_alert, "summary-tab"

        if len(result) == 13 and result is not None:
            (data, indicators, summary_data, explanations_data, company_name,
             total_score, candlestick_data, rsi_fig, current_price, change_percent,
             market_open, company_info_dict, intraday_data) = result

            if is_uk and company_info_dict:
                print(f"Processing UK stock data for {symbol}")
                if current_price and current_price > 50 and not company_info_dict.get('_prices_in_gbp'):  # Likely in pence
                    uk_current_price = convert_uk_price(current_price)
                    print(f"Converted price {current_price} pence -> {uk_current_price}")
                    price_fields = ['currentPrice', 'previousClose', 'dayHigh', 'dayLow',
                                     'fiftyTwoWeekHigh', 'fiftyTwoWeekLow']
                    for field in price_fields:
                        if field in company_info_dict and company_info_dict[field] is not None:
                            if company_info_dict[field] > 50:
                                company_info_dict[field] = convert_uk_price(company_info_dict[field])
                    company_info_dict['_prices_in_gbp'] = True
                    current_price = uk_current_price
                    formatted_price = f"£{current_price:.4f}"
                else:
                    formatted_price = f"£{current_price:.4f}" if current_price is not None else "N/A"
                    print(f"Price already in pounds: {formatted_price}")
            else:
                formatted_price = f"${current_price:.2f}" if current_price is not None else "N/A"

            try:
                financial_data = fetch_financial_data(symbol.upper(), period="annual")
                print(f"Financial data fetched: {len(financial_data.get('years', []))} years")
            except Exception as e:
                print(f"Could not fetch financial data: {e}")
                financial_data = {}

            mtfa_data = multi_timeframe_analysis(symbol.upper())

            correlation_assets = ["SPY", "^VIX", "GC=F", "JPY=X", "JNK", "IEF"]
            correlation_price_data = fetch_correlation_assets(symbol.upper(), period, correlation_assets)

            if not correlation_price_data.empty:
                correlation_matrix = calculate_correlation_matrix(correlation_price_data)
                gauge_val, gauge_color, gauge_text, gauge_breakdown = get_macro_risk_gauge_enhanced(
                    correlation_price_data, symbol.upper()
                )
                correlation_insights = generate_correlation_insights(
                    correlation_matrix,
                    symbol.upper(),
                    gauge_breakdown=gauge_breakdown,
                    overall_score=gauge_val
                )
                macro_risk_details = build_macro_risk_details(gauge_breakdown)
            
            else:
                correlation_matrix = pd.DataFrame()
                correlation_insights = {}
                gauge_val, gauge_color, gauge_text, gauge_breakdown = 50, 'grey', 'Data N/A', {}
                macro_risk_details = "**No risk decomposition available due to missing data.**"

            store_data = {
                'is_uk_stock': is_uk,
                'symbol': symbol.upper(),
                'period': period,
                'company_name': company_name,
                'total_score': total_score,
                'current_price': current_price,
                'change_percent': change_percent,
                'market_open': market_open,
                'company_info_dict': company_info_dict,
                'summary_data': summary_data,
                'explanations_data': explanations_data,
                'candlestick_data': candlestick_data,
                'mtfa_data': mtfa_data,
                'financial_data': financial_data,
                'data_df': data.to_dict('records'),
                'data_df_index': data.index.strftime('%Y-%m-%d %H:%M:%S').tolist(),
                'indicators_df': indicators.to_dict('records'),
                'indicators_df_index': indicators.index.strftime('%Y-%m-%d %H:%M:%S').tolist(),
                'intraday_data_df': intraday_data.to_dict('records'),
                'intraday_data_df_index': intraday_data.index.strftime('%Y-%m-%d %H:%M:%S').tolist(),
                'rsi_fig_json': rsi_fig.to_json(),
                'correlation_price_data_json': correlation_price_data.to_json(orient='split'),
                'correlation_matrix_json': correlation_matrix.to_json(orient='split'),
                'correlation_insights': correlation_insights,
                'gauge_val': gauge_val,
                'gauge_color': gauge_color,
                'gauge_text': gauge_text,
                'gauge_breakdown': gauge_breakdown,
                'macro_risk_details': macro_risk_details,
            }

            if total_score >= 8:
                recommendation, recommendation_color = "Strong Buy", "#00FF88"
            elif total_score >= 6:
                recommendation, recommendation_color = "Buy", "#88FF88"
            elif total_score >= 4.5:
                recommendation, recommendation_color = "Hold / Neutral", "#FFAA00"
            elif total_score >= 2.5:
                recommendation, recommendation_color = "Sell", "#FF8888"
            else:
                recommendation, recommendation_color = "Strong Sell", "#FF4444"

            change_color = "#00FF88" if change_percent >= 0 else "#FF4444"
            change_symbol = "+" if change_percent >= 0 else ""
            flag_emoji = "🇬🇧 " if is_uk else "🇺🇸 "

            if is_uk:
                price_display_element = html.P([
                    f"{symbol.upper()} | Current Price: {formatted_price} ",
                    html.Span(f"({change_symbol}{change_percent:.2f}%)",
                              style={'color': change_color, 'fontWeight': 'bold'})
                ], style={'color': '#FFFFFF', 'fontSize': '16px', 'fontWeight': 'bold', 'marginTop': '5px'})
            else:
                price_display_element = html.P([
                    f"{symbol.upper()} | Current Price: {formatted_price} ",
                    html.Span(f"({change_symbol}{change_percent:.2f}%)",
                              style={'color': change_color, 'fontWeight': 'bold'})
                ], style={'color': '#FFFFFF', 'fontSize': '16px', 'fontWeight': 'bold', 'marginTop': '5px'})

            company_info_header = dbc.Card(
                dbc.CardBody(
                    dbc.Row([
                        dbc.Col([
                            html.H3(f"{flag_emoji}{company_name}",
                                    className="mb-0",
                                    style={'color': '#00FF88', 'fontWeight': 'bold', 'fontSize': '26px'}),
                            price_display_element
                        ], width=6),
                        dbc.Col([
                            html.H3(f"Final Score: {total_score}/10",
                                    className="text-end mb-0",
                                    style={'color': recommendation_color}),
                            html.P(recommendation, className="text-end",
                                   style={'color': recommendation_color, 'fontWeight': 'bold'})
                        ], width=6)
                    ])
                ), style={'backgroundColor': '#1e2126'}
            )

            try:
                company_info = store_data.get('company_info_dict') or {}
                latest_price = current_price
                stock_id = db.upsert_stock(
                    symbol=symbol.upper(),
                    name=store_data.get('company_name'),
                    exchange=company_info.get('exchange'),
                    sector=company_info.get('sector'),
                    industry=company_info.get('industry'),
                    market_cap=company_info.get('marketCap'),
                    shares_outstanding=company_info.get('sharesOutstanding'),
                    latest_price=latest_price,
                    latest_price_ts=datetime.now(timezone.utc).isoformat(),
                    raw_info=company_info,
                    fifty_two_week_high=company_info.get('fiftyTwoWeekHigh'),
                    fifty_two_week_low=company_info.get('fiftyTwoWeekLow'),
                    pe_ratio=company_info.get('trailingPE'),
                    forward_pe=company_info.get('forwardPE'),
                    avg_volume=company_info.get('averageVolume'),
                    beta=company_info.get('beta'),
                    dividend_yield=company_info.get('dividendYield'),
                )

                if store_data.get('data_df') and store_data.get('data_df_index'):
                    df_prices = pd.DataFrame(store_data['data_df'])
                    df_prices.index = pd.to_datetime(store_data['data_df_index'])
                    price_rows = []
                    for idx, row in df_prices.iterrows():
                        adj_close_val = row.get('Adj Close', row.get('Close'))
                        price_entry = {
                            'dt': idx.isoformat(),
                            'open': row.get('Open'),
                            'high': row.get('High'),
                            'low': row.get('Low'),
                            'close': row.get('Close'),
                            'adj_close': adj_close_val,
                            'volume': row.get('Volume'),
                        }
                        if is_uk:
                            price_entry.update({
                                'open_converted': convert_uk_price(row.get('Open')) if row.get('Open') else None,
                                'high_converted': convert_uk_price(row.get('High')) if row.get('High') else None,
                                'low_converted': convert_uk_price(row.get('Low')) if row.get('Low') else None,
                                'close_converted': convert_uk_price(row.get('Close')) if row.get('Close') else None,
                            })
                        price_rows.append(price_entry)
                    db.bulk_insert_price_series(stock_id, price_rows)

                if store_data.get('indicators_df') and store_data.get('indicators_df_index'):
                    df_ind = pd.DataFrame(store_data['indicators_df'])
                    df_ind.index = pd.to_datetime(store_data['indicators_df_index'])
                    indicator_rows = []
                    for idx, row in df_ind.iterrows():
                        r = {
                            'dt': idx.isoformat(),
                            'rsi_14': row.get('RSI_14') if row.get('RSI_14') is not None else (row.get('RSI14') or row.get('rsi14')),
                            'macd': row.get('MACD') if row.get('MACD') is not None else row.get('macd'),
                            'macd_signal': row.get('MACDs') if row.get('MACDs') is not None else row.get('macdsignal'),
                            'ema_short': row.get('EMA_short') if row.get('EMA_short') is not None else (row.get('EMAshort') or row.get('emashort')),
                            'ema_long': row.get('EMA_long') if row.get('EMA_long') is not None else (row.get('EMAlong') or row.get('emalong')),
                            'atr': row.get('ATR') if row.get('ATR') is not None else row.get('atr'),
                            'mfi': row.get('MFI') if row.get('MFI') is not None else row.get('mfi'),
                            'bollinger_upper': row.get('BBU') if row.get('BBU') is not None else row.get('bollingerupper'),
                            'bollinger_lower': row.get('BBL') if row.get('BBL') is not None else row.get('bollingerlower'),
                        }
                        indicator_rows.append(r)
                    db.bulk_insert_indicators(stock_id, indicator_rows)

                rsi_fig_serialized = None
                if store_data.get('rsi_fig_json') is not None:
                    rsi_fig_serialized = store_data['rsi_fig_json']

                intraday_serialized = None
                if store_data.get('intraday_data_df') is not None:
                    try:
                        intraday_serialized = json.dumps(store_data['intraday_data_df'])
                    except Exception:
                        pass

                analysis_id = db.insert_analysis_result(
                    stock_id=stock_id,
                    run_ts=datetime.now(timezone.utc).isoformat(),
                    score=store_data.get('total_score'),
                    summary=store_data.get('summary_data'),
                    explanations=store_data.get('explanations_data'),
                    candlestick=store_data.get('candlestick_data'),
                    rsi_fig=json.loads(rsi_fig_serialized) if rsi_fig_serialized else None,
                    intraday=json.loads(intraday_serialized) if intraday_serialized else None,
                )
                print(f"Saved analysis for {symbol} (analysis_id={analysis_id}) - UK Stock: {is_uk}")
            except Exception as e:
                print(f"DB save failed for {symbol}: {e}")

            return store_data, company_info_header, "summary-tab"

        else:
            error_message = "❌ Analysis failed - please try again"
            error_alert = dbc.Alert([
                html.I(className="fas fa-exclamation-triangle me-2"),
                error_message
            ], color="danger", style={'margin': '20px'})
            return {}, error_alert, "summary-tab"




    @app.callback(
        Output("ai-insights-content", "children"),
        Input("ai-insights-trigger", "n_intervals"),
        State("analysis-data-store", "data"),
        prevent_initial_call=True
    )
    def update_ai_insights(n_intervals, stored_data):
        if not n_intervals:
            raise dash.exceptions.PreventUpdate
        if not stored_data or not isinstance(stored_data, dict):
            raise dash.exceptions.PreventUpdate

        symbol = stored_data.get("symbol")
        if not symbol:
            return html.Div("No symbol present in analysis data.",
                            style={'color': '#CCCCCC', 'padding': '10px'})

        cache_key = (symbol.upper(), stored_data.get("period", ""))
        cached_bullets = _get_cached_ai_insights(cache_key)
        if cached_bullets is not None:
            return html.Ul(
                [html.Li(b, style={'marginBottom': '6px'}) for b in cached_bullets],
                style={'color': '#FFFFFF', 'paddingLeft': '18px'}
            )

        _t_ai0 = time.perf_counter()
        try:
            facts = _compute_technical_facts(stored_data, symbol)
            bullets = ai_engine.generate_stock_insights(symbol, facts)
            if not isinstance(bullets, list):
                bullets = [str(bullets)]
            if bullets and not bullets[0].startswith("AI insight unavailable"):
                _set_cached_ai_insights(cache_key, bullets)
        except Exception as e:
            logger.error("AI insights callback failed for %s: %s", symbol, e)
            return dbc.Alert("AI insights are temporarily unavailable. Please try again later.", color="warning")
        finally:
            _log_timing(symbol.upper(), "ai_insights", (time.perf_counter() - _t_ai0) * 1000)

        return html.Ul(
            [html.Li(b, style={'marginBottom': '6px'}) for b in bullets],
            style={'color': '#FFFFFF', 'paddingLeft': '18px'}
        )

    def _compute_technical_facts(stored_data, symbol):
        return build_technical_facts(stored_data, symbol, include_live_lookups=True)


_CORP_STOPWORDS = {
    "inc", "incorporated", "corp", "corporation", "company", "co",
    "ltd", "limited", "plc", "holdings", "holding", "group", "the",
    "and", "sa", "nv", "ag", "se", "llc", "lp", "international", "global",
}


def filter_stock_headlines(all_headlines, symbol, company_name=None, max_items=3):
    """Return only headlines that explicitly mention the ticker symbol or company name."""
    if not all_headlines or not symbol:
        return []
    sym_upper = symbol.upper().strip()
    sym_base = sym_upper.split(".")[0]
    sym_pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(sym_base)}(?![A-Za-z0-9])")

    name_tokens = []
    if company_name:
        cleaned = re.sub(r"[^\w\s]", " ", str(company_name))
        for tok in cleaned.split():
            if len(tok) >= 4 and tok.lower() not in _CORP_STOPWORDS:
                name_tokens.append(tok.lower())
    name_pats = [re.compile(rf"\b{re.escape(tok)}\b", re.IGNORECASE) for tok in dict.fromkeys(name_tokens)]

    matched = []
    for h in all_headlines:
        title = (h.get("title") or "").strip() if isinstance(h, dict) else str(h).strip()
        if not title:
            continue
        is_ticker_match = bool(sym_pat.search(title.upper())) if len(sym_base) >= 2 else False
        is_name_match = any(p.search(title) for p in name_pats)
        if is_ticker_match or is_name_match:
            matched.append(title)
            if len(matched) >= max_items:
                break
    return matched


def build_technical_facts(stored_data, symbol, include_live_lookups=True):
    """Build verified technical and contextual facts dict used by ai_engine."""
    facts = {}
    is_uk = is_uk_stock(symbol)
    raw_info = stored_data.get('company_info_dict') or {}
    raw_currency = (raw_info.get('currency') or '').strip()
    is_pence_feed = is_uk and raw_currency in ('GBp', 'GBX')
    already_gbp = bool(raw_info.get('_prices_in_gbp'))

    def _uk_info_to_gbp(val):
        if val is None or not is_uk or already_gbp:
            return val
        fval = float(val)
        if is_pence_feed or fval > 50:
            return convert_uk_price(fval)
        return fval

    def _uk_series_to_gbp(val, ref_price_gbp):
        if val is None or not is_uk:
            return val
        fval = float(val)
        if ref_price_gbp and ref_price_gbp > 0:
            # Guard against double-converting already-pound series or missing a >100GBP pence series
            if fval / ref_price_gbp > 20:
                return convert_uk_price(fval)
            return fval
        if is_pence_feed or fval > 50:
            return convert_uk_price(fval)
        return fval

    def _is_pos_finite(val):
        if val is None or isinstance(val, bool):
            return False
        try:
            fv = float(val)
            return math.isfinite(fv) and fv > 0
        except (TypeError, ValueError):
            return False

    try:
        info = raw_info
        current_price = _uk_info_to_gbp(stored_data.get('current_price'))
        if not _is_pos_finite(current_price):
            fallback_info_px = (
                info.get('currentPrice')
                or info.get('regularMarketPrice')
                or info.get('previousClose')
            )
            current_price = _uk_info_to_gbp(fallback_info_px)
        week52high = _uk_info_to_gbp(info.get('fiftyTwoWeekHigh'))
        week52low = _uk_info_to_gbp(info.get('fiftyTwoWeekLow'))

        df = pd.DataFrame(stored_data.get('data_df', []))
        idx = pd.to_datetime(stored_data.get('data_df_index', []))
        if not df.empty and len(idx) == len(df):
            df.index = idx
            close = df['Close'].dropna()
            volume = df['Volume'].dropna() if 'Volume' in df else None

            if not _is_pos_finite(current_price) and not close.empty:
                current_price = _uk_series_to_gbp(float(close.iloc[-1]), None)

            if len(close) >= 200:
                ma200_raw = float(close.rolling(200).mean().iloc[-1])
                latest_close_raw = float(close.iloc[-1])
                ma200_gbp = _uk_series_to_gbp(ma200_raw, current_price)
                facts['ma_200'] = round(float(ma200_gbp), 2)
                facts['price_vs_200ma'] = 'above' if latest_close_raw > ma200_raw else 'below'

            diffs = close.diff().dropna()
            streak, direction = 0, None
            for d in diffs.iloc[::-1]:
                if d == 0:
                    break
                cur_dir = 'up' if d > 0 else 'down'
                if direction is None:
                    direction, streak = cur_dir, 1
                elif cur_dir == direction:
                    streak += 1
                else:
                    break
            if streak >= 3:
                facts['streak_days'] = streak
                facts['streak_direction'] = direction

            if volume is not None and len(volume) >= 20:
                avg_vol_20 = volume.iloc[-21:-1].mean()
                latest_vol = volume.iloc[-1]
                if avg_vol_20 > 0:
                    vol_change_pct = round((latest_vol - avg_vol_20) / avg_vol_20 * 100, 1)
                    if abs(vol_change_pct) >= 50:
                        facts['daily_trading_volume_change_pct'] = vol_change_pct

            if len(close) >= 40:
                rets = close.pct_change().dropna()
                recent_vol = rets.iloc[-10:].std()
                prior_vol = rets.iloc[-30:-10].std()
                if prior_vol and prior_vol > 0:
                    vol_shift_pct = round((recent_vol - prior_vol) / prior_vol * 100, 1)
                    if abs(vol_shift_pct) >= 40:
                        facts['short_term_price_volatility_change_pct'] = vol_shift_pct

        # --- FIX 2: cap/contextualize extreme 52-week-low percentages ---
        if _is_pos_finite(week52high):
            facts['week_52_high_price'] = round(float(week52high), 2)
            if _is_pos_finite(current_price):
                facts['pct_from_52w_high'] = round((float(current_price) - float(week52high)) / float(week52high) * 100, 2)

        if _is_pos_finite(week52low):
            facts['week_52_low_price'] = round(float(week52low), 2)
            if _is_pos_finite(current_price):
                pct_from_low = round((float(current_price) - float(week52low)) / float(week52low) * 100, 2)
                if pct_from_low > 150:
                    # Extremely depressed low (e.g. post-crash rebound) — report as
                    # a qualitative "strong rebound" flag with actual prices instead
                    # of a raw, misleading percentage.
                    facts['rebound_from_depressed_low'] = True
                    facts['pct_from_52w_low'] = pct_from_low  # kept for internal reference only
                else:
                    facts['pct_from_52w_low'] = pct_from_low

        facts['sector'] = info.get('sector')
        facts['industry'] = info.get('industry')
        if is_uk:
            facts['currency'] = 'GBP'
            facts['price_unit'] = 'GBP (£)'
        else:
            facts['currency'] = raw_currency or None
            unit_map = {
                'USD': 'USD ($)',
                'GBP': 'GBP (£)',
                'EUR': 'EUR (€)',
                'CAD': 'CAD (CA$)',
                'JPY': 'JPY (¥)',
            }
            if raw_currency in unit_map:
                facts['price_unit'] = unit_map[raw_currency]

        # Normalized to percentage points (e.g. 0.33 for 0.33%, 4.74 for 4.74%).
        # Omit from AI facts when below DIVIDEND_YIELD_MIN_PCT (3.5%) so the model
        # only highlights material dividend yields; valuation/DB paths keep the full value.
        div_yield_pct = normalize_dividend_yield_pct(info)
        if div_yield_pct is not None and div_yield_pct >= DIVIDEND_YIELD_MIN_PCT:
            facts['dividend_yield'] = round(div_yield_pct, 2)
        # else: below materiality threshold, omit entirely rather than mention it

        # --- FIX 3: normalize short-percent-of-float units ---
        # yfinance has been observed to return this as either a raw fraction
        # (0.0047) or an already-scaled percentage (6.68) depending on ticker/
        # version. Normalize so downstream text is always a true percentage.
        raw_short_pct = info.get('shortPercentOfFloat')
        if raw_short_pct is not None:
            facts['short_percent_of_float'] = round(
                raw_short_pct * 100 if raw_short_pct < 1 else raw_short_pct, 2
            )

        indicators_df = stored_data.get('indicators_df')
        if indicators_df:
            last_row = indicators_df[-1]
            rsi = last_row.get('RSI_14')
            if rsi is None:
                rsi = last_row.get('RSI14') or last_row.get('rsi14')
            if rsi is not None:
                facts['rsi'] = round(float(rsi), 1)
                facts['rsi_label'] = (
                    'overbought' if rsi >= 70 else 'oversold' if rsi <= 30 else 'neutral'
                )

        mtfa = stored_data.get('mtfa_data') or {}
        scores = {tf: v.get('Score') for tf, v in mtfa.items() if v.get('Score') is not None}
        if scores:
            from scoring import compute_timeframe_alignment
            alignment_info = compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)
            facts['mtfa_scores'] = scores
            facts['mtfa_alignment'] = alignment_info['alignment']
            facts['mtfa_alignment_summary'] = alignment_info['summary']
            facts['mtfa_timeframe_labels'] = alignment_info['labels']

        intrinsic = stored_data.get('intrinsic_value')
        if intrinsic and current_price:
            blended = intrinsic.get('intrinsic') if isinstance(intrinsic, dict) else None
            if blended:
                diff_pct = round((blended - current_price) / current_price * 100, 1)
                facts['valuation_gap_pct'] = diff_pct

    except Exception as e:
        print(f"[AI facts] computation error for {symbol}: {e}")

    if not include_live_lookups:
        return facts

    # Live lookups — best-effort, never break the callback
    try:
        import yfinance as yf
        t = yf.Ticker(symbol)
        now_ts = pd.Timestamp.now()

        # --- FIX 1: validate dividend date is actually in the future ---
        try:
            cal = t.calendar
            if isinstance(cal, dict) and cal.get('Dividend Date'):
                div_date = pd.Timestamp(cal.get('Dividend Date'))
                div_date_naive = div_date.tz_localize(None) if div_date.tzinfo else div_date
                if div_date_naive > now_ts:
                    facts['next_dividend_date'] = str(div_date_naive.date())
                # else: stale/past date, omit entirely rather than misrepresent it
        except Exception:
            pass

        try:
            earnings = t.earnings_dates
            if earnings is not None and not earnings.empty:
                tz = earnings.index.tz
                now_cmp = pd.Timestamp.now(tz=tz) if tz else now_ts
                future_dates = earnings[earnings.index > now_cmp]
                if not future_dates.empty:
                    facts['next_earnings_date'] = str(future_dates.index[0].date())
        except Exception:
            pass

        try:
            targets = t.get_analyst_price_targets()
            if targets and targets.get('mean'):
                target_mean_val = _uk_series_to_gbp(float(targets['mean']), current_price)
                facts['analyst_target_mean'] = round(float(target_mean_val), 2)
                if _is_pos_finite(current_price):
                    facts['analyst_target_upside_pct'] = round(
                        (float(target_mean_val) - float(current_price)) / float(current_price) * 100, 1
                    )
        except Exception:
            pass

        try:
            recs = t.get_recommendations()
            if recs is not None and not recs.empty:
                latest = recs.iloc[0]
                prior = recs.iloc[1] if len(recs) > 1 else None
                cons = {
                    'strongBuy': int(latest.get('strongBuy', 0)),
                    'buy': int(latest.get('buy', 0)),
                    'hold': int(latest.get('hold', 0)),
                    'sell': int(latest.get('sell', 0)),
                    'strongSell': int(latest.get('strongSell', 0)),
                }
                facts['analyst_consensus_latest'] = cons
                facts['analyst_count'] = sum(cons.values())
                if prior is not None:
                    buy_now = latest.get('strongBuy', 0) + latest.get('buy', 0)
                    buy_prior = prior.get('strongBuy', 0) + prior.get('buy', 0)
                    if buy_prior:
                        facts['analyst_sentiment_trend'] = (
                            'improving' if buy_now > buy_prior else
                            'declining' if buy_now < buy_prior else 'stable'
                        )
        except Exception:
            pass

        try:
            insiders = t.insider_transactions
            if insiders is not None and not insiders.empty:
                latest = insiders.iloc[0]
                tx_date_raw = latest.get('Start Date', 'N/A')
                shares_raw = str(latest.get('Shares', '0'))
                try:
                    shares_num = int(shares_raw.replace(',', '').strip())
                except (ValueError, AttributeError):
                    shares_num = 0

                if shares_num >= INSIDER_MIN_SHARES:
                    facts['latest_insider_transaction'] = {
                        'insider': str(latest.get('Insider', 'N/A')),
                        'transaction_type': str(latest.get('Transaction', 'N/A')),
                        'shares': str(latest.get('Shares', 'N/A')),
                        'date': str(tx_date_raw),
                    }
                # else: below materiality threshold vs. shares outstanding, omit
        except Exception:
            pass

        try:
            from news_feed import fetch_headlines
            all_headlines = fetch_headlines(max_headlines=20)
            company_name = info.get('shortName') or info.get('longName')
            matched_titles = filter_stock_headlines(all_headlines, symbol, company_name=company_name, max_items=3)
            if matched_titles:
                facts['recent_headlines'] = matched_titles
        except Exception as e:
            logger.debug("Headline lookup failed for %s: %s", symbol, e)

    except Exception as e:
        print(f"[AI facts] live lookup error for {symbol}: {e}")

    return facts
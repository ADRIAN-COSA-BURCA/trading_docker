# trading_modular/analysis_callbacks.py

import dash
from dash import html, Input, Output, State, no_update
import dash_bootstrap_components as dbc
import pandas as pd
from datetime import datetime
import json
from ai_engine import DIVIDEND_YIELD_MIN_PCT, INSIDER_MIN_SHARES

import db
from data_fetchers import fetch_financial_data
from correlation_analysis import fetch_correlation_assets
from analysis_controller import perform_analysis, multi_timeframe_analysis
from correlation_analysis import calculate_correlation_matrix, get_macro_risk_gauge_enhanced, generate_correlation_insights
from uk_stock_utils import is_uk_stock, convert_uk_price
import ai_engine  # your ai_engine.py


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

        result = perform_analysis(symbol.upper(), period)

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
                if current_price and current_price > 50:  # Likely in pence
                    uk_current_price = convert_uk_price(current_price)
                    print(f"Converted price {current_price} pence -> {uk_current_price}")
                    price_fields = ['currentPrice', 'previousClose', 'dayHigh', 'dayLow',
                                     'fiftyTwoWeekHigh', 'fiftyTwoWeekLow']
                    for field in price_fields:
                        if field in company_info_dict and company_info_dict[field] is not None:
                            if company_info_dict[field] > 50:
                                company_info_dict[field] = convert_uk_price(company_info_dict[field])
                    current_price = uk_current_price
                    formatted_price = f"£{current_price:.4f}"
                else:
                    formatted_price = f"£{current_price:.4f}" if current_price else "N/A"
                    print(f"Price already in pounds: {current_price:.4f}")
            else:
                formatted_price = f"${current_price:.2f}" if current_price else "N/A"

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
                macro_risk_details = (
                    f"**Risk Decomposition (last 3 months):**\n"
                    f"- Market Beta: {gauge_breakdown.get('Market Beta', 'N/A')}\n"
                    f"- Idiosyncratic: {gauge_breakdown.get('Idiosyncratic', 'N/A')}\n"
                    f"- Safe Haven: {gauge_breakdown.get('Safe Haven', 'N/A')}\n"
                    f"- Rolling Beta: {gauge_breakdown.get('Rolling Beta', 'N/A')}, "
                    f"Volatility: {gauge_breakdown.get('Volatility', 'N/A')}"
                )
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
                    f"{symbol.upper()} | Current Price: ${current_price:.2f} ",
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
                    symbol=symbol,
                    name=store_data.get('company_name'),
                    exchange=company_info.get('exchange'),
                    sector=company_info.get('sector'),
                    industry=company_info.get('industry'),
                    market_cap=company_info.get('marketCap'),
                    shares_outstanding=company_info.get('sharesOutstanding'),
                    latest_price=latest_price,
                    latest_price_ts=datetime.utcnow().isoformat(),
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
                            'rsi_14': row.get('RSI14') or row.get('rsi14'),
                            'macd': row.get('MACD') or row.get('macd'),
                            'macd_signal': row.get('MACDs') or row.get('macdsignal'),
                            'ema_short': row.get('EMAshort') or row.get('emashort'),
                            'ema_long': row.get('EMAlong') or row.get('emalong'),
                            'atr': row.get('ATR') or row.get('atr'),
                            'mfi': row.get('MFI') or row.get('mfi'),
                            'bollinger_upper': row.get('BBU') or row.get('bollingerupper'),
                            'bollinger_lower': row.get('BBL') or row.get('bollingerlower'),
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
                    run_ts=datetime.utcnow().isoformat(),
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

        try:
            facts = _compute_technical_facts(stored_data, symbol)
            bullets = ai_engine.generate_stock_insights(symbol, facts)
            if not isinstance(bullets, list):
                bullets = [str(bullets)]
        except Exception as e:
            return dbc.Alert(f"AI insights unavailable: {e}", color="warning")

        return html.Ul(
            [html.Li(b, style={'marginBottom': '6px'}) for b in bullets],
            style={'color': '#FFFFFF', 'paddingLeft': '18px'}
        )

    def _compute_technical_facts(stored_data, symbol):
        facts = {}

        try:
            import pandas as pd
            df = pd.DataFrame(stored_data.get('data_df', []))
            idx = pd.to_datetime(stored_data.get('data_df_index', []))
            if not df.empty and len(idx) == len(df):
                df.index = idx
                close = df['Close'].dropna()
                volume = df['Volume'].dropna() if 'Volume' in df else None

                if len(close) >= 200:
                    ma200 = close.rolling(200).mean().iloc[-1]
                    facts['ma_200'] = round(float(ma200), 2)
                    facts['price_vs_200ma'] = 'above' if close.iloc[-1] > ma200 else 'below'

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
                            facts['volume_change_pct'] = vol_change_pct

                if len(close) >= 10:
                    recent_vol = close.pct_change().iloc[-5:].std()
                    prior_vol = close.pct_change().iloc[-10:-5].std()
                    if prior_vol and prior_vol > 0:
                        vol_shift_pct = round((recent_vol - prior_vol) / prior_vol * 100, 1)
                        if abs(vol_shift_pct) >= 15:
                            facts['volatility_change_pct'] = vol_shift_pct

            info = stored_data.get('company_info_dict') or {}
            week52high = info.get('fiftyTwoWeekHigh')
            week52low = info.get('fiftyTwoWeekLow')
            current_price = stored_data.get('current_price')

            # --- FIX 2: cap/contextualize extreme 52-week-low percentages ---
            if week52high and current_price:
                facts['pct_from_52w_high'] = round((current_price - week52high) / week52high * 100, 2)
                facts['week_52_high_price'] = round(float(week52high), 2)

            if week52low and current_price:
                pct_from_low = round((current_price - week52low) / week52low * 100, 2)
                facts['week_52_low_price'] = round(float(week52low), 2)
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

            raw_div_yield = info.get('dividendYield')
            if raw_div_yield is not None and raw_div_yield >= DIVIDEND_YIELD_MIN_PCT:
                facts['dividend_yield'] = raw_div_yield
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
                rsi = last_row.get('RSI14') or last_row.get('rsi14')
                if rsi is not None:
                    facts['rsi'] = round(float(rsi), 1)
                    facts['rsi_label'] = (
                        'overbought' if rsi >= 70 else 'oversold' if rsi <= 30 else 'neutral'
                    )

            mtfa = stored_data.get('mtfa_data') or {}
            scores = {tf: v.get('Score') for tf, v in mtfa.items() if v.get('Score') is not None}
            if scores:
                values = list(scores.values())
                facts['mtfa_scores'] = scores
                facts['mtfa_alignment'] = (
                    'aligned' if (max(values) - min(values)) <= 1.5 else 'diverging'
                )

            intrinsic = stored_data.get('intrinsic_value')
            if intrinsic and current_price:
                blended = intrinsic.get('intrinsic') if isinstance(intrinsic, dict) else None
                if blended:
                    diff_pct = round((blended - current_price) / current_price * 100, 1)
                    facts['valuation_gap_pct'] = diff_pct

        except Exception as e:
            print(f"[AI facts] computation error for {symbol}: {e}")

        # Live lookups — best-effort, never break the callback
        try:
            import yfinance as yf
            import pandas as pd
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
                    facts['analyst_target_mean'] = round(float(targets['mean']), 2)
                    if current_price:
                        facts['analyst_target_upside_pct'] = round(
                            (targets['mean'] - current_price) / current_price * 100, 1
                        )
            except Exception:
                pass

            try:
                recs = t.get_recommendations()
                if recs is not None and not recs.empty:
                    latest = recs.iloc[0]
                    prior = recs.iloc[1] if len(recs) > 1 else None
                    facts['analyst_consensus_latest'] = {
                        'strongBuy': int(latest.get('strongBuy', 0)),
                        'buy': int(latest.get('buy', 0)),
                        'hold': int(latest.get('hold', 0)),
                        'sell': int(latest.get('sell', 0)),
                        'strongSell': int(latest.get('strongSell', 0)),
                    }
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
                headlines = fetch_headlines(symbol=symbol, limit=3)
                if headlines:
                    facts['recent_headlines'] = [h.get('title') for h in headlines[:3]]
            except Exception:
                pass

        except Exception as e:
            print(f"[AI facts] live lookup error for {symbol}: {e}")

        return facts
# FIXES_IMPLEMENTED.md

All changes followed a minimum-invasive approach preserving existing callback IDs, component IDs, DB tables, analytical weights/formulas, and pre-existing uncommitted user changes.

---

## 1. `charts.py` & `requirements.txt`
- Removed accidental `import subtitle` (`charts.py:4`) and unused `subtitle==2.3` from `requirements.txt`.
- Fixed `UnboundLocalError` for `subtitle` in `create_multi_asset_comparison_chart` when fewer than 2 assets are available.
- Removed redundant inline `import plotly.graph_objects as go` in `create_rolling_correlation_chart`.
- Added empty/zero-denominator guards in `create_correlation_price_chart`.
- Added finite/non-empty y-axis range guards across `create_price_chart`, `create_macd_chart`, `create_bollinger_bands_chart`, `create_ema_chart`, `create_ichimoku_chart`, and `create_atr_chart`.
- Vectorized volume bar colors in `create_price_chart` using `np.where`.
- Fixed UK comparison chart subtitle labels so FTSE 100 / 250 / AIM no longer all print `"FTSE"`.
- **Verified by:** `tests/test_app_and_charts.py` (3/3 chart tests passed).

## 2. `db.py`
- Wrapped every database function with `contextlib.closing(get_connection(...))` (and `try/finally` in `init_db`) to eliminate connection leaks.
- Moved `PRAGMA journal_mode = WAL;` out of `get_connection()` into `init_db()` so it runs once; added `PRAGMA busy_timeout = 30000;` in `get_connection()`.
- Guarded `os.path.dirname(path)` when `TRADING_DB_PATH` has no directory component.
- Removed shadowed duplicate `get_stock_by_symbol` definition (line 241), keeping active line 576 behavior.
- Added non-destructive indexes (`idx_analysis_results_stock_ts`, `idx_financials_stock`, `idx_favorite_stocks_list`, `idx_favorite_stocks_list_symbol`).
- Replaced deprecated `datetime.utcnow()` with `datetime.now(datetime.timezone.utc)`.
- **Verified by:** `tests/test_db_and_ai.py` (isolated temp DB tests passed) and read-only verification that `data/trading_data.db` row counts are 100% preserved.

## 3. `db_favorites.py`
- Added `timeout=30`, `PRAGMA foreign_keys = ON;`, and `PRAGMA busy_timeout = 30000;` to `get_connection()`.
- Wrapped all connections with `contextlib.closing(get_connection())` around `with conn:` so handles actually close.
- Fixed `UnboundLocalError` in `get_all_favorite_stocks` by initializing `conn = None` before `try:`.
- Enforced `AND name != 'My Favorites'` in `delete_favorite_list`.
- Removed unused `from datetime import datetime`; replaced raw SQL `print()` calls with `logging.debug(...)`.
- **Verified by:** `tests/test_db_and_ai.py` (cascade delete + default list protection passed).

## 4. `main_code.py`
- Moved `no_update` import to top; removed duplicate/unused top-level imports (`fetch_multi_asset_comparison_data` duplicate, unused `analysis_engine` & `correlation_analysis` imports); aliased `import datetime as dt_module` to avoid shadowing `from datetime import datetime`.
- Added `lang="en"` and `.skip-link` to `app.index_string`.
- Added `title` and `sandbox="allow-scripts allow-same-origin allow-popups"` to the `currency-tab` iframe.
- Fixed `tabs_value = f"tab-fav-{first_list_id}"` (was interpolating `sqlite3.Row`).
- Fixed `update_news_feed` to target real `news-scroll-area` with `prevent_initial_call=True` and refresh via `build_news_feed()`.
- Optimized `update_tab_content_from_store` to deserialize only the data required by the active tab (dropped unused `intraday_data` deserialization).
- Fixed `update_stats_cards` (`prevent_initial_call=True`, empty guard, `try/except`, removed self-recreating `dcc.Interval`).
- Updated `store_active_financial_data` to reuse `analysis-data-store['financial_data']` when `period == 'annual'` (avoids duplicate fetch).
- Changed `financial-period-store` from `Input` to `State` in `update_financial_cards_section` (avoids double render).
- Handled `sqlite3.IntegrityError` when creating a duplicate favorite list name in `toggle_fav_modal`.
- Added `PreventUpdate` guard in `delete_stock` when clicking non-`Action` cells or invalid tab values.
- Fixed all 9 bulk Load/Close callbacks to read current `n_clicks` via `State` and increment `(c or 0) + 1` instead of returning literal `[1, 1, ...]`.
- Sanitized UI error text in `update_financial_cards_section` and `update_favorites_periodically`.
- **Verified by:** `py_compile`, `import main_code` (6.08s, 62 callbacks), Flask `test_client()` returning HTTP 200 on `/`, `/_dash-layout`, `/_dash-dependencies`, `HAS_LANG_EN=True`, `HAS_SKIP_LINK=True`, `NEWS_INTERVAL_COUNT=1`.

## 5. `analysis_callbacks.py`
- Guarded `current_price is None` before `:.4f` / `:.2f` formatting.
- Normalized `symbol.upper()` in `db.upsert_stock(...)` and replaced `datetime.utcnow()` with `datetime.now(timezone.utc)`.
- Fixed indicator column lookups (`RSI_14`, `EMA_short`, `EMA_long` with legacy fallbacks) for both DB persistence and AI facts.
- Fixed `fetch_headlines(max_headlines=20)` call with symbol filtering instead of invalid `(symbol=..., limit=3)` kwargs.
- Normalized `dividendYield` decimal vs percentage units before comparing to `DIVIDEND_YIELD_MIN_PCT`.
- Added a thread-safe 15-minute TTL cache (max 128 entries) for `update_ai_insights` to avoid duplicate OpenAI/yfinance calls on tab switches.
- Sanitized exception messages returned to UI in `update_ai_insights`; cleaned redundant imports.
- **Verified by:** `py_compile` and `import main_code`.

## 6. `analysis_controller.py`, `analysis_engine.py`, `divergence.py`, `candlestick_logic.py`, `uk_stock_utils.py`
- **`analysis_controller.py`**: Called `adaptive_scoring_with_chop()` *before* extracting `weights` so adaptive/normalized weights actually drive `contributions` and `summary_data`; clamped amplified score to `[0.0, 10.0]`; allowed `^` in symbol validation.
- **`analysis_engine.py`**: Guarded `calculate_choppiness_index` against `period <= 1`, zero price range, and `inf`; added finite checks to `analyze_choppiness` and `analyze_atr`; added empty/NaN guards to `analyze_support_resistance`; copied `weights` dict in `adaptive_scoring_with_chop` with empty/non-finite/`total_weight <= 0` guards.
- **`divergence.py`**: Sorted detected divergences chronologically by `(end_date, start_date)` so `all_divergences[-1]` returns the latest divergence; removed unnecessary `data.copy()`.
- **`candlestick_logic.py`**: Fixed Evening Star typo (`prev2_c > prev2_o`); guarded `generate_enhanced_pattern_table` on empty data and duplicate timestamps; added Morning Star & Evening Star validation status.
- **`uk_stock_utils.py`**: Fixed inverted pence/pounds conversion in `validate_uk_stock_data` (`/` 100 instead of `*` 100); guarded non-string `is_uk_stock`; guarded `NaN` in `calculate_uk_price_change`; formatted `value_type == 'number'` volumes as comma-separated integers without `£`.
- **Verified by:** `tests/test_engine_and_indicators.py` (15/15 passed).

## 7. `data_fetchers.py`, `data_processors.py`, `correlation_analysis.py`
- **`data_fetchers.py`**: Removed dead shadowed `blend_valuation_outputs` (L690-747) and `get_growth_indicators` (L1224-1256); added `_safe_float()` to eliminate `NaN` propagation in `fetch_financial_data`; fixed `total_debt` double/triple-counting with `break`; guarded cashflow columns & `op_cf` initialization; replaced 13 bare `except:` clauses; fixed YoY % change to divide by `abs(previous)`; copied lists in `_analyze_efficiency_metrics` to avoid mutating caller input; added `ThreadPoolExecutor(max_workers=6)` in `fetch_market_data` and `threading.Lock` in `TickerDataManager`.
- **`data_processors.py`**: Converted `assign_float_column` to in-place assignment (eliminating 20 full DataFrame copies per run); added `_find_col` prefix fallback for MACD, Stochastic, and Ichimoku; guarded `prev_price == 0` / `NaN` in `calculate_price_change`; included `'Close'` in empty fallback DataFrame.
- **`correlation_analysis.py`**: Fixed mutable default args in `fetch_correlation_assets` and `calculate_diversification_impact`; added `progress=False` & `Series` check in `fetch_correlation_assets`; guarded missing `'SPY'`, `'^VIX'`, `'GC=F'` keys in `generate_correlation_insights`; corrected inverted VIX correlation wording; fixed `primary_symbol=None` handling in `get_macro_risk_gauge_enhanced`; guarded `vol_port_bench == 0` in `calculate_diversification_impact`; removed overwriting contradiction in `safe_haven_analysis["details"]` for mild defensive scores.
- **Verified by:** `tests/test_data_and_correlation.py` (10/10 passed).

## 8. `market_ticker.py`, `news_feed.py`, `ai_engine.py`
- **`market_ticker.py`**: Defaulted `create_market_ticker(fetch_live=False)` to avoid blocking module import with 19 HTTP requests; parallelized `fetch_market_data` with `ThreadPoolExecutor(max_workers=6)`; guarded `prev_price == 0`; improved neutral/up/down ticker text contrast on white pill; moved `ticker.info` inside `try/except`; removed duplicate `import yfinance`.
- **`news_feed.py`**: Replaced process-global `socket.setdefaulttimeout()` with per-request `requests.get(..., timeout=FEED_TIMEOUT)` + `feedparser.parse(resp.content)`; caught `FuturesTimeoutError` around `as_completed` loop so completed feeds are kept; protected `_memory_cache` reads/writes with `cache_lock`; removed unused imports.
- **`ai_engine.py`**: Added `threading.Lock` around `_client` singleton; set explicit `max_retries=2`; added specific handlers for `AuthenticationError`, `RateLimitError`, `APITimeoutError`, `APIConnectionError` without leaking raw exception text to UI; logged token usage; added `GBp`, `GBX`, `CAD`, `JPY` to currency map; removed unused `DEFAULT_ERROR_BULLET_COUNT`.
- **Verified by:** `tests/test_app_and_charts.py` (3/3 ticker/news tests passed) and `tests/test_db_and_ai.py` (4/4 AI tests passed).

## 9. Frontend, CSS & Accessibility (`assets/styles.css`, `ui_layouts.py`, `ui_components.py`, `tab_layouts.py`)
- **`assets/styles.css`**: Moved `@import` rules to top; added `:root` design tokens, `.skip-link`, and global `:focus-visible`; fixed camelCase properties (`font-size`, `font-weight`, `border-radius`, `margin-right`) and `400x` typo; renamed duplicate `@keyframes glow` to `candlestickGlow` and deduplicated `.chart-control-card` block and `#company-info:not(:empty)`; removed global `.fas` float animation (scoped opt-in `.icon-float`); scoped Favorites DataTable rules to `#favorites-table-container`/`.favorites-table-container`; fixed `.custom-dropdown *` wildcard; restored Plotly modebar inside `.modal`; removed GPU-bloat `will-change: transform`; fixed `.stat-card`/`.financial-metric-card` clipping; improved `.volume-main`/`.volume-avg` and `.no-data-icon` contrast; expanded `prefers-reduced-motion`; paused ticker on `:focus-within`; added responsive chart/table/tab/ultrawide rules.
- **`ui_layouts.py`**: Added `html.Header`, `html.Nav(aria-label=...)`, `html.Main(id="main-content")`, and `aria-live="polite"` on `company-info`; matched `active-tab-store` initial value (`'favorites-tab'`); fixed `backgroundColor: 'transparent'`; removed dead `stats_grid` and live-network `intrinsic_value_card` calls; made input bar wrap responsively; added `html_for`/`htmlFor` label associations; set `keyboard=True`/`backdrop=True` on `modal-add-favorite`; improved contrast on `analyze-button`, `period-dropdown`, and International Markets alert; added `aria-label` on summary-chart and intrinsic-value buttons; made card headers responsive (`xs=12, md=8/4`).
- **`ui_components.py`**: Removed duplicate `news-interval` and added `id='news-scroll-area'`; added `alt=""` on news images and `rel="noopener noreferrer"` on external links with wrapping rows and improved metadata contrast; changed Intrinsic Value `H1` to `H2` and stat card values to `Div`; fixed severe contrast in scenario cards (`#c81e1e`, `#00FF88` with `#0e1117` text, `#60a5fa`) and made scenario rows wrap; fixed invalid `color: 'none'`; added `role="button"`, `tabIndex=0`, `aria-label` on financial card wrappers; made 6-card & 2×2 Financial Health grids responsive without clipping; aligned financial modal & chart height to `700px`; added default `ModalTitle` text; added `scope="col"` on `html.Th`.
- **`tab_layouts.py`**: Removed unused `interpretation_cards` construction; added `aria-label` to all lazy-load/minimize/close buttons; added `style_table={'overflowX': 'auto'}` to Multi-Timeframe DataTable; made headers responsive (`xs=12, md=8/4`); added `overflowY: 'auto'` on 550px correlation details card; added `aria-live="polite"` on `ai-insights-content`.

## 10. `Dockerfile`
- Added `ENV NUMBA_CACHE_DIR=/tmp/numba_cache` to prevent Numba/pandas_ta cache stalls on read-only `site-packages`.
- Added `--threads 4` to Gunicorn CMD to support concurrent Dash callbacks cleanly.
- Added lightweight Python `HEALTHCHECK` probing `http://127.0.0.1:8080/`.

## 11. Automated Tests Added (`tests/`)
- `tests/test_engine_and_indicators.py` (15 tests)
- `tests/test_data_and_correlation.py` (10 tests)
- `tests/test_db_and_ai.py` (6 tests)
- `tests/test_app_and_charts.py` (6 tests)
- `tests/test_tab_rendering.py` (8 tests)
- **Result:** 45/45 passed in 1.271s.

## 12. Post-Push Hotfix (Tab Rendering Regression)
- **Root cause 1 (`ui_layouts.py`, `tab_layouts.py`):** `dash-bootstrap-components==2.0.4` `dbc.Button` rejects wildcard `aria-*` keyword arguments, causing `TypeError` across every tab renderer. Removed `**{"aria-label": ...}` from all 24 `dbc.Button` calls (6 in `ui_layouts.py`, 18 in `tab_layouts.py`) and replaced them with Bootstrap 5 `.visually-hidden` labels (`[html.Span(icon, **{"aria-hidden": "true"}), html.Span(label, className="visually-hidden")]`) alongside existing `title` attributes.
- **Root cause 2 (`ui_components.py:1005`):** `create_financial_cards_section` referenced `metric['title']` instead of `metric['name']`, causing `KeyError: 'title'` when building the 6 financial cards. Fixed to `metric['name']` (caught immediately by the new `tests/test_tab_rendering.py`).
- **Verified by:** All 45 unit and tab-rendering tests passing (`PlotlyJSONEncoder` full tree serialization across all 7 tabs + financial UI builders).

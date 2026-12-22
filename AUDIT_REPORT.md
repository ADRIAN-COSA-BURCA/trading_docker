# AUDIT_REPORT.md

## Executive Summary
A full engineering audit was performed across the Stock Market Analytics Platform (`c:\trading_docker_github`), covering all 20 Python modules, `assets/styles.css`, Docker configuration, SQLite database (`data/trading_data.db`), Dash callbacks, yfinance data pipeline, technical analysis & scoring engine, OpenAI integration, frontend responsiveness, and WCAG 2.2 AA accessibility.

**Baseline preservation:** Existing uncommitted user modifications in `ai_engine.py`, `analysis_callbacks.py`, `correlation_analysis.py`, `data_processors.py`, `main_code.py`, `ui_components.py`, and `ui_layouts.py`, plus untracked files (`README.md`, `backtest_rq1.py`, `backtest_results/`), were preserved intact. `data/trading_data.db` (36 MB, WAL mode) was never deleted, reset, or destructively modified.

---

## 1. Project Inventory & Module Dependency Map

| Module | Internal Dependencies | Role |
|---|---|---|
| `main_code.py` | `analysis_callbacks`, `analysis_engine`, `charts`, `correlation_analysis`, `data_fetchers`, `data_processors`, `db`, `db_favorites`, `market_ticker`, `news_feed`, `tab_layouts`, `ui_components`, `ui_layouts` | Dash app entry point, routing, lazy-load & favorites callbacks |
| `analysis_callbacks.py` | `ai_engine`, `analysis_controller`, `correlation_analysis`, `data_fetchers`, `db`, `news_feed`, `uk_stock_utils` | Main analysis trigger, DB persistence, AI insights callback |
| `analysis_controller.py` | `analysis_engine`, `candlestick_logic`, `charts`, `data_fetchers`, `data_processors`, `divergence` | Single- and multi-timeframe technical analysis orchestrator |
| `analysis_engine.py` | None | Core indicator scoring rules & adaptive weighting |
| `data_fetchers.py` | `db_favorites`, `uk_stock_utils` | yfinance data retrieval, financials, intrinsic value, financial health |
| `data_processors.py` | `analysis_engine` (lazy) | DataFrame cleaning, `pandas_ta` indicator calculation, Fibonacci |
| `correlation_analysis.py` | None | Cross-asset correlation, beta/R² macro risk gauge, sector profiles |
| `candlestick_logic.py` | None | Candlestick pattern detection & validation table |
| `divergence.py` | None | RSI divergence detection via `scipy.signal.argrelextrema` |
| `charts.py` | None | Plotly figure builders for summary, technical & correlation charts |
| `ai_engine.py` | None | OpenAI API integration, fact enrichment, directive sanitization |
| `db.py` | None | Primary SQLite schema & CRUD helpers |
| `db_favorites.py` | None | Favorites lists/stocks SQLite helpers |
| `market_ticker.py` | `data_fetchers` | Scrolling market index ticker |
| `news_feed.py` | None | Concurrent RSS feed aggregator with file & memory caches |
| `tab_layouts.py` | `analysis_engine`, `candlestick_logic`, `charts`, `correlation_analysis`, `data_fetchers`, `data_processors`, `news_feed`, `ui_components`, `ui_layouts`, `uk_stock_utils` | Per-tab UI renderers with lazy-loading cards |
| `ui_layouts.py` | `charts`, `data_fetchers`, `market_ticker`, `news_feed`, `ui_components`, `uk_stock_utils` | Main layout shell, modals, input bar, summary layout |
| `ui_components.py` | `charts`, `data_fetchers`, `news_feed`, `uk_stock_utils` | Reusable stat cards, financial cards, health dashboard, news feed |
| `uk_stock_utils.py` | None | `.L` UK stock detection, pence/GBP conversion & validation |
| `backtest_rq1.py` | `analysis_engine`, `data_processors`, `divergence` | Standalone research backtest script |

**Circular imports:** None detected. **Layering inversion noted:** `data_processors.py` lazily imports `analysis_engine.calculate_choppiness_index`.

---

## 2. Critical & High-Severity Bugs Identified

### Startup & Import Failures
- **`charts.py:4` / `requirements.txt:14`**: Accidental `import subtitle` (caused by referencing `subtitle` before assignment in `create_multi_asset_comparison_chart`) caused immediate `ModuleNotFoundError: No module named 'subtitle'` on startup.
- **`charts.py:211`**: Guaranteed `UnboundLocalError` for `subtitle` when `len(available_assets) < 2`.
- **`market_ticker.py:132`**: `create_market_ticker()` executed 19 sequential synchronous `yfinance` network calls during `import main_code` (blocking Gunicorn worker startup).
- **`pandas_ta` / Numba cache hang**: When `site-packages` is read-only (as in sandboxed/locked-down containers), `import pandas_ta` stalls inside `numba.core.caching.ensure_cache_path` without `NUMBA_CACHE_DIR`.

### Dash Callback & UI Flow Bugs
- **`main_code.py:334`**: Interpolated `sqlite3.Row` directly into `f"tab-fav-{fav_lists[0]}"`, breaking initial Favorites tab selection and causing `ValueError` in `delete_stock`.
- **`main_code.py:296` + `ui_components.py:715`**: Nonexistent output ID `news-scroll-area` and duplicate `dcc.Interval(id='news-interval')` mounted simultaneously by `ui_layouts.py:94` and `ui_components.py:715`.
- **`main_code.py:1371-1381`**: Clicking *any* cell in `favorites-table` fell through and triggered full `yfinance` re-fetches and table rebuilds.
- **`main_code.py:492-505`**: `update_stats_cards` had `prevent_initial_call=False` with unguarded `yf.Ticker(symbol).info` and recreated its own `dcc.Interval(id="stats-cards-interval")`.
- **`main_code.py:869`**: Uncaught `sqlite3.IntegrityError` when creating a duplicate favorite list name.
- **`main_code.py:1798-1833, 1937-1968, 2356-2387`**: Bulk Load/Close callbacks returned literal `[1, 1, ...]`, breaking repeat bulk toggles.
- **`main_code.py:510-534`**: Double `fetch_financial_data(symbol, "annual")` call on every analysis run.
- **`main_code.py:719-744`**: `update_financial_cards_section` fired twice per period switch because both `financial-data-store` and `financial-period-store` were `Input`s.
- **`analysis_callbacks.py:101, 191`**: `NoneType.__format__` crash when `current_price` is `None`.
- **`analysis_callbacks.py:220`**: Stored raw-case `symbol` in `stocks`, risking duplicate `aapl` / `AAPL` rows.
- **`analysis_callbacks.py:271-279, 446`**: Looked up `RSI14`/`EMAshort`/`EMAlong` instead of `RSI_14`/`EMA_short`/`EMA_long`, storing `NULL` in SQLite and omitting RSI from AI facts.
- **`analysis_callbacks.py:560`**: Called `fetch_headlines(symbol=symbol, limit=3)` against `fetch_headlines(max_headlines=15, force_refresh=False)`, raising `TypeError` silently swallowed by `except Exception: pass`.
- **`analysis_callbacks.py:428-430`**: Compared `dividendYield` against `DIVIDEND_YIELD_MIN_PCT` (3.5) without normalizing decimal vs percentage units.

### Technical Analysis, Financial Data & Correlation Bugs
- **`analysis_controller.py:246-249`**: `adaptive_scoring_with_chop()` result was discarded because `weights` list was built *before* calling it. Static weights sum to `1.012`.
- **`analysis_controller.py:71`**: Symbol regex rejected `^`-prefixed index tickers (`^GSPC`, `^FTSE`, `^VIX`).
- **`analysis_controller.py:271-274`**: Group-amplified `total_score * 1.15` was unclamped and could exceed `10.0`.
- **`analysis_engine.py:33-54`**: `calculate_choppiness_index` produced `inf` on flat price windows and failed to guard `period <= 1`.
- **`analysis_engine.py:79-108`**: `analyze_support_resistance` lacked empty/NaN guards (note: breakout/breakdown branches `close > nearest_resistance` / `close < nearest_support` are mathematically unreachable by filter design; documented in `REMAINING_ISSUES.md`).
- **`analysis_engine.py:135-147`**: `analyze_atr` lacked empty/missing/NaN/Inf guards.
- **`analysis_engine.py:334-352`**: `adaptive_scoring_with_chop` mutated caller's `weights` dict in place and lacked empty/non-finite/`total_weight == 0` guards.
- **`divergence.py:39-80`**: Returned all Bearish divergences before all Bullish ones (non-chronological), causing `all_divergences[-1]` in `analysis_controller.py:222` to favor older Bullish divergences over newer Bearish ones.
- **`candlestick_logic.py:201`**: Evening Star typo `prev2_c > prev_o` instead of `prev2_c > prev2_o`.
- **`candlestick_logic.py:92, 96, 99-112`**: Empty DataFrame crash at line 92, duplicate-index `Series` crash at line 96, and missing Morning/Evening Star validation status.
- **`uk_stock_utils.py:182-188`**: `validate_uk_stock_data` **multiplied** pence prices by 100 instead of dividing by 100 when `price_ratio ≈ 0.01` (10,000× error).
- **`uk_stock_utils.py:127, 145-148`**: Formatted share volumes as `£1,234,567.0000`.
- **`data_fetchers.py:690-791 & 1224-1256 / 2203-2229`**: Duplicate shadowed definitions for `blend_valuation_outputs` and `get_growth_indicators`.
- **`data_fetchers.py:927-1033`**: `float(val) if val else 0` propagated `NaN`; `total_debt` loop summed `'Total Debt'`, `'Net Debt'`, `'Long Term Debt'`, and `'Short Long Term Debt'` without `break` (double/triple-counting debt); 13 bare `except:` clauses.
- **`data_fetchers.py:1128`**: `calculate_yoy_changes_any_period` divided by signed `previous` instead of `abs(previous)`.
- **`data_fetchers.py:1907-1914`**: `_analyze_efficiency_metrics` mutated caller's lists in place.
- **`correlation_analysis.py:29, 1823`**: Mutable default list arguments.
- **`correlation_analysis.py:140, 149, 362, 390`**: Uncaught `KeyError` when `'SPY'`, `'^VIX'`, or `'GC=F'` is absent.
- **`correlation_analysis.py:347`**: Inverted VIX correlation interpretation wording.
- **`correlation_analysis.py:2198-2214`**: Immediately overwrote `safe_haven_analysis["details"]` with contradictory text in `elif safe_haven_pct > 3:`.
- **`correlation_analysis.py:559`**: Passed `primary_symbol=None` to `validate_and_correct_price_data` before falling back to first non-index column.

### Database (`db.py`, `db_favorites.py`)
- Connection leaks in every `db.py` function (no `try/finally`) and every `db_favorites.py` function (`with get_connection() as conn:` commits/rolls back but never closes handles in Python `sqlite3`).
- `db_favorites.get_connection()` omitted `timeout=30`, `PRAGMA foreign_keys = ON`, and `PRAGMA busy_timeout = 30000`.
- `db_favorites.delete_favorite_list` docstring claimed protection for `'My Favorites'` but SQL had no guard.
- `db.py` ran `PRAGMA journal_mode = WAL;` on every connection instead of once in `init_db()`, lacked `os.path.dirname` empty check, had duplicate `get_stock_by_symbol` (line 241 shadowed by 576), and lacked indexes on `analysis_results(stock_id, run_ts)`, `financials(stock_id)`, `favorite_stocks(list_id)`, and `favorite_stocks(list_id, symbol)`.
- `db.py` used deprecated `datetime.utcnow()`.
- **No SQL injection vulnerabilities found** (all queries parameterized).

### Security & OpenAI Integration (`ai_engine.py`)
- Lazy `_client` singleton was not thread-safe.
- Missing explicit `max_retries` and specific handling for `AuthenticationError`, `RateLimitError`, `APITimeoutError`, `APIConnectionError`.
- Raw exception strings returned directly to UI (`ai_engine.py:272`, `analysis_callbacks.py:345`, `main_code.py:743`).
- Unsandboxed third-party iframe in `currency-tab` (`main_code.py:438-446`).
- External news links (`ui_components.py:631-639`) lacked `rel="noopener noreferrer"`.
- Currency symbol map in `ai_engine.py:121` omitted `GBp`/`GBX`/`CAD`/`JPY`.
- Missing AI response caching caused 5 `yfinance` calls + 1 OpenAI API call on every remount of `analysis-tab`.
- No API keys or secrets are hardcoded in source code or logged.

---

## 3. Performance Bottlenecks Identified
1. **Import-time network blocking**: `market_ticker.create_market_ticker()` called 19 sequential `yfinance` requests during import.
2. **Sequential index fetching**: `fetch_market_data()` in `market_ticker.py` and `data_fetchers.py` fetched 19 tickers serially.
3. **20 redundant DataFrame copies**: `data_processors.assign_float_column()` called `df.copy()` on every indicator assignment.
4. **Global socket timeout race**: `news_feed.fetch_single_feed()` mutated process-global `socket.setdefaulttimeout()` across 6 concurrent threads; `as_completed(timeout=30)` aborted without catching `TimeoutError`.
5. **Redundant deserialization & dead computations**: `main_code.update_tab_content_from_store()` parsed all DataFrames and figures on every tab switch (including unused `intraday_data`); `ui_layouts.create_summary_layout()` ran unused `create_stats_card_grid()` and live-network `create_intrinsic_value_card()`; `tab_layouts.render_correlation_tab()` built unused `interpretation_cards`.
6. **Double financials fetch & double card render**: `store_active_financial_data` re-fetched annual financials already in `analysis-data-store`; `update_financial_cards_section` fired twice per period switch.
7. **Repeated AI calls**: `update_ai_insights` lacked caching when switching tabs.

---

## 4. CSS, Frontend & WCAG 2.2 AA Accessibility Findings
- **Invalid CSS**: CamelCase JS property names (`fontSize`, `fontWeight`, `borderRadius`, `marginRight`) in `assets/styles.css:73-106`; unit typo `min-width: 400x;` at line 1001; misplaced `@import` rules at lines 1110–1111 (ignored by browsers); invalid inline `backgroundColor: 'none'` (`ui_layouts.py:110`) and `color: 'none'` (`ui_components.py:1017`).
- **Duplicate/conflicting CSS**: Duplicate `@keyframes` (`glow`, `healthGlow`, `loading`), duplicate `#company-info:not(:empty)` and `.chart-control-card` blocks, overly broad `.custom-dropdown *` wildcard, global `.fas { animation: iconFloat ... }`, unscoped `.dash-header`/`.dash-cell` rules, global Plotly modebar hiding breaking financial modal modebar, GPU-bloating `.financial-mini-chart * { will-change: transform; }`.
- **Responsive layout failures**: Rigid non-wrapping input bar (`ui_layouts.py:356`), non-wrapping Intrinsic Value cards & News Feed rows, `width=6` / `width=4` grids without `xs`/`md`/`lg` breakpoints, fixed-height clipping on `.financial-metric-card` (`280px; overflow: hidden`) and Financial Health cards (`500px; overflow: hidden`), modal chart height mismatch (`800px` container vs `900px` Plotly figure).
- **WCAG 2.2 AA issues**: Missing `<html lang="en">`, missing skip-link and semantic landmarks (`<header>`, `<nav>`, `<main>`), duplicate `<h1>`, skipped heading levels, missing `html_for`/`htmlFor` labels, 75 emoji-only buttons without `aria-label`, `alt` missing on news `html.Img`, `keyboard=False` modal trap on `modal-add-favorite`, severe contrast failures (`#FFFFFF` on `#00FF88` ~1.35:1, `#3742fa` on dark ~1.97:1, `#FFFFFF` on `#28a745` ~3.0:1, `#5b5b5b` on green ~2.71:1, `#666` on news cards ~4.21:1), invisible `:focus` ring on `.dash-filter input:focus`, missing `:focus-visible` styles, non-keyboard-accessible clickable financial card `Div`s, missing `scope="col"` on table headers, missing `aria-live` on dynamic regions, incomplete `prefers-reduced-motion`.
- **WAVE report files**: No exported WAVE reports or screenshots were found in the project directory (noted in `REMAINING_ISSUES.md`).

---

## 5. Dependency Audit
- **`subtitle==2.3`**: Removed from `requirements.txt` (accidental IDE auto-import in `charts.py:4`).
- **Installed versions**: Python 3.13.5, `dash==4.3.0`, `dash-bootstrap-components==2.0.4`, `plotly==6.8.0`, `pandas==3.0.2` (pinned `3.0.3` in `requirements.txt`), `yfinance==1.4.1`, `openai==2.44.0` (not installed locally in this environment? Note: tests mocked `openai` — verify during Docker build), `scipy==1.17.1` (pinned `1.18.0`), `scikit-learn==1.8.0` (pinned `1.9.0`), `pandas-ta==0.4.71b0`.
- **Testing tools**: `pytest`, `ruff`, `mypy`, `bandit` are not pre-installed locally; stdlib `unittest` suite was implemented and runs with zero extra dependencies (also `pytest`-compatible).

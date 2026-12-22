# TEST_REPORT.md

## 1. Automated Unit Test Suite (`tests/`)

Command executed:
```powershell
$env:NUMBA_CACHE_DIR = "$env:TEMP\numba_cache"
python -m unittest discover -s tests -v
```

| Test Module | Tests | Passed | Failed / Errors | Coverage Focus |
|---|---:|---:|---:|---|
| `tests/test_engine_and_indicators.py` | 15 | 15 | 0 | CHOP flat/inf/period=1, ATR empty/NaN, S&R empty, adaptive scoring non-mutation & normalization, Evening Star typo fix, candlestick empty/duplicate-index/Morning+Evening Star validation, divergence chronological sort, UK pence/GBP fix & volume formatting |
| `tests/test_data_and_correlation.py` | 10 | 10 | 0 | `calculate_price_change` zero prev price, in-place `assign_float_column`, `_safe_float` NaN/Inf, YoY negative prior value, `fetch_financial_data` non-double-counted `total_debt`, correlation missing columns, VIX sign wording, zero-vol diversification, mild defensive safe-haven details, `primary_symbol=None` gauge |
| `tests/test_db_and_ai.py` | 6 | 6 | 0 | Isolated temp SQLite DB: WAL mode, new indexes, `upsert_stock`, `'My Favorites'` delete guard, FK cascade delete; mocked `ai_engine`: `GBp` currency, directive sanitizer, sanitized unexpected error, truncated bullet removal |
| `tests/test_app_and_charts.py` | 6 | 6 | 0 | `charts.py` `< 2` assets without `UnboundLocalError`, correlation zero-denom, all-NaN indicator charts; `market_ticker` neutral color & non-blocking import; `news_feed` per-request `requests.get` timeout |
| `tests/test_tab_rendering.py` | 8 | 8 | 0 | Renders & JSON-serializes `render_summary_tab`, `render_financials_tab`, `render_analysis_tab`, `render_charts_tab_optimized`, `render_candlestick_tab`, `render_correlation_tab`, `render_news_tab`, `create_financial_cards_section`, `create_financial_modal`, and `create_high_contrast_metrics_summary` |
| **Total** | **45** | **45** | **0** | **Runtime: 1.271s** |

### Bugs Caught During Testing
1. `db.py` `init_db()` indentation error caught by `tests/test_db_and_ai.py` — immediately fixed and re-verified (6/6 pass).
2. `tests/test_data_and_correlation.py` `FakeTicker` class-body shadowing caught on first run — fixed and re-verified (10/10 pass).
3. `ui_components.py:1005` `KeyError: 'title'` (should be `metric['name']`) caught by `tests/test_tab_rendering.py` — immediately fixed and re-verified (8/8 pass).

---

## 2. Syntax & Compilation Verification
Command executed:
```powershell
python -m py_compile ai_engine.py analysis_callbacks.py analysis_controller.py analysis_engine.py backtest_rq1.py candlestick_logic.py charts.py correlation_analysis.py data_fetchers.py data_processors.py db.py db_favorites.py divergence.py main_code.py market_ticker.py news_feed.py tab_layouts.py ui_components.py ui_layouts.py uk_stock_utils.py
```
- **Result:** `PY_COMPILE_EXIT=0` (all 20 Python modules compile cleanly).

---

## 3. Application Startup & Flask Smoke Test
Command executed with `$env:NUMBA_CACHE_DIR = "$env:TEMP\numba_cache"` using `main_code.server.test_client()`:
- `IMPORT_TIME`: **6.08s** (baseline: failed immediately with `ModuleNotFoundError: No module named 'subtitle'`, and previously made 19 blocking sequential `yfinance` calls at import time)
- `CALLBACK_COUNT`: **62**
- `GET /`: **HTTP 200**
- `GET /_dash-layout`: **HTTP 200**
- `GET /_dash-dependencies`: **HTTP 200**
- `HAS_LANG_EN`: **True**
- `HAS_SKIP_LINK`: **True**
- `NEWS_INTERVAL_COUNT`: **1** (duplicate `news-interval` eliminated)

---

## 4. Performance Measurements
- `calculate_all_indicators` (synthetic 250-bar OHLCV DataFrame, 24 output columns):
  - First call (cold Numba JIT): `5259.5ms`
  - Second call (warm cache): `25.8ms`
- Import time (`main_code` including Dash layout construction): `6.08s` with zero blocking network calls.

---

## 5. Production Database Integrity Verification
Read-only SQLite check on `data/trading_data.db` **before and after** all edits & tests:

| Table | Before Audit | After Remediation | Status |
|---|---:|---:|---|
| `stocks` | 107 | 107 | Preserved |
| `price_series` | 30,274 | 30,274 | Preserved |
| `indicators` | 27,155 | 27,155 | Preserved |
| `financials` | 336 | 336 | Preserved |
| `analysis_results` | 479 | 479 | Preserved |
| `favorites_lists` | 1 | 1 | Preserved |
| `favorites_items` | 0 | 0 | Preserved |
| `ml_features` | 0 | 0 | Preserved |
| `favorite_lists` | 7 | 7 | Preserved |
| `favorite_stocks` | 65 | 65 | Preserved |

---

## 6. Docker Verification Status
- **Dockerfile updated:** Added `ENV NUMBA_CACHE_DIR=/tmp/numba_cache`, `--threads 4` on Gunicorn, and a Python `HEALTHCHECK`.
- **Execution status:** **Not executed in sandbox** — `docker info` returned `Access is denied` on `C:\Users\adita\.docker\config.json` and `permission denied` on `npipe:////./pipe/docker_engine`.
- **Recommended host verification:** Run `docker compose up --build -d`, confirm container health status is `healthy`, open `http://localhost:8080`, verify Favorites persist across `docker compose down && docker compose up -d`.

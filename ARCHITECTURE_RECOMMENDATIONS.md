# ARCHITECTURE_RECOMMENDATIONS.md

## 1. Current Architecture Assessment
The application is a well-scoped modular Dash monolith organized into logical domains (data fetching, technical analysis, correlation analytics, AI insights, SQLite persistence, UI layouts/components, and RSS news). That structure enabled containerization and portability while keeping deployment simple (single container, single SQLite file).

### Key Strengths
- Clear domain boundaries for `ai_engine.py`, `candlestick_logic.py`, `divergence.py`, `analysis_engine.py`, `uk_stock_utils.py`, and `charts.py` (zero internal dependencies).
- Parameterized SQL queries throughout `db.py` and `db_favorites.py`.
- Lazy-loading pattern for heavy charts and tables keeps initial DOM rendering lightweight.
- Portable Docker Compose deployment with persistent `./data` volume.

---

## 2. Structural Weaknesses to Address Later (Incrementally)

### A. Large Monolithic Modules
- `main_code.py` (~2,830 lines), `data_fetchers.py` (~2,340 lines), `correlation_analysis.py` (~2,440 lines), and `ui_components.py` (~2,470 lines) combine multiple concerns.
- **Recommended split (future phase):**
  - Split `main_code.py` callbacks into `callbacks/favorites.py`, `callbacks/charts.py`, `callbacks/financials.py`, `callbacks/navigation.py`.
  - Extract the ~1,100-symbol sector lookup table from `correlation_analysis.py` into a JSON/YAML data file loaded once at startup into a dict (`O(1)` lookup).
  - Split `data_fetchers.py` into `market_data.py`, `financial_statements.py`, `valuation.py`, and `financial_health.py`.

### B. Client-Side `dcc.Store` Bloat
- `analysis-data-store` serializes full DataFrames, Plotly JSON, correlation matrices, and financials into browser memory, then duplicates subsets into 7 additional `dcc.Store` components.
- **Recommended improvement:** Introduce a server-side TTL cache (e.g., in-memory LRU keyed by `session_id + symbol + period`, or Redis if scaling past 1 worker) and store only lightweight metadata + cache key in `dcc.Store`.

### C. Consolidated Favorites & SQLite Schema
- Both legacy (`favorites_lists`, `favorites_items`) and active (`favorite_lists`, `favorite_stocks`) table pairs exist in `trading_data.db`.
- `financials` lacks a `UNIQUE(stock_id, period_label, period_type)` constraint, causing `INSERT OR REPLACE` to append duplicate rows on re-analysis.
- `update_favorites_table` and `delete_stock` duplicate ~220 lines of formatting and live `yfinance` calls.
- **Recommended improvement:**
  1. Extract a shared `build_favorites_table_response(list_id)` helper in `main_code.py` and batch/cache live quotes using `ThreadPoolExecutor` (or reuse `stocks` / `price_series`).
  2. Add a versioned, backed-up migration to deduplicate `financials` and add `UNIQUE(stock_id, period_label, period_type)`.
  3. Add a retention policy (e.g., keep last N runs per stock) for `analysis_results` JSON blobs to prevent unbounded DB growth.

### D. Multi-Timeframe & Valuation Methodology Review
- Align `multi_timeframe_analysis()` with true `1d` / `1wk` / `1mo` bar intervals (and longer lookback windows for `SMA_50`/`SMA_200`/Ichimoku) and validate against `backtest_rq1.py`.
- Revisit `analyze_support_resistance()` breakout/breakdown conditions and `div_score` scaling (`-1/0/+1` vs `1–10`) using empirical backtest results.
- Audit `calculate_intrinsic_value_yfinance()` discount-rate quality adjustment, `momentum_factor` direction, and `dividendYield` unit normalization.

### E. Engineering Tooling & CI
- Add a lightweight `pyproject.toml` configuring `ruff` (lint/format), `pytest`, and `mypy` (gradual typing on new/core modules).
- Add a GitHub Actions workflow running `ruff check`, `python -m unittest discover -s tests`, and `docker build`.
- Adopt `pip-audit` and `bandit` checks periodically; keep `requirements.txt` aligned with the exact versions verified in the Docker image.
- Replace remaining `print()` statements with structured `logging` (`INFO`/`WARNING`/`ERROR`/`DEBUG`).
- Replace the raw `https://stratelligence.ai/#USD` iframe with an optional link or configurable CSP header if third-party embedding ever changes.

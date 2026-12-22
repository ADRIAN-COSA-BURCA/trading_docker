# REMAINING_ISSUES.md

## 1. Deliberate Non-Changes (Preserving Existing Behaviour / Avoiding Speculative Edits)
- **`analysis_controller.py:26-56` (`multi_timeframe_analysis`)**: Calls `perform_analysis(symbol, period)` with daily (`1d`) bars for `'Daily' ('1mo')`, `'Weekly' ('6mo')`, and `'Monthly' ('2y')` rather than native `1d`/`1wk`/`1mo` bar intervals. Changing intervals would materially alter existing MTFA scores and backtest comparability; left unchanged for owner review.
- **`analysis_engine.py:82-93` (`analyze_support_resistance`)**: `supports` is filtered to `s < close` and `resistances` to `r > close`, making `close > nearest_resistance` (score 9) and `close < nearest_support` (score 1) unreachable. Preserved intentionally rather than silently altering scoring thresholds.
- **`analysis_controller.py:219-227` (RSI Divergence scale)**: `div_score` is in `{-1, 0, +1}` while other indicators are on `1–10`. Changing scale alters score totals; documented for owner decision.
- **`correlation_analysis.py:879-1445` (`detect_sector_and_get_minimums`)**: Rebuilds the ~1,100-symbol lookup dict on each call and contains a few duplicate/misclassified tickers (e.g., `POLY.L`, `BKG.L`, `OCDO.L` in `biotechnology`, `financial_technology` `safe_haven_adjustment: +15`). Not refactored in this pass to keep diffs minimal and avoid altering existing sector classifications.
- **`correlation_analysis.py:1690-1752` (`validate_and_correct_price_data`)**: Contains hardcoded price bands for 7 tickers (`RICA.L`, `BP.L`, `CNC`, `B`, `GSK`, `SLB`, `KO`) with inconsistent units. Left unchanged pending owner review.
- **Dead / legacy functions & tables**: Legacy `favorites_lists` / `favorites_items` tables and unused helpers (`create_overall_trend_indicator`, `create_health_error_card`, `UI_STYLES`, `TICKER_STYLES`, unused functions in `tab_layouts.py` and `correlation_analysis.py`) remain in place for safety and backward compatibility.
- **Duplicated favorites table logic in `main_code.py`**: `update_favorites_table` and `delete_stock` duplicate ~220 lines of formatting and yfinance fetching. Consolidating into a shared helper is recommended in `ARCHITECTURE_RECOMMENDATIONS.md`.

## 2. Environment / Tooling Constraints Observed
- **Git branch creation blocked in sandbox**: `git checkout -b audit-maintenance` failed with `Permission denied` on `.git/refs/heads/audit-maintenance.lock`. `.git` was left untouched; all pre-existing uncommitted user changes and untracked files remain intact on `main`.
- **Docker daemon inaccessible in sandbox**: `docker info` returned `Access is denied` on `C:\Users\adita\.docker\config.json` and `permission denied` on `npipe:////./pipe/docker_engine`. Docker build & container startup could not be executed from this sandboxed shell and must be run on the host via `start.bat` or `docker compose up --build -d`.
- **External QA tools not installed**: `pytest`, `ruff`, `mypy`, `bandit`, and `pip-audit` are not installed in the local Python environment. Unit tests were written using stdlib `unittest` (which is also `pytest`-compatible).
- **`requirements.txt` version drift**: Local environment has `pandas==3.0.2`, `scipy==1.17.1`, `scikit-learn==1.8.0` vs pinned `3.0.3`, `1.18.0`, `1.9.0` in `requirements.txt`.
- **`data_fetchers.py:142` (`get_market_status`)**: Emits `DeprecationWarning: datetime.datetime.utcnow() is deprecated` (low priority, non-breaking).
- **`data_fetchers.py:276-634` (`calculate_intrinsic_value_yfinance`)**: Potential sign/unit issues noted in audit (`momentum_factor = 0.7` when quarterly growth > reported growth; `quality_discount_adj = (quality_score - 1) * -0.5`; unnormalized `dividendYield` in percent). Left unchanged pending valuation methodology review because modifying these alters intrinsic value outputs directly.

## 3. WAVE Evaluation Tool Findings (Action Needed From User)
- **No WAVE evaluation reports, screenshots, or exported JSON/HTML results were present in the repository.**
- Proactive WCAG 2.2 AA remediation was completed based on static inspection of `main_code.py`, `ui_layouts.py`, `ui_components.py`, `tab_layouts.py`, and `assets/styles.css` (missing `lang="en"`, missing skip link & landmarks, missing `alt=""`, missing `html_for`/`htmlFor`, 75 emoji-only buttons without `aria-label`, heading hierarchy fixes, severe color contrast fixes, modal Escape trap, `:focus-visible`, `scope="col"`, `aria-live`, `prefers-reduced-motion`).
- **Requested:** Please export or share the WAVE evaluation report (HTML/JSON/CSV or screenshots) after restarting the app so remaining items can be cross-checked 1-to-1 and classified as fixed, remaining, false positive, or manual check.

## 4. Additional Accessibility Items Requiring Manual Browser Verification
- Verify live contrast ratios across dynamically rendered Plotly charts, Bootstrap alerts, and DataTable conditional cells in Chrome/Firefox DevTools.
- Verify keyboard Enter/Space activation on financial metric card wrappers (`role="button"`, `tabIndex=0`) — Dash's `n_clicks` reacts to mouse clicks natively; adding a small clientside callback to trigger `.click()` on Enter/Space is recommended if full keyboard activation is desired.
- Verify a visible Pause/Stop toggle for the scrolling market ticker (WCAG 2.2.2) — currently pauses on `:hover`, `:focus-within`, and `prefers-reduced-motion: reduce`.

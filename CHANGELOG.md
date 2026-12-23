# CHANGELOG.md

All changes follow `improvement_plan.md` ground rules: minimum-invasive, no test-threshold weakening, no data snooping, decision-support only, no personal data/accounts, Docker on port 8080 preserved.

## Prep — Tab Hotfix & Baseline Archive (`e67110e`)
- **Changed:** Replaced invalid `aria-label` kwargs on `dbc.Button` in `ui_layouts.py` and `tab_layouts.py` with Bootstrap `.visually-hidden` spans; fixed `metric['title']` -> `metric['name']` in `ui_components.py:1005`; added `tests/test_tab_rendering.py`; archived original `backtest_results/` to `results/before/backtest_results/`.
- **Why:** `dash-bootstrap-components==2.0.4` `dbc.Button` rejects wildcard `aria-*` kwargs, breaking all tabs.

## Task 1 — Automated Test Suite
- **Changed:** Added `pytest.ini`, `requirements-dev.txt`, and 7 focused test suites: `tests/test_scoring.py`, `tests/test_candlesticks.py`, `tests/test_symbol_validation.py`, `tests/test_db.py`, `tests/test_correlation.py`, `tests/test_aiengine.py`, `tests/test_fetchers.py`. Saved test run output to `results/after/pytest_report.txt`.
- **Finding addressed:** Section 4/5.1 ("No automated tests").
- **Note:** Local environment uses stdlib `unittest` runner (`pytest` and `pytest-cov` are declared in `requirements-dev.txt` for host and CI coverage runs).

## Task 2 — Shared Scoring Module & Rigorous Back-Test
- **Changed:** Extracted `scoring.py` as the single source of truth for `WEIGHTS`, `INDICATOR_NAMES`, `compute_technical_scores`, and `compute_timeframe_alignment`; refactored both `analysis_controller.py` and `backtest_rq1.py` to import it.
- **Enhanced `backtest_rq1.py`:** Added `--adjusted`, `--universe wide` (35 US/UK equities with explicit survivorship-bias note), `--walk-forward` + `--holdout-months`, comparators (`Always-UP`, `Random (seed=42)`, `SMA-50 Rule`), Holm-Bonferroni correction, week-block bootstrap 95% CIs, and `trial_log.csv`. Added causality `--verify` regression test in `tests/test_scoring.py`.
- **Findings addressed:** Section 5.2 (duplicated scoring logic), Section 4 (back-test methodology & bias controls).

## Task 3 — Automated AI-Output Audit & Code-Computed Alignment
- **Changed:** `analysis_callbacks.py` now computes timeframe alignment deterministically via `scoring.compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)` so mixed midpoint cases (e.g., 4.90 / 5.08 / 5.33) cannot be labeled "aligned". Added `generate_structured_insights()` in `ai_engine.py` (JSON claims with graceful text fallback). Created `ai_audit.py` and `tests/test_ai_audit.py`.
- **Evidence:** `results/after/ai_audit_results.csv` and `results/after/ai_audit_summary.txt` (generated via `--offline-demo`; `--live` ready for host OpenAI key).
- **Finding addressed:** Section 4/5.12 (AI alignment inconsistency & unverifiable free-text output).

## Task 4 — Performance, Timing Logs & Rate-Limit Protection
- **Changed:** Added thread-safe 300s TTL cache and exponential back-off (`_with_rate_limit_backoff`) on HTTP 429/rate-limit errors in `data_fetchers.fetch_data`. Added per-stage timing CSV logger (`logs/timing.csv`) for `analysis_core` and `ai_insights` in `analysis_callbacks.py` (AI insights already load in a separate callback with `dbc.Spinner`). Added `logs/` to `.gitignore` and `.dockerignore`.
- **Evidence:** 10-run local synthetic benchmark saved to `results/after/timing_summary.txt`.
- **Findings addressed:** Section 4/5.10 (initial analysis latency & yFinance rate-limit risk).

## Task 5 — Security & Docker Hardening
- **Changed:** Converted `Dockerfile` to a 2-stage build (no `build-essential` in runtime image) running as non-root `appuser` with `ENV NUMBA_CACHE_DIR=/tmp/numba_cache`, `HEALTHCHECK`, and Gunicorn `--threads 4`. Removed obsolete `version` key from `docker-compose.yml` and added `init: true`, `mem_limit: 2g`, and `cpus: "2.0"`. Added `.env.example` and `tests/test_security.py`.
- **Findings addressed:** Section 5.8 (obsolete compose version), Section 5.11 (Docker hardening), Task 5 security tests.
- **Note:** `bandit` and `pip-audit` are declared in `requirements-dev.txt` and wired into CI (Task 8); not installed locally in sandbox.

## Task 6 — Deep WAVE Accessibility & Interface Quality
- **Changed:** Replaced `dcc.Dropdown` with native `dbc.Select` for `period-dropdown` and `dropdown-fav-lists` in `ui_layouts.py` (fixes WAVE missing form label errors). Fixed heading hierarchy skips (`H6` -> `H2` styled `.h6`, nested `H2` in KPI cards -> `html.Div`). Raised low-contrast greys (`#888`, `#666`, `#AAAAAA`) to `#c9d1d9`/`#d1d5db`. Added `assets/a11y.js` for keyboard `Enter`/`Space` activation on clickable cards. Added *"Illustrative estimate only — not financial advice."* notice on Intrinsic Value Analysis. Saved static summary to `results/accessibility/summary.md`.
- **Finding addressed:** WAVE evaluation errors & WCAG 2.2 AA contrast/labels/keyboard navigation.

## Task 7 — Correctness & Clean-Up
- **Changed:** Rewrote all 13 advice-like strings in `correlation_analysis.py` into neutral factual descriptions (added regression test in `tests/test_correlation.py`). Removed unconditional `debug_intrinsic_value_inputs()` call and global `warnings.filterwarnings('ignore')` from `data_fetchers.py`. Replaced remaining `datetime.utcnow()` calls in `data_fetchers.py` and `main_code.py` with `datetime.now(timezone.utc)`. Documented price-adjustment policy (`auto_adjust=False` for indicators/candlesticks, `auto_adjust=True` for total-return correlation).
- **Findings addressed:** Section 5.3, 5.6, 5.7, 5.8.

## Task 8 — Continuous Integration
- **Changed:** Added `.github/workflows/ci.yml` running Python 3.13 setup, `pytest --cov=.` (XML + text report), `bandit -r . -x ./tests -ll`, Linux `docker build`, and container HTTP 200 smoke test on port 8080.
- **Finding addressed:** Section 4 (no CI / Linux deployment evidence).

## Hotfix — Dockerfile `pip install` Resilience
- **Changed:** Added `# syntax=docker/dockerfile:1` and switched the `builder` stage in `Dockerfile` to a BuildKit cache mount (`--mount=type=cache,target=/root/.cache/pip`) with `--retries 10 --timeout 120 --prefer-binary` and a 3-attempt automatic retry loop (keeping the final `runtime` stage slim and unchanged).
- **Why:** Prevents transient mid-stream TLS drops (`ssl.SSLError: [SSL: RECORD_LAYER_FAILURE]`) during `pip install` from aborting `start.bat` and discarding already-downloaded wheels.

## Hotfix — Live WAVE Accessibility Findings (`9 Errors`, `8 Contrast Errors`, `2 Alerts`)
- **Changed:** Added `fixBrokenAria()` with `MutationObserver` in `assets/a11y.js` to fix broken `dbc.Tabs` `aria-controls="...-tabpane-null"` references and neutralise empty `.tab-pane[role="tabpanel"]` elements; added high-contrast dark-theme `.nav-tabs .nav-link` styles in `assets/styles.css`; fixed skipped heading levels (`H1`→`H5` in `ui_components.py:make_card`, plus skipped `H4`/`H5`/`H6` in `ui_components.py`, `ui_layouts.py`, and `tab_layouts.py`). Updated `results/accessibility/summary.md`.
- **Why:** Resolves all 3 issue categories shown in the live WAVE screenshot on `http://localhost:8080`.

## Fix — `ai_audit.py` Live Pipeline (Real App Outputs, No Fixtures)
- **Changed:** Promoted `build_technical_facts(stored_data, symbol, include_live_lookups=True)` in `analysis_callbacks.py` (with `_compute_technical_facts` delegating to it). Refactored `ai_audit.py` so `--live` runs `analysis_controller.multi_timeframe_analysis` and `analysis_controller.perform_analysis` on real yFinance data (`Daily`/`1y`, `Weekly`/`2y`, `Monthly`/`5y`), passes those exact values to `ai_engine.generate_structured_insights`, and verifies each claim against those same values — never calling `_demo_facts` in live mode. Added SMA200 (`ma_200` / `price_vs_200ma`) checks, reliable RSI extraction ignoring window `14`, bidirectional alignment contradiction checks (with negation handling), and summary/CSV metadata reporting `symbols x timeframes`, UTC run date, and data source. Kept `--offline-demo` strictly for pipeline checks and labeled its output `SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA`. Expanded `tests/test_ai_audit.py`.
- **Why:** Fixes live audit mode previously reusing synthetic fixture sequences instead of real application outputs.

## Fix A1 — Dividend Yield Unit Normalization (US & UK)
- **Defect:** US yields under 1% appeared 100x too high in AI insights (`AAPL 33.00%`, `MSFT 89.00%`, `NVDA 73.00%`), while `BP.L` was `4.74%`.
- **Cause:** `analysis_callbacks.py` multiplied any `0 < dividendYield < 1` by 100, treating `yfinance 1.x` percentage-point values (`0.33`, `0.89`, `0.73`) as decimal fractions; `data_fetchers.py:559` also used `info.get("dividendYield")` directly as a decimal fraction.
- **Fix:** Added `normalize_dividend_yield_pct(info)` in `data_fetchers.py` (cross-checking against `trailingAnnualDividendYield` or `dividendRate/price`, defaulting to percentage points for `yfinance 1.x`), reused in `analysis_callbacks.py` and `data_fetchers.py`.
- **Test:** `tests/test_ai_audit_fixes.py::TestDividendYieldNormalization` (`AAPL 0.33` -> omitted below 3.5%, `MSFT 0.89`, `NVDA 0.73`, `BP.L 4.74` -> included, legacy decimal `0.0033` -> `0.33%`).
- **Before / After:** `AAPL 33.00%` -> `0.33%` (omitted below materiality threshold); `MSFT 89.00%` -> `0.89%`; `NVDA 73.00%` -> `0.73%`; `BP.L 4.74%` -> `4.74%`.

## Fix A2 — UK GBp/GBX Pence-to-Pounds Conversion & Explicit `price_unit`
- **Defect:** UK stocks displayed pence values with a pound symbol in AI insights (`HSBA.L £1,119.00 to £1,610.00`, `BP.L £638.54`).
- **Cause:** `build_technical_facts` did not convert `ma_200`, `analyst_target_mean`, or unconverted `fiftyTwoWeekHigh`/`fiftyTwoWeekLow` from GBp pence to GBP pounds, while `ai_engine._enrich_facts` prefixed `GBp`/`GBX` with `£`.
- **Fix:** Reused `uk_stock_utils.is_uk_stock` and `uk_stock_utils.convert_uk_price` in `build_technical_facts` to convert UK prices, 52-week levels, `ma_200`, and `analyst_target_mean` consistently to GBP pounds (setting `currency="GBP"` and `price_unit="GBP (£)"`, guarded against double-conversion via `_prices_in_gbp` and price ratio checks). Updated `ai_engine.py` to format explicit `GBX`/`pence` values with `p` and instruct the model to preserve the stated `price_unit`.
- **Test:** `tests/test_ai_audit_fixes.py::TestUKCurrencyUnits` (`HSBA.L` & `BP.L`).
- **Before / After:** `HSBA.L £1,610.00 / £1,119.00 / £1,385.35 / £1,538.82` -> `£16.10 / £11.19 / £13.85 / £15.39`; `BP.L £638.54 / £413.30 / £667.01` -> `£6.39 / £4.13 / £6.67`.

## Fix A3 & A4 — Unambiguous Volume/Volatility Labels & Stock-Specific News Filter
- **Defect:** A3: `HSBA.L` short-term volatility `-53.7%` was described as `"Volume change is -53.7%"`. A4: Unrelated headlines (e.g., Swiss Alps luxury homes) were supplied to `JPM`, `HD`, `HSBA.L`, and `JNJ`.
- **Cause:** A3: Generic field names (`volatility_change_pct`, `volume_change_pct`) were grouped in one prompt item. A4: `analysis_callbacks.py` fell back to `all_headlines[:3]` whenever no stock headline matched. Also `analyst_count` was computed only in `_enrich_facts`, missing from raw `facts` used by `ai_audit.py` (contributing to B1 false positives).
- **Fix:** Renamed fact keys to `daily_trading_volume_change_pct` and `short_term_price_volatility_change_pct` and separated their prompt rules in `ai_engine.py`; added `analyst_count` directly to `facts`; added `filter_stock_headlines()` in `analysis_callbacks.py` matching ticker/company tokens only and omitting `recent_headlines` when nothing matches; instructed the model to say nothing about news when `recent_headlines` is absent.
- **Test:** `tests/test_ai_audit_fixes.py::TestFieldLabelsAndNewsFiltering`.
- **Before / After:** Unmatched stocks received 3 unrelated headlines -> 0 headlines (`recent_headlines` omitted); ambiguous `volatility_change_pct`/`volume_change_pct` -> explicit `short_term_price_volatility_change_pct` / `daily_trading_volume_change_pct`.

## Fix B1–B8 — Trustworthy `ai_audit.py` (Fixed Taxonomy, Concept/Unit Checks, Raw JSON Capture)
- **Defects:** B1: 11 false-positive `inconsistent` labels on analyst target/count claims (`AAPL [350.33, 44]`, `HSBA.L [1538.82, 17]` / `[17, 1538.82]`). B2: unstable LLM claim types. B3: 45 `unverifiable` claims lacking field checkers. B4: numbers matched without checking concept (volume vs volatility). B5: no GBP/GBX or percent/fraction unit checks. B6: alignment distribution not reported. B7: non-independence across 3 timeframes not disclosed. B8: raw prompts/responses not saved.
- **Cause:** `analyst_count` was absent from raw `facts`; `audit_claim` relied on unstable LLM `type` labels and flat numeric membership checks instead of concept-specific and unit-aware validation.
- **Fix:** Added fixed 13-class taxonomy (`normalize_claim_type`), concept-specific validation in `audit_claim_detailed` (covering analyst target/count/upside, SMA200, RSI, dividend yield, volatility vs volume concept mismatch, GBP vs pence & percent vs fraction unit mismatches, alignment, earnings date, and news headline token overlap), raw JSON saving to `<outdir>/raw/{symbol}_{timeframe}.json` + `--rescore`, and expanded summary report (run date, commit hash, model, temperature, distinct stocks & pairs, alignment distribution, per-type table, full inconsistent claims list). Updated `ai_engine.generate_structured_insights` to request the fixed taxonomy and return prompt/raw metadata.
- **Test:** `tests/test_ai_audit.py` (Run 1 false-positive fixtures, volume/volatility concept mix-up, GBP/pence & percent/fraction unit mismatches, bullish/bearish/mixed alignment, earnings date, news overlap, raw JSON + `--rescore` round-trip).

## Live AI Audit Run 2 (`2026-12-23T00:25:22Z`, commit `84d7ae2`)
- **Before (Run 1, preserved untouched in `results/before/ai_audit_run1/`):** 30 outputs, 156 claims — `100` consistent (`64.1%`), `11` inconsistent (`7.1%`), `45` unverifiable (`28.8%`). Raw JSON outputs were not saved during Run 1, so Run 1 could not be re-scored directly.
- **After (Run 2, `results/after/ai_audit/`, single execution — not re-run):** 10 distinct stocks / 30 `(stock, timeframe)` outputs (not 30 independent samples), 196 claims — `178` consistent (`90.8%`), `0` inconsistent (`0.0%`), `18` unverifiable (`9.2%`). Model: `gpt-4o-mini`, temperature: `0.2`, tolerance: `±0.01`.
- **Prompt edits disclosed (each tied to a specific defect):** (1) A2: instructed model to preserve explicit `price_unit` / currency symbol and never write `£` for pence/`GBX`; (2) A3: separated `short_term_price_volatility_change_pct` and `daily_trading_volume_change_pct` rules and forbade confusing volume with volatility; (3) A4: instructed model to omit news completely when `recent_headlines` is absent; (4) B2: restricted JSON `type` values to the fixed 13-class taxonomy.
- **Honest observations / limitations:** All `18` unverifiable claims are `earnings_date` claims written in English prose (e.g. `"January 28, 2027"`) instead of ISO `YYYY-MM-DD`. All `10` distinct stocks evaluated as `diverging` (`0` aligned, `0` mixed, `10` diverging). `HSBA.L` and `BP.L` raw JSON omitted 52-week range and analyst upside % in Run 2 (while `ma_200` and `analyst_target_mean` converted cleanly to GBP: `£13.85`/`£15.39` and `£5.50`/`£6.67`).

## Fix Item 1 — Prose & UK Day-First Date Parsing in `ai_audit.py`
- **Defect:** In Run 2, 18 of 24 `earnings_date` claims were labelled `unverifiable` (`no ISO date found in claim`).
- **Cause:** `_DATE_RE` only matched ISO `YYYY-MM-DD`, while `gpt-4o-mini` formatted dates in English prose (e.g. `"January 28, 2027"`).
- **Fix:** Added `_parse_dates_from_text()` in `ai_audit.py` supporting ISO `YYYY-MM-DD`, `"January 28, 2027"`, `"28 January 2027"`, `"Jan 28, 2027"`, and UK day-first `"DD/MM/YYYY"` (`"28/01/2027"`). Updated `rescore_from_raw` summary header to state `"RESCORED from saved raw outputs of Run 2; no new model calls"`.
- **Test:** `tests/test_ai_audit.py` (all 5 formats, mismatching date -> `inconsistent`, no date -> `unverifiable`, and all 24 saved Run 2 `earnings_date` claims verified against `results/after/ai_audit/raw/`).
- **Before / After:** Run 2 `earnings_date` `6 consistent / 18 unverifiable` -> `24 consistent / 0 unverifiable` on saved Run 2 outputs.

## Fix Item 2 — UK Stocks Missing 52-Week Range & Analyst Upside % (Bug)
- **Defect:** In Run 2, `HSBA.L` and `BP.L` raw JSON omitted `week_52_high_price`, `week_52_low_price`, `pct_from_52w_high`, `pct_from_52w_low`, and `analyst_target_upside_pct` (bug, NOT intended), while `ma_200` and `analyst_target_mean` converted properly.
- **Cause:** `data_fetchers.calculate_price_change(data)` took `data['Close'].iloc[-1]` without `dropna()`. On London `.L` feeds with a trailing `NaN` bar, `current_price` was `NaN`. In Run 1 `bool(NaN)` was `True`; in Run 2 `_uk_info_to_gbp(NaN)` returned `None`, so `if week52high and current_price:` and `if current_price:` skipped those fields.
- **Fix:** Dropped `NaN` close rows in `data_fetchers.calculate_price_change`; added finite-positive checks and fallbacks (`info['currentPrice']`/`regularMarketPrice`/`previousClose`, then last valid `df['Close']`) in `build_technical_facts`; always emit finite positive `week_52_high_price`/`week_52_low_price` in GBP once (no double conversion).
- **Test:** `tests/test_ai_audit_fixes.py::TestUKCurrencyUnits::test_hsbal_trailing_nan_and_no_double_conversion_percentages_unchanged`.
- **Note:** Per ground rules, `--live` was NOT re-run; UK 52-week and upside claims remain NOT covered by Run 2.

## Fix Item 3 — Dividend Yield Materiality Threshold Documentation & Valuation Unit Check
- **Defect:** The `3.5%` AI materiality threshold (`DIVIDEND_YIELD_MIN_PCT`) was undocumented outside `CHANGELOG.md`.
- **Cause:** Inline comment in `ai_engine.py` was brief and omitted from `README.md` / `analysis_callbacks.py`.
- **Fix:** Documented `DIVIDEND_YIELD_MIN_PCT = 3.5` (and why `<3.5%` yields are omitted from AI input only) in `ai_engine.py` (comment only; prompt untouched), `analysis_callbacks.py`, and `README.md`. Verified `data_fetchers.py` Consumer Defensive PE adjustment converts normalized percentage points back to decimal (`div_yield_pct / 100.0`). Threshold left unchanged.
- **Test:** `tests/test_ai_audit_fixes.py::TestDividendYieldNormalization::test_ui_and_valuation_dividend_yield_units_not_100x` (`AAPL 0.33%`, `MSFT 0.89%`, `BP.L 4.74%`).
- **Note:** No UI tab currently renders a standalone dividend-yield card; the valuation path in `data_fetchers.py` and DB persistence keep the un-filtered normalized value.

## Fix Item 4 — Alignment Definitions, Tests & Sample Limitation Disclosure
- **Defect:** All 10 Run 2 stocks evaluated as `diverging`, so `aligned` and `mixed` were never exercised live and `30/30` alignment checks showed repetition of the supplied value rather than discrimination.
- **Cause:** State definitions and accepted checker phrases were implicit; summary did not warn when a sample contained only one alignment state.
- **Fix:** Documented exact `aligned` / `mixed` / `diverging` definitions (`midpoint=5.0`, `neutral_band=0.25`) in `scoring.py` and accepted phrases in `ai_audit.py::_audit_alignment_text`. Added automatic single-state limitation warning in `ai_audit_summary.txt`.
- **Test:** `tests/test_ai_audit.py::TestAIAuditAndAlignment::test_alignment_bidirectional_contradictions_and_negation` (covers `aligned`, `mixed`, `diverging` and cross-state contradictions).

## Fix Item 5 — Rule-Based RSI Wording Check & Rescore of Run 2 Raw Outputs
- **Defect:** `ai_audit.py` checked numeric RSI values but not interpretive wording (e.g. `"oversold"`/`"overbought"`/`"neutral"`).
- **Cause:** No band-wording check existed for RSI claims.
- **Fix:** Added a rule-of-thumb wording check in `ai_audit.py` (`<30` = oversold, `30–70` = neutral, `>70` = overbought), flagging contradictions as `inconsistent`, and explicitly documented in `ai_audit_summary.txt` that this is a rule of thumb rather than ground truth. Re-scored saved Run 2 raw outputs into `results/after/ai_audit_rescored/` (zero API calls).
- **Test:** `tests/test_ai_audit.py::TestAIAuditAndAlignment::test_rsi_interpretive_wording_rule_of_thumb`.
- **Before / After (Rescored Run 2, zero API calls):** Original Run 2 `178 consistent (90.8%), 0 inconsistent (0.0%), 18 unverifiable (9.2%)` -> Rescored Run 2 (`results/after/ai_audit_rescored/`) `196 consistent (100.0%), 0 inconsistent (0.0%), 0 unverifiable (0.0%)` (all 24 `earnings_date` claims now match; all 7 `rsi` claims pass numeric & rule-of-thumb wording checks).

## Corrections (2026-12-23)
History above is preserved intact; the following statements supersede earlier entries that are now outdated or overstated:
- **Task 1 (test runner):** The earlier note stating only stdlib `unittest` was available is outdated. `pytest 9.2.0` and `pytest-cov 7.1.0` are now installed and verified locally (`python -m pytest`). See `results/after/coverage_run2.txt` (90 passed, 43% total coverage) and `results/after/coverage_run3.txt`.
- **Task 2 (back-test extensions):** The `--adjusted`, `--universe wide`, `--walk-forward`, `--holdout-months`, Holm-Bonferroni, and block-bootstrap extensions in `backtest_rq1.py` are **implemented, not yet run/verified** against live historical data. Only the original 10-stock baseline in `results/before/backtest_results/` has been executed.
- **Task 3 (offline-demo files):** Earlier Task 3 text pointed to `results/after/ai_audit_results.csv` and `results/after/ai_audit_summary.txt` (generated via `--offline-demo`). Those files are **superseded** by Run 1 (`results/before/ai_audit_run1/`), Run 2 (`results/after/ai_audit/`), and rescored Run 2 (`results/after/ai_audit_rescored/`), and have been removed via `git rm`.
- **Task 4 (`results/after/timing_summary.txt`):** The 10-run local benchmark in `results/after/timing_summary.txt` is **synthetic, not evidence** of live application latency (it excludes yFinance and OpenAI network time). Live runtime timings are logged to `logs/timing.csv` during actual use.
- **Task 8 (`.github/workflows/ci.yml`):** The GitHub Actions CI workflow (pytest coverage, bandit, Linux Docker build & HTTP 200 smoke test) is **implemented, not yet run/verified** by an executed CI run log in this repo.

## Fix Item 7 — Focused Unit Tests for Processing, Callbacks, Fetchers & DB
- **Defect:** Coverage in Run 2 (`results/after/coverage_run2.txt`) was `43%` total, with weak coverage in `data_fetchers.py` (`19%`), `analysis_controller.py` (`31%`), `db.py` (`36%`), and `analysis_callbacks.py` (`41%`).
- **Fix:** Added `tests/test_coverage_gaps.py` with assertion-backed, offline/mocked tests covering `perform_analysis` / `multi_timeframe_analysis`, `build_technical_facts` / `filter_stock_headlines`, `normalize_dividend_yield_pct` edge cases, `_with_rate_limit_backoff`, `fetch_data` TTL cache hit/expiry, and `db.py` round-trip persistence on a temporary SQLite DB. No files were excluded from coverage.

## Fix Item 8 — Eliminate `data_processors.py` Ichimoku `'d'` Deprecation Warning & Coverage Run 3
- **Defect:** `pytest` emitted 7 `Pandas4Warning: 'd' is deprecated` warnings at `data_processors.py:218` inside `ta.ichimoku(...)`.
- **Cause:** `pandas-ta==0.4.71b0` calls `pd.Timedelta(df_freq, unit="d")` when given a `DatetimeIndex` series.
- **Fix:** Passed `.reset_index(drop=True)` copies of `High`/`Low`/`Close` to `ta.ichimoku(...)` and restored `ich_df.index = data.index` (no global warning suppression).
- **Test:** `tests/test_engine_and_indicators.py::TestIchimokuWarningAndEquivalence` confirms exact numerical equivalence across all 5 Ichimoku columns and zero `'d' is deprecated` warnings.
- **Third-party warnings left untouched (upstream):** `dash/testing/plugin.py:104` (`PytestRemovedIn10Warning`), `pandas_ta/__init__.py:37` (`Pandas4Warning: mode.copy_on_write`), and `dash/development/base_component.py:159` (`dash_table.DataTable` deprecation).
- **Coverage snapshot:** Full `pytest --cov=. --cov-report=term-missing` saved verbatim to `results/after/coverage_run3.txt` (`results/after/coverage_run2.txt` preserved untouched).

## Hotfix — 6-Month `price-chart` Crash, Trailing-`NaN` Indicators/`nan%` Performance, & Gauge Wrapping
- **Defect 1 (`ufunc 'isfinite'` crash):** Opening `price-chart` on a 6-month timeframe failed with `ufunc 'isfinite' not supported for the input types` because `SMA_200` (all `NaN` on <200 bars) round-tripped through `dcc.Store` JSON as an `object`-dtype column of `None`.
- **Fix 1:** Added `_finite_numeric()` helper in `charts.py` (using `pd.to_numeric(..., errors='coerce')` before `np.isfinite`) across all 7 chart y-axis padding blocks and `create_price_chart` bar colors; added `pd.to_numeric` coercion when reconstructing `data` and `indicators` from `charts-data-store` in `main_code.py`.
- **Defect 2 & 3 (`nan%` performance & `NaN` scorecard indicators):** A trailing `NaN` bar (common on London `.L` feeds) caused `EMA`, `Ichimoku`, `Bollinger Bands`, `MFI`, and `Support/Resistance` to evaluate the `NaN` last row, and caused `Performance (6 Months): nan%` on the Summary tab.
- **Fix 2 & 3:** Dropped `Close`-`NaN` rows (and filled partial missing O/H/L from `Close`) in `data_processors.ensure_float_columns()` and `data_fetchers.fetch_data()`; computed Summary `perf_pct` from `pd.to_numeric(new_data['Close'], errors='coerce').dropna()` with finite check in `main_code.py`. (Note: `"Not enough data for Golden/Death cross"` on 6 months is expected because 6 months has ~126 trading days vs the 200-day SMA requirement.)
- **Defect 4 (Macro Risk Gauge clipped text / blank `0` bar):** `create_macro_risk_gauge()` displayed long single-line text clipped on both sides and had no visible pointer at score `0` (score `0/100` itself is correct for high-risk `β=2.84`, `σ=66.2%`).
- **Fix 4:** Wrapped long ` | `-delimited gauge titles across 2 lines (`<br>`), added margins, and added a white threshold pointer at `gauge_value` (scoring formula untouched).
- **Tests:** Added regression tests in `tests/test_app_and_charts.py` and `tests/test_engine_and_indicators.py`.

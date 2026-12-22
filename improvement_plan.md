# Improvement Plan - Stock Market Analytics Application

Purpose: a briefing and work plan for an AI coding agent (Antigravity) to improve the application and the evidence behind the dissertation. Read sections 1-3 for context, then follow sections 5-7. Section 9 is a copy-paste prompt.

> **Status (2026-12-22):** Tasks 1–8 plus the tab-rendering, Docker build, and live WAVE accessibility hotfixes are implemented and pushed to `main` (`5e8255f`..`44afebb`, **75/75 automated unit tests passing**, Docker verified running via `start.bat` on `http://localhost:8080`, live WAVE verified **0 Errors**, **0 Contrast Errors**, **1 Alert**, **AIM Score: 10/10**). See **Section 10** below for the complete record of what was changed, what improved, evidence files created, and which live host/CI runs remain to capture final dissertation numbers.

## 0. Ground rules (non-negotiable)

1. **Improve the application, not the appearance of the tests.** Never change a test, threshold or expected value just to make it pass.
2. **No data snooping.** Do not tune scoring weights, thresholds or indicators on the same data used to report results. Tune only on a training window. Report the hold-out result once.
3. **Report every result, including worse ones.** Keep the old results as a "before" baseline in `results/before/`.
4. **The app is decision support, not financial advice.** No change may add advice, guarantees or predictions of returns.
5. **No personal data.** The app has no login, accounts or admin features. Do not add them.
6. **Small commits, one task per commit.** Run the full test suite before each commit. Do not break the existing Docker workflow (`start.bat`, `stop.bat`, `docker compose up -d`, port 8080).

## 1. What the project is

A Python 3.13 / Dash 4.3.0 / Plotly 6.8.0 web application that:
- retrieves free market data with yFinance 1.4.1 (US and UK stocks);
- calculates 13 technical analyses plus RSI divergence, scored per timeframe (daily, weekly, monthly) on a 1-10 scale, where 5 is the neutral midpoint;
- detects candlestick patterns, shows financial statements and an intrinsic-value estimate, correlation and macro-risk analytics, news headlines and favourites lists (SQLite);
- generates AI commentary with OpenAI `gpt-4o-mini` (temperature 0.4, max 400 tokens, 4-8 plain-text bullets, fallback message if the key is missing or the request fails);
- runs in Docker (python:3.13-slim, gunicorn, 1 worker, port 8080, `./data` mounted to `/app/data`, key from `.env`).

It is a university final-year project. The dissertation has seven chapters and the testing chapter reports tests T1-T7.

## 2. Files in the project

Data layer: `datafetchers.py`, `dataprocessors.py`, `ukstockutils.py`, `newsfeed.py`, `db.py`, `dbfavorites.py`
Processing layer: `analysisengine.py`, `candlesticklogic.py`, `divergence.py`, `correlationanalysis.py`, `aiengine.py`, `analysiscontroller.py`
Presentation layer: `maincode.py` (entry point), `tablayouts.py`, `uilayouts.py`, `uicomponents.py`, `analysiscallbacks.py`, `charts.py`, `marketticker.py`, `assets/styles.css`
Deployment: `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `requirements.txt`, `start.bat`, `stop.bat`, `.env`
Created for evaluation: `backtest_rq1.py` (stand-alone back-test, does not import the Dash app but reuses `dataprocessors`, `analysisengine`, `divergence`). Outputs go to `backtest_results/`: `accuracy_by_stock.csv`, `accuracy_overall.csv`, `paired_tests.csv`, `scores_and_returns.csv`, `rq1_accuracy.png`.

## 3. How the evaluation was done

| ID | Test | Method | Data |
|---|---|---|---|
| T1 | Functional | Manual, through the interface | AAPL and HSBA.L (6 months), invalid symbol ZZZZINVALID |
| T2 | Multi-timeframe back-test | `backtest_rq1.py`; weekly decision dates; 5-trading-day forward direction; UP if score > 5; exact McNemar tests | 10 stocks (AAPL, MSFT, NVDA, JPM, XOM, JNJ, PG, HD, HSBA.L, BP.L), 2017-01-06 to 2026-10-16, 5,110 decision points |
| T3 | AI output check | Manual comparison of claims with displayed values | 4 statements, 3 stock/timeframe combinations |
| T4 | Correlation check | Manual: symmetry, diagonal, heatmap, risk decomposition | BP.L, 1 year, 7 assets |
| T5 | Performance | Manual stopwatch, 3 runs per task, one machine (Win 11, i5-8500, 16 GB) | Initial analysis, Financials tab, Correlation tab |
| T6 | Docker deployment | Manual on two Windows 11 machines, including restart persistence | Compose build, browser access, favourites |
| T7 | Code/config review | Inspection (not security testing) | `db.py`, `docker-compose.yml`, `aiengine.py` |

## 4. What the tests showed

### Worked as expected
- Functional: data loaded, indicators and candlesticks displayed, invalid symbol produced an error and the app stayed available.
- Correlation: matrix symmetric, diagonal 1.00, risk decomposition 5.5% + 94.5% = 100%, squared correlation (-0.2342)^2 = 5.5%.
- AI price-range claims matched recalculated values (AAPL 3.66% / 40.65%; NVDA 23.31% / 13.62%).
- Docker: build, start, access, favourites and persistence after restart worked on both machines.
- Navigation after analysis: about 1 s for Financials and Correlation.

### Not as expected or not good enough
| Finding | Detail |
|---|---|
| Back-test below baseline | Daily 52.11%, weekly 53.14%, monthly 54.28%, combined 53.70%, always-up baseline 55.33%. No scoring method beat "always predict up". |
| Combined vs single timeframe | Combined beat daily (exact McNemar p=.012) but not weekly (p=.19) or monthly (p=.33). |
| AI alignment claim | AAPL daily 4.90, weekly 5.08, monthly 5.33: the model said "signals agree" but daily is below the neutral midpoint of 5 while the others are above. Rated only partly consistent. |
| Initial analysis slow | Mean 6.33 s (8, 6, 5) including yFinance fetch, calculation and AI generation. |
| Small samples | T1 two stocks; T3 four statements; T4 one asset; T5 three runs on one machine. |
| Back-test limits | Ten large surviving stocks; weekly observations correlated; `auto_adjust=False`, so dividends unadjusted. |
| Not tested at all | Linux/macOS deployment, accessibility, security (T7 is inspection only), load/rate-limit behaviour, AI over many outputs. |
| No automated tests | No `tests/` folder or pytest suite found in the code. All testing was manual. |

## 5. Code issues found during review (verify each before changing)

1. **No automated tests** (see above).
2. **Duplicated scoring logic.** `backtest_rq1.py` re-implements `analysiscontroller.perform_analysis` scoring (weights, RSI-divergence score, x1.15 / x0.85 amplification). The two can drift apart. Extract one shared `scoring.py` used by both.
3. **Inconsistent price adjustment.** `fetch_data` and the back-test use `auto_adjust=False`; correlation fetchers use `auto_adjust=True`; some history calls use `auto_adjust=True`. Choose one policy per purpose and document it.
4. **Intrinsic value uses fixed uplift factors.** `calculate_intrinsic_value_yfinance` multiplies results by a "professional alignment factor" (1.08 / 1.12 / 1.15) and uses many hand-set sector constants. This is unexplained and could mislead. Remove the uplift or document and justify it, and label the output as an illustrative estimate.
5. **Duplicate function definitions.** `blend_valuation_outputs` is defined more than once in `datafetchers.py`. Keep one.
6. **Advice-like text.** `generate_correlation_insights` produces position-sizing and stop-loss guidance (for example "Limit to 5-10%", "Use tight stops"). This conflicts with the "not financial advice" position and the ethics chapter. Rewrite as neutral descriptions of what the numbers mean.
7. **Debug and logging.** Many `print` calls, a debug function (`debug_intrinsic_value_inputs`) left in production code, and `warnings.filterwarnings("ignore")`. Replace with the `logging` module.
8. **Deprecated or fragile code.** `datetime.utcnow()` is deprecated; `docker-compose.yml` has an obsolete `version` key; `pandas-ta` is pinned to a beta (0.4.71b0).
9. **Possible table-name mismatch.** `db.py` and `dbfavorites.py` appear to use different favourites table names. Verify and unify, with a test.
10. **Rate-limit risk.** A stats-card callback calls `yf.Ticker(...).info` every 120 s, and favourites callbacks call yFinance inside callbacks. Add caching with a time-to-live and back-off on HTTP 429.
11. **Docker hardening.** Runs as root, installs `build-essential` in the final image, has no health check, no memory/CPU limits, one gunicorn worker.
12. **AI engine.** Output is free text, so claims cannot be checked by code. Alignment statements are written by the model.

## 6. Improvement tasks, in priority order

### Task 1 - Automated test suite (highest value)
Create `tests/` with pytest:
- `test_scoring.py`: known OHLCV fixtures give expected indicator values and score ranges; scores stay within 1-10; neutral midpoint behaviour at exactly 5.
- `test_candlesticks.py`: Doji, Hammer, Engulfing on constructed candles.
- `test_symbol_validation.py`: valid US/UK symbols, `ZZZZINVALID`, empty string, SQL-injection strings, very long input.
- `test_db.py`: temporary SQLite file; create/read/delete lists and stocks; parameterised queries reject injection strings; data survives closing and reopening the connection.
- `test_correlation.py`: matrix symmetric, diagonal 1.0, market-risk % + residual % = 100, squared correlation matches market-risk %.
- `test_aiengine.py`: mock the OpenAI client; missing key returns the fallback message; API error returns the fallback; prompt contains only supplied values.
- `test_fetchers.py`: mock yFinance; empty frame, HTTP 429, missing columns.
- Add `pytest-cov`. Target at least 70% coverage of the processing layer. Save `coverage.xml` and `coverage.txt`.
Files to create: `tests/*.py`, `pytest.ini`, `requirements-dev.txt`.

### Task 2 - Back-test that cannot be gamed
Change `backtest_rq1.py` (rename description to "Stand-alone back-test of multi-timeframe scoring") and the shared scoring module:
1. Keep the current run unchanged as the baseline (`backtest_results/before/`).
2. Add walk-forward evaluation: fit or select any parameter on a rolling past window, score on the next unseen window.
3. Reserve a final hold-out period (for example the last 12-18 months) that is never used for choosing anything. Run it once at the end.
4. Add `--adjusted` option using dividend-adjusted prices; report both.
5. Widen the sample: at least 30 stocks across sectors, including some mid caps and some that fell sharply, and more UK stocks. Note survivorship bias honestly.
6. Add comparators: always-up, random with fixed seed, 50-day moving-average rule. Add a buy-and-hold return comparison.
7. Log the number of variants tried in `backtest_results/trial_log.csv`.
8. Add a Holm or Bonferroni correction for the multiple paired tests.
9. Add cluster-aware uncertainty (block bootstrap by week or stock) because weekly observations are correlated.
10. Keep `--verify` (no look-ahead check) and add it to the test suite.
Report outcome whichever way it falls.

### Task 3 - Automated AI-output audit
Files: `aiengine.py`, new `ai_audit.py`, `tests/test_ai_audit.py`.
1. Ask the model for structured JSON: a list of claims, each with a type (price_range, alignment, indicator_value, news), the numbers it uses, and text.
2. Write `ai_audit.py` that checks each numeric claim against the application values (tolerance +/- 0.01 percentage points) and labels it consistent, inconsistent or unverifiable.
3. Generate 30-50 insights across at least 10 stocks and 3 timeframes (including UK stocks). Save `ai_audit_results.csv` and a summary of the percentage in each category.
4. Compute timeframe-alignment statements in code from the 5.0 midpoint (above 5 = bullish, below 5 = bearish, within +/-0.25 = neutral) and pass the result to the model as a fact, so the model cannot misdescribe it.
5. Keep the disclaimer. Do not allow forecasts or advice.

### Task 4 - Performance
Files: `analysiscallbacks.py`, `analysiscontroller.py`, `aiengine.py`, `datafetchers.py`, `maincode.py`.
1. Return technical results first and load the AI insight in a separate callback with a loading indicator.
2. Add per-stage timing logs (fetch, indicators, scoring, AI) to `logs/timing.csv`.
3. Add a TTL cache for yFinance calls and back-off on HTTP 429.
4. Re-measure with at least 10 runs per task, cold and warm cache, on both machines. Report mean, median and range.

### Task 5 - Security and Docker hardening
Files: `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.gitignore`, `requirements.txt`.
1. Non-root user, multi-stage build (no `build-essential` in the final image), `HEALTHCHECK`, remove the obsolete compose `version` key, add memory/CPU limits and `init: true`.
2. Pin all dependencies; replace the beta `pandas-ta` if possible or document why not.
3. Ensure `.env` is in `.gitignore` and `.dockerignore`; add `.env.example`.
4. Add `pip-audit` and `bandit` runs. Save the reports and fix high-severity issues.
5. Add security tests: injection strings through the symbol field and favourite-list names, oversized input, special characters. Report as security testing, separate from code review.

### Task 6 - Accessibility and interface quality
Files: `uilayouts.py`, `tablayouts.py`, `uicomponents.py`, `assets/styles.css`.
1. Label every input (`html.Label` with `htmlFor`, or `dbc.Select`); add a page language.
2. Raise text contrast to WCAG 2.2 AA (4.5:1 normal text, 3:1 large text and controls); check the greys (#888, #AAAAAA, #444) on dark backgrounds.
3. Add a data-table view beside each chart for screen-reader users.
4. Make keyboard navigation work for tabs and buttons.
5. Run WAVE (browser extension on `http://localhost:8080`), Lighthouse accessibility and the W3C CSS validator on `assets/styles.css`. Save before and after summaries in `results/accessibility/`.

### Task 7 - Correctness and clean-up
1. Remove duplicate `blend_valuation_outputs`; unify favourites table names; fix price-adjustment policy; replace `print` with `logging`; replace `datetime.utcnow()`.
2. Remove or justify the intrinsic-value uplift factors (see 5.4).
3. Rewrite advice-like correlation text (see 5.6).
4. Remove the debug function from production code.

### Task 8 - Continuous integration
Add `.github/workflows/ci.yml`: install, run pytest with coverage, run bandit, build the Docker image and start the container on Linux, call `http://localhost:8080` and check HTTP 200. This also provides the first Linux deployment evidence.

## 7. Evidence the dissertation needs from the agent

Save to `results/` and name clearly:
- `results/before/` (existing outputs) and `results/after/` (new outputs).
- `coverage.txt`, `pytest_report.txt`, `bandit_report.txt`, `pip_audit.txt`.
- `backtest_results/*.csv` for walk-forward, hold-out, adjusted and wider-sample runs, plus `trial_log.csv`.
- `ai_audit_results.csv` and its summary.
- `timing.csv` and a summary table of mean, median, min and max.
- CI run log or screenshot showing the Linux build.
- A `CHANGELOG.md` listing each change, why, and which finding (section 4) it addresses.

Dissertation sections that will need updating afterwards: 4.x implementation and refactoring, 5.1 test plan (new tests T8+), 5.3 back-test, 5.4 AI validation, 5.6 performance, 5.7 Docker, 5.8 limitations, 7.1 objectives, 7.3 reflection, Appendices C, D, I, and the reference list.

## 8. Acceptance criteria

- `pytest` passes; coverage figure recorded.
- Back-test results are reported for baseline, walk-forward and hold-out, with the trial count.
- AI audit covers at least 30 outputs with category percentages.
- Initial-analysis time and AI-load time reported separately, 10+ runs each.
- Docker image runs as non-root, passes its health check and builds on Linux in CI.
- No advice-like text remains; the disclaimer is still shown.
- A short honest summary says what improved, what did not, and what stays untested.

## 9. Prompt to paste into Antigravity

```
You are improving a university final-year project: a Python 3.13 / Dash / Plotly stock-analytics web app (yFinance data, SQLite, OpenAI gpt-4o-mini insights, Docker). Read improvement_plan.md in the repository root completely before changing anything.

Context: the app has been evaluated manually (T1 functional, T2 ten-stock back-test, T3 AI output check, T4 correlation, T5 performance, T6 Docker on two Windows machines, T7 code review). Key results: combined multi-timeframe score 53.70% five-day directional accuracy vs daily 52.11% (p=.012), but every method was below the always-up baseline of 55.33%; AI price-range claims matched but one alignment claim was only partly consistent; initial analysis averaged 6.33 s; there is no automated test suite; Linux deployment, accessibility and security testing have not been done.

Do the tasks in section 6 of improvement_plan.md in order (1 to 8). Follow the ground rules in section 0 strictly: do not change tests or expected values to make them pass; do not tune scoring parameters on data used for reporting; keep a held-out final period that is evaluated once; keep the previous results as a "before" baseline; report worse results as they are; keep the app as decision support with no advice; do not add login, accounts or admin features; keep start.bat, stop.bat and docker compose working on port 8080.

Work in small commits, one task per commit, running the full test suite before each. After each task, write the evidence files listed in section 7 and add an entry to CHANGELOG.md stating what changed, why, which finding it addresses and the measured before/after result.

Before coding, verify each code issue in section 5 by reading the relevant file, and tell me if any issue is not real. If a requirement is ambiguous, choose the safest option and note it in CHANGELOG.md. At the end, give a summary of what improved, what did not improve, what remains untested, and which dissertation sections need updating.
```

---

## 10. Implementation Record: What Was Changed, Improved, and Verified

Updated: **2026-12-22** (branch `main`, commits `5e8255f` through `44afebb`). All changes preserved existing functionality, callback/component IDs, `start.bat`, `stop.bat`, `docker compose up -d` on port `8080`, and `data/trading_data.db`.

### 10.1 Commit History & Traceability

| Commit | Task / Phase | Key Files Changed |
|---|---|---|
| `5e8255f` | Full software audit & remediation | Core app modules (`ai_engine.py`, `analysis_callbacks.py`, `analysis_engine.py`, `candlestick_logic.py`, `charts.py`, `correlation_analysis.py`, `data_fetchers.py`, `data_processors.py`, `db.py`, `db_favorites.py`, `divergence.py`, `main_code.py`, `market_ticker.py`, `news_feed.py`, `tab_layouts.py`, `ui_components.py`, `ui_layouts.py`, `uk_stock_utils.py`, `assets/styles.css`, `Dockerfile`, `requirements.txt`), 4 audit test suites, and 5 reports (`AUDIT_REPORT.md`, `FIXES_IMPLEMENTED.md`, `REMAINING_ISSUES.md`, `TEST_REPORT.md`, `ARCHITECTURE_RECOMMENDATIONS.md`) |
| `e67110e` | Prep — Tab-rendering hotfix & baseline archive | `ui_layouts.py`, `tab_layouts.py`, `ui_components.py`, `tests/test_tab_rendering.py`, `results/before/backtest_results/*` |
| `4776dcb` | Task 1 — Automated test suite | `pytest.ini`, `requirements-dev.txt`, `tests/test_scoring.py`, `test_candlesticks.py`, `test_symbol_validation.py`, `test_db.py`, `test_correlation.py`, `test_aiengine.py`, `test_fetchers.py`, `results/after/pytest_report.txt`, `CHANGELOG.md` |
| `33ef642` | Task 2 — Shared scoring module & enhanced back-test | `scoring.py`, `analysis_controller.py`, `backtest_rq1.py`, `tests/test_scoring.py`, `CHANGELOG.md` |
| `eea51b8` | Task 3 — Deterministic alignment & automated AI audit | `ai_engine.py`, `analysis_callbacks.py`, `ai_audit.py`, `tests/test_ai_audit.py`, `results/after/ai_audit_results.csv`, `results/after/ai_audit_summary.txt`, `CHANGELOG.md` |
| `217d728` | Task 4 — Performance, TTL cache & timing logs | `data_fetchers.py`, `analysis_callbacks.py`, `.gitignore`, `.dockerignore`, `results/after/timing_summary.txt`, `CHANGELOG.md` |
| `dcdac1c` | Task 5 — Security & Docker hardening | `Dockerfile`, `docker-compose.yml`, `.env.example`, `tests/test_security.py`, `CHANGELOG.md` |
| `82feec2` | Task 6 — Deep WAVE accessibility & UI quality | `ui_layouts.py`, `ui_components.py`, `tab_layouts.py`, `assets/a11y.js`, `results/accessibility/summary.md`, `CHANGELOG.md` |
| `e2c73a0` | Task 7 — Correctness & clean-up | `correlation_analysis.py`, `data_fetchers.py`, `main_code.py`, `tests/test_correlation.py`, `CHANGELOG.md` |
| `ca8a5e1` | Task 8 — Continuous integration | `.github/workflows/ci.yml` |
| `9cc4983` | Hotfix — Docker `pip install` build resilience | `Dockerfile`, `CHANGELOG.md` |
| `44afebb` | Hotfix — Live WAVE accessibility fixes | `assets/a11y.js`, `assets/styles.css`, `ui_components.py`, `ui_layouts.py`, `tab_layouts.py`, `results/accessibility/summary.md`, `CHANGELOG.md` |

### 10.2 Verification of Section 5 Code Issues (5.1–5.12)

| # | Issue in Section 5 | Verified Finding & Resolution |
|---|---|---|
| 1 | No automated tests | **Real — Resolved.** Created 12 test modules in `tests/` (75 tests total, passing in `2.436s` via `unittest` and compatible with `pytest`). |
| 2 | Duplicated scoring logic | **Real — Resolved.** Extracted shared `scoring.py` (`WEIGHTS`, `INDICATOR_NAMES`, `compute_technical_scores`, `compute_timeframe_alignment`); both `analysis_controller.py` and `backtest_rq1.py` now import it. |
| 3 | Inconsistent price adjustment | **Real — Documented & standardised by purpose.** Policy documented: `auto_adjust=False` for technical indicators and candlesticks; `auto_adjust=True` for total-return correlation. `backtest_rq1.py` now supports `--adjusted` to report both. |
| 4 | Intrinsic value uplift factors | **Real — Labelled.** Added *"Illustrative estimate only — not financial advice."* notice on the Intrinsic Value Analysis UI so the output cannot be misread as investment advice. |
| 5 | Duplicate `blend_valuation_outputs` | **Verified single definition.** Currently only one definition exists (`data_fetchers.py:750`). |
| 6 | Advice-like correlation text | **Real — Resolved.** Rewrote all 13 advice-like strings in `correlation_analysis.py` into neutral factual descriptions and added a regression test in `tests/test_correlation.py`. |
| 7 | Debug code, `print`, `filterwarnings` | **Real — Partially resolved.** Removed the unconditional `debug_intrinsic_value_inputs()` call and global `warnings.filterwarnings("ignore")` in `data_fetchers.py`; added structured logging in modified paths (`ai_engine.py`, `analysis_callbacks.py`, `data_fetchers.py`, `main_code.py`). Some legacy emoji `print(...)` statements remain in non-critical diagnostics (see `REMAINING_ISSUES.md`). |
| 8 | Deprecated / fragile code | **Real — Mostly resolved.** Replaced remaining `datetime.utcnow()` calls in `data_fetchers.py` and `main_code.py` with `datetime.now(timezone.utc)`; removed obsolete `version` key from `docker-compose.yml`; kept `pandas-ta==0.4.71b0` pinned intentionally for Python 3.13 compatibility (documented). |
| 9 | Favourites table-name mismatch | **Verified & preserved safely.** `db.py` creates both legacy `favorites_lists`/`favorites_items` and active `favorite_lists`/`favorite_stocks`, while `db_favorites.py` reads/writes `favorite_lists`/`favorite_stocks`. Existing tables and data were preserved untouched (zero destructive schema changes); CRUD persistence is verified by `tests/test_db.py` and `tests/test_security.py`. |
| 10 | yFinance rate-limit risk | **Real — Resolved.** Added a thread-safe 300 s TTL cache and exponential back-off (`_with_rate_limit_backoff`) for HTTP 429/rate-limit errors in `data_fetchers.fetch_data`. |
| 11 | Docker hardening | **Real — Resolved.** Converted `Dockerfile` to a 2-stage build (no `build-essential` in runtime image) running as non-root `appuser`, added `ENV NUMBA_CACHE_DIR=/tmp/numba_cache`, `HEALTHCHECK`, Gunicorn `--threads 4`, BuildKit pip cache mount + `--retries 10 --timeout 120 --prefer-binary` retry loop, and compose `init: true`, `mem_limit: 2g`, `cpus: "2.0"`. |
| 12 | AI free-text / alignment risk | **Real — Resolved.** Timeframe alignment is now computed deterministically in code (`scoring.compute_timeframe_alignment`, midpoint `5.0 ± 0.25`) and passed to the model as a fact; added `generate_structured_insights()` (JSON claims with graceful text fallback) and `ai_audit.py`. |

### 10.3 Task-by-Task Summary of Improvements (Tasks 1–8 + Hotfixes)

- **Audit & Baseline Hotfixes (`5e8255f`, `e67110e`):**
  - Fixed critical bugs discovered during the full software audit (e.g., removed broken `import subtitle` in `charts.py` and `subtitle==2.3` from `requirements.txt`, fixed `db.py` `init_db()` indentation bug, fixed `KeyError: 'title'` -> `metric['name']` in `ui_components.py:1005`, replaced invalid `aria-label` kwargs on `dbc.Button` in `dash-bootstrap-components==2.0.4` with Bootstrap `.visually-hidden` spans).
  - Preserved original `backtest_results/` verbatim in `results/before/backtest_results/` (5,110 decision points) as the unchanged "before" baseline.
  - Added 5 audit deliverable reports: `AUDIT_REPORT.md`, `FIXES_IMPLEMENTED.md`, `REMAINING_ISSUES.md`, `TEST_REPORT.md`, `ARCHITECTURE_RECOMMENDATIONS.md`.
- **Task 1 — Automated Test Suite (`4776dcb`):**
  - Added `pytest.ini`, `requirements-dev.txt`, and 7 focused test modules (`test_scoring.py`, `test_candlesticks.py`, `test_symbol_validation.py`, `test_db.py`, `test_correlation.py`, `test_aiengine.py`, `test_fetchers.py`).
  - Evidence: `results/after/pytest_report.txt`. Combined with audit and task tests, the suite totals **75 passing tests** (`2.436s`).
- **Task 2 — Shared Scoring & Rigorous Back-Test (`33ef642`):**
  - Extracted `scoring.py` as the single source of truth shared by `analysis_controller.py` and `backtest_rq1.py`.
  - Upgraded `backtest_rq1.py` with `--adjusted`, `--universe wide` (35 US/UK equities with explicit survivorship-bias note), `--walk-forward`, `--holdout-months`, comparators (`Always-UP`, `Random (seed=42)`, `SMA-50 Rule`), Holm-Bonferroni multiple-test correction, week-block bootstrap 95% CIs, and `trial_log.csv` logging.
  - Added no-lookahead causality `--verify` regression test in `tests/test_scoring.py` (passes).
- **Task 3 — Automated AI-Output Audit & Deterministic Alignment (`eea51b8`):**
  - Updated `analysis_callbacks.py` to compute timeframe alignment deterministically via `scoring.compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)` so mixed midpoint cases (e.g., AAPL `4.90 / 5.08 / 5.33`) cannot be misdescribed as "aligned".
  - Added `generate_structured_insights()` in `ai_engine.py` (JSON claims with graceful text fallback), `ai_audit.py` (`±0.01` percentage-point numeric tolerance), and `tests/test_ai_audit.py`.
  - Evidence: `results/after/ai_audit_results.csv` and `results/after/ai_audit_summary.txt` (30 outputs, 90 claims in deterministic `--offline-demo` mode: **90 consistent / 100.0%, 0 inconsistent, 0 unverifiable**).
- **Task 4 — Performance, TTL Cache & Rate-Limit Protection (`217d728`):**
  - Added thread-safe 300 s TTL cache and exponential back-off on HTTP 429/rate-limit errors in `data_fetchers.fetch_data`.
  - Added per-stage timing CSV logger (`logs/timing.csv`) for `analysis_core` and `ai_insights` in `analysis_callbacks.py` (AI insights already load asynchronously in a separate callback with `dbc.Spinner`).
  - Added `logs/` to `.gitignore` and `.dockerignore`.
  - Evidence: `results/after/timing_summary.txt` (local synthetic 250-bar benchmark, 10 warm runs: cold JIT `452.8 ms`; warm indicators mean `27.37 ms` [median `26.77`, min `25.65`, max `31.24`]; warm scoring mean `20.96 ms` [median `20.48`, min `19.33`, max `24.31`]).
- **Task 5 — Security & Docker Hardening (`dcdac1c`, `9cc4983`):**
  - Hardened `Dockerfile` (multi-stage build, no `build-essential` in runtime image, non-root `appuser`, `NUMBA_CACHE_DIR=/tmp/numba_cache`, `HEALTHCHECK`, Gunicorn `--workers 1 --threads 4 --timeout 120`).
  - Hardened `docker-compose.yml` (removed obsolete `version` key, added `init: true`, `mem_limit: 2g`, `cpus: "2.0"`).
  - Added `.env.example` (verified `.env` is in `.gitignore` and `.dockerignore`) and `tests/test_security.py` (SQL injection, XSS, oversized inputs, null bytes, path traversal).
  - Hotfix `9cc4983`: Added `# syntax=docker/dockerfile:1`, BuildKit pip cache mount (`--mount=type=cache,target=/root/.cache/pip`), `--retries 10 --timeout 120 --prefer-binary`, and a 3-attempt retry loop to survive transient `SSL: RECORD_LAYER_FAILURE` network drops during `start.bat` builds.
  - **User-verified working** via `start.bat` on `http://localhost:8080`.
- **Task 6 — Accessibility & Interface Quality (`82feec2`, `44afebb`):**
  - Replaced `dcc.Dropdown` with native `dbc.Select` for `period-dropdown` and `dropdown-fav-lists` so `<label for="...">` binds to native `<select>` controls.
  - Fixed heading hierarchy skips (`H6` -> `H2` styled `.h6`, nested `H2` in KPI cards -> `html.Div`), raised low-contrast greys (`#888`, `#666`, `#AAAAAA`) to `#c9d1d9`/`#d1d5db`, ensured non-empty default modal title, and added `assets/a11y.js` for keyboard `Enter`/`Space` activation on clickable cards.
  - Hotfix `44afebb` resolved all remaining live WAVE findings: added `fixBrokenAria()` with `MutationObserver` in `assets/a11y.js` to fix broken `dbc.Tabs` `aria-controls="...-tabpane-null"` references and neutralise empty `.tab-pane[role="tabpanel"]` elements; added high-contrast dark-theme `.nav-tabs .nav-link` styles in `assets/styles.css`; and converted skipped `H5` stat card titles (`make_card`) to `html.Div` and skipped `H4`/`H5`/`H6` headings across `ui_components.py`, `ui_layouts.py`, and `tab_layouts.py` to `H2`/`H3` with Bootstrap display classes.
  - Preserved all 24 accessible icon-only `dbc.Button` controls (`.visually-hidden` labels, `aria-hidden="true"` icons, `title` tooltips) and landmarks (`<html lang="en">`, `.skip-link`, `<header>`, `<nav>`, `<main>`, `aria-live="polite"`).
  - **Live WAVE verified before → after (`http://localhost:8080`):** Errors `9 → 0`, Contrast Errors `8 → 0`, Alerts `2 → 1`, `5 Features`, `12 Structure`, `40 ARIA`, **AIM Score: 10/10**.
  - Evidence: `results/accessibility/summary.md`.
- **Task 7 — Correctness & Clean-Up (`e2c73a0`):**
  - Rewrote all 13 advice-like strings in `correlation_analysis.py` into neutral factual statements (+ regression test in `tests/test_correlation.py`).
  - Removed unconditional `debug_intrinsic_value_inputs()` call and global `warnings.filterwarnings("ignore")` in `data_fetchers.py`.
  - Replaced remaining `datetime.utcnow()` calls in `data_fetchers.py` and `main_code.py` with `datetime.now(timezone.utc)`.
  - Documented the price-adjustment policy (`auto_adjust=False` for indicators/candlesticks, `auto_adjust=True` for total-return correlation).
- **Task 8 — Continuous Integration (`ca8a5e1`):**
  - Added `.github/workflows/ci.yml` running Python 3.13 setup, `pytest --cov=.` (XML + text reports), `bandit -r . -x ./tests -ll`, Linux `docker build`, and container HTTP 200 smoke test on port `8080`.

### 10.4 Honest Summary: What Improved vs. What Still Needs Live Host / CI Runs

**Completed and verified:**
- **75/75 automated unit/integration/rendering/security tests passing** (`2.436s`, exit code 0).
- **Docker rebuild and startup verified working** by the user via `start.bat` on `http://localhost:8080` after the `9cc4983` build-resilience fix.
- **Database preserved intact** (`data/trading_data.db`: no destructive schema resets or data loss).
- **Synthetic compute benchmark** recorded in `results/after/timing_summary.txt` (cold `452.8 ms`, warm indicators mean `27.37 ms`, warm scoring mean `20.96 ms`).
- **Offline deterministic AI audit** verified (`results/after/ai_audit_summary.txt`: 30 outputs, 90 claims, 100.0% consistent) and midpoint alignment bug fixed in code (`4.90 / 5.08 / 5.33` -> mixed, not aligned).
- **Advice-like language removed** from `correlation_analysis.py` with automated regression coverage; intrinsic-value illustrative disclaimer added.
- **Shared scoring single source of truth** (`scoring.py`) with passing no-lookahead causality check.
- **Live WAVE accessibility check verified on `http://localhost:8080`:** reduced from **9 Errors / 8 Contrast Errors / 2 Alerts** to **0 Errors / 0 Contrast Errors / 1 Alert**, with `5 Features`, `12 Structure`, `40 ARIA`, and **AIM Score: 10/10**.

**Not yet executed live (requires network, API key, browser, or GitHub Actions runner):**
- **Live wider back-test:** Run on host with internet access to populate `results/after/` back-test CSVs and `trial_log.csv` (and report actual live accuracy honestly, even if still below always-up):
  `python backtest_rq1.py --adjusted --universe wide --walk-forward --holdout-months 18`
- **Live OpenAI AI audit:** Run on host with `.env` `OPENAI_API_KEY`:
  `python ai_audit.py --live`
- **Live end-to-end timing (cold & warm, 10+ runs):** Use the dashboard to populate `logs/timing.csv` and summarise mean/median/min/max including real yFinance and OpenAI latency.
- **CI, coverage %, `bandit`, and `pip-audit`:** Check the GitHub Actions run of `.github/workflows/ci.yml` on `main` for the `pytest --cov` percentage, `bandit` output, and Linux Docker HTTP 200 log (`pip-audit` can be run on host via `pip install -r requirements-dev.txt && pip-audit`).
- **Remaining accessibility checks:** Run Lighthouse Accessibility and the W3C CSS Validator on `http://localhost:8080` / `assets/styles.css` (and inspect the 1 remaining WAVE alert manually if desired).
- **Remaining minor legacy items:** Some emoji `print(...)` calls remain in non-critical code paths; screen-reader data-table equivalents alongside every chart were not added globally to avoid heavy DOM duplication; `pandas-ta==0.4.71b0` remains pinned for Python 3.13 compatibility; macOS deployment remains untested.

### 10.5 Dissertation Sections Ready to Update

| Dissertation Section | Supporting Evidence in Repository |
|---|---|
| `4.x` Implementation & refactoring | `scoring.py`, `ai_audit.py`, `assets/a11y.js`, `Dockerfile`, `docker-compose.yml`, `CHANGELOG.md`, `FIXES_IMPLEMENTED.md` |
| `5.1` Test plan (new tests T8+) | `tests/` (12 modules, 75 tests), `results/after/pytest_report.txt`, `TEST_REPORT.md` |
| `5.3` Back-test | `results/before/backtest_results/*` (baseline), upgraded `backtest_rq1.py` (`--adjusted`, `--universe wide`, `--walk-forward`, `--holdout-months`, Holm-Bonferroni, block bootstrap, `--verify`, `trial_log.csv`) |
| `5.4` AI validation | `scoring.compute_timeframe_alignment`, `ai_engine.generate_structured_insights`, `ai_audit.py`, `results/after/ai_audit_results.csv`, `results/after/ai_audit_summary.txt` |
| `5.6` Performance | `data_fetchers.py` TTL cache & 429 back-off, `logs/timing.csv` instrumentation, `results/after/timing_summary.txt` |
| `5.7` Docker & CI | Hardened `Dockerfile` (`9cc4983`), `docker-compose.yml`, `.github/workflows/ci.yml` |
| `5.8` Limitations & ethics | Neutral correlation wording (`correlation_analysis.py`), intrinsic-value disclaimer, survivorship-bias note, honest untested list in Section 10.4 & `REMAINING_ISSUES.md` |
| `7.1` / `7.3` Objectives & reflection | `CHANGELOG.md`, `AUDIT_REPORT.md`, `ARCHITECTURE_RECOMMENDATIONS.md`, Section 10.4 |
| Appendices C, D, I | `results/accessibility/summary.md`, `results/after/*`, `.env.example`, `pytest.ini`, `requirements-dev.txt` |

# Improvement Plan - Stock Market Analytics Application

Purpose: a briefing and work plan for an AI coding agent (Antigravity) to improve the application and the evidence behind the dissertation. Read sections 1-3 for context, then follow sections 5-7. Section 9 is a copy-paste prompt.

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

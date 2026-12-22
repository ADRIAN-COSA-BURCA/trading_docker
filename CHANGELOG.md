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

# Results Directory Inventory

This file lists what each folder under `results/` contains and distinguishes **authoritative evidence** from **superseded or synthetic** files.

## Authoritative Evidence

| Path | Description | Status |
|---|---|---|
| `results/before/backtest_results/` | Original 10-stock baseline back-test (`accuracy_by_stock.csv`, `accuracy_overall.csv`, `paired_tests.csv`, `scores_and_returns.csv`; 5,110 decision points) | **Authoritative baseline** (do not edit) |
| `results/before/ai_audit_run1/` | Live AI audit **Run 1** (`2026-12-23T00:03:01Z`, 30 outputs, 156 claims: 100 consistent, 11 inconsistent, 45 unverifiable). Raw JSON was not saved during Run 1. | **Authoritative Run 1 baseline** (do not edit) |
| `results/after/ai_audit/` | Live AI audit **Run 2** (`2026-12-23T00:25:22Z`, commit `84d7ae2`, `gpt-4o-mini`, temp `0.2`, 10 distinct stocks / 30 outputs, 196 claims: 178 consistent, 0 inconsistent, 18 unverifiable) plus 30 raw prompt/response JSON files in `raw/`. *Note: UK 52-week range and analyst upside % were omitted in Run 2 due to the trailing-NaN bug fixed afterward in Item 2.* | **Authoritative single live Run 2** (do not edit) |
| `results/after/ai_audit_rescored/` | Deterministic `--rescore` of Run 2's saved raw JSON (`raw/`) using the prose/UK date parser (Item 1) and RSI wording rule-of-thumb check (Item 5); **no new API calls**. 196 consistent (100.0%), 0 inconsistent, 0 unverifiable. | **Authoritative rescored Run 2** |
| `results/after/coverage_run2.txt` | Full pytest + coverage report prior to review-defect closure (`90 passed, 10 warnings`, `43%` total coverage) | **Authoritative before-closure coverage** (do not edit) |
| `results/after/coverage_run3.txt` | Full pytest + coverage report after Items 1–8 (including new focused tests and Ichimoku `'d'` warning fix) | **Authoritative post-closure coverage** |
| `results/accessibility/summary.md` | Live WAVE accessibility before/after results (`9 -> 0` Errors, `8 -> 0` Contrast Errors, `2 -> 1` Alert, AIM Score `10/10`) | **Authoritative live WAVE summary** |

## Synthetic / Non-Evidence / Superseded Files

| Path | Description | Status |
|---|---|---|
| `results/after/timing_summary.txt` | 10-run local synthetic 250-bar benchmark (excludes live yFinance & OpenAI latency) | **Synthetic — NOT live performance evidence** |
| `results/after/pytest_report.txt` | Early stdlib `unittest` output from Task 1 (before `pytest-cov` was installed) | **Superseded** by `coverage_run2.txt` / `coverage_run3.txt` |
| `results/after/coverage.txt` | Earlier coverage snapshot prior to `coverage_run2.txt` | **Superseded** by `coverage_run2.txt` / `coverage_run3.txt` |
| `results/after/ai_audit_results.csv`, `results/after/ai_audit_summary.txt` | Stale top-level `--offline-demo` outputs | **Removed via `git rm`** (superseded by `results/after/ai_audit/` and `results/after/ai_audit_rescored/`) |

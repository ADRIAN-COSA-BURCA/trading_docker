"""
backtest_rq1.py  -  Stand-alone back-test of multi-timeframe scoring.

Reuses the shared scoring module (scoring.py) and indicator maths
(data_processors.calculate_all_indicators) so live and evaluated scoring
cannot drift apart.

Survivorship bias note:
    Even the wider 30+ stock universe consists of listed equities available in
    yFinance today and therefore retains survivorship bias; delisted or
    bankrupt names are not included. Results must be interpreted with this
    limitation explicitly disclosed.
"""
import argparse
import csv
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_processors import calculate_all_indicators, ensure_float_columns
from scoring import INDICATOR_NAMES, WEIGHTS, compute_technical_scores

# --------------------------------------------------------------------------- config
TICKERS = ["AAPL", "MSFT", "NVDA", "JPM", "XOM", "JNJ", "PG", "HD", "HSBA.L", "BP.L"]
WIDE_TICKERS = [
    # US large & mid-cap across sectors (incl. drawdowns)
    "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "INTC", "PYPL",
    "JPM", "BAC", "C", "WFC",
    "XOM", "CVX", "SLB",
    "JNJ", "PFE", "MRK", "BMY",
    "PG", "KO", "HD", "NKE", "BA", "DIS", "T",
    # UK FTSE 100 / 250 (.L)
    "HSBA.L", "BP.L", "SHEL.L", "AZN.L", "ULVR.L", "VOD.L", "BARC.L", "LLOY.L", "TSCO.L",
]
DOWNLOAD_START = "2000-01-01"
TEST_START = "2017-01-01"
TEST_END = "2026-10-30"
HORIZON = 5
LOOKBACK_BARS = 300
MIN_BARS = 60
BANDS = [0.0, 0.25, 0.5]
SCORE_COLS = ["Daily", "Weekly", "Monthly", "Combined"]
NAMES = INDICATOR_NAMES
OHLCV = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
USE_ADAPTIVE = False
AUTO_ADJUST = False


# --------------------------------------------------------------------------- data
def download(symbol, start, end, auto_adjust=False):
    import yfinance as yf
    df = yf.download(symbol, start=start, end=end, progress=False, group_by="ticker", auto_adjust=auto_adjust)
    if isinstance(df.columns, pd.MultiIndex):
        df = df[symbol] if symbol in df.columns.get_level_values(0) else df.droplevel(-1, axis=1)
    return clean(df)


def clean(df):
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.index = pd.DatetimeIndex(df.index).tz_localize(None)
    return df.dropna(subset=["Close"]).sort_index()


def synthetic(symbol, start, end, seed):
    rng = np.random.default_rng(abs(hash(symbol)) % (2 ** 32) + seed)
    idx = pd.bdate_range(start, end)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, len(idx))))
    spread = np.abs(rng.normal(0, 0.006, len(idx))) * close
    open_ = close * (1 + rng.normal(0, 0.003, len(idx)))
    return pd.DataFrame({"Open": open_, "High": np.maximum(open_, close) + spread,
                         "Low": np.minimum(open_, close) - spread, "Close": close,
                         "Volume": rng.integers(1_000_000, 5_000_000, len(idx)).astype(float)}, index=idx)


# --------------------------------------------------------------------------- scoring
def score_window(data, ind):
    """Uses shared scoring.compute_technical_scores (single source of truth)."""
    res = compute_technical_scores(data, ind, use_adaptive=USE_ADAPTIVE)
    total = res["total_score"]
    return None if pd.isna(total) else float(total), len(data) < 200


class Frame:
    """One timeframe: complete bars, their indicators, and the last trading day in each bar."""
    def __init__(self, bars, last_day):
        self.data = ensure_float_columns(bars)
        self.ind = calculate_all_indicators(self.data)
        self.last_day = pd.DatetimeIndex(last_day).values

    def score_at(self, t):
        n = int(np.searchsorted(self.last_day, np.datetime64(t), side="right"))
        if n < MIN_BARS:
            return None
        lo = max(0, n - LOOKBACK_BARS)
        return score_window(self.data.iloc[lo:n], self.ind.iloc[lo:n])


def month_rule():
    try:
        pd.Timestamp("2020-01-31").to_period("M").asfreq("M")
        pd.date_range("2020-01-01", periods=2, freq="ME")
        return "ME"
    except Exception:
        return "M"


def build_frames(daily):
    frames = {"Daily": Frame(daily, daily.index)}
    idx = daily.index.to_series()
    for name, rule in (("Weekly", "W-FRI"), ("Monthly", month_rule())):
        bars = daily.resample(rule).agg(OHLCV).dropna(subset=["Close"])
        last = idx.resample(rule).last().reindex(bars.index)
        frames[name] = Frame(bars, last)
    return frames


def decision_dates(daily, start, end):
    idx = daily.index[(daily.index >= start) & (daily.index <= end)]
    s = idx.to_series()
    return list(s.groupby(idx.to_period("W-FRI")).last())


# --------------------------------------------------------------------------- statistics
def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def called(df, col, band):
    return df[(df[col].sub(5).abs() > band) & (df["fwd_ret"] != 0)]


def correct(df, col):
    return (df[col] > 5) == (df["fwd_ret"] > 0)


def accuracy_table(df, band):
    rows, total = [], len(df[df["fwd_ret"] != 0])
    for col in SCORE_COLS:
        d = called(df, col, band)
        k, n = int(correct(d, col).sum()), len(d)
        lo, hi = wilson(k, n)
        up_base = float((d["fwd_ret"] > 0).mean()) if n else float("nan")
        rows.append({"Method": col, "Band": band, "Calls": n, "Coverage %": round(100 * n / total, 1) if total else np.nan,
                     "Accuracy %": round(100 * k / n, 2) if n else np.nan,
                     "CI95 low": round(100 * lo, 2), "CI95 high": round(100 * hi, 2),
                     "Always-UP % (same calls)": round(100 * up_base, 2)})
    return pd.DataFrame(rows)


def holm_bonferroni(p_values):
    """Apply Holm-Bonferroni step-down correction to a list of p-values."""
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda x: (1.0 if pd.isna(x[1]) else x[1]))
    adjusted = [float("nan")] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        if pd.isna(p):
            continue
        adj = min(1.0, (m - rank) * float(p))
        running_max = max(running_max, adj)
        adjusted[orig_idx] = round(running_max, 4)
    return adjusted


def week_block_bootstrap_ci(df, col, band=0.0, n_boot=500, seed=42):
    """Cluster-aware 95% CI via bootstrap resampling by decision date (week)."""
    d = called(df, col, band)
    if d.empty:
        return (float("nan"), float("nan"))
    hits = correct(d, col).astype(float)
    by_week = hits.groupby(d["date"]).agg(["sum", "count"])
    sums = by_week["sum"].values
    cnts = by_week["count"].values
    k = len(sums)
    if k < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, k, size=(n_boot, k))
    boot_acc = sums[idx].sum(axis=1) / np.maximum(cnts[idx].sum(axis=1), 1)
    lo, hi = np.percentile(boot_acc * 100.0, [2.5, 97.5])
    return round(float(lo), 2), round(float(hi), 2)


def log_trial(out_dir, record):
    """Append trial metadata to trial_log.csv to prevent selective reporting."""
    path = Path(out_dir) / "trial_log.csv"
    exists = path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(record.keys()))
        if not exists:
            writer.writeheader()
        writer.writerow(record)


def compute_comparators(df, seed=42):
    """Compute Always-UP, Random (fixed seed), SMA-50 rule, and Buy-and-Hold stats."""
    d = df[df["fwd_ret"] != 0].copy()
    if d.empty:
        return pd.DataFrame()
    rng = np.random.default_rng(seed)
    rand_up = rng.integers(0, 2, size=len(d)) == 1
    actual_up = d["fwd_ret"] > 0
    rows = [
        {"Comparator": "Always-UP", "Accuracy %": round(100 * actual_up.mean(), 2), "Mean Fwd Ret %": round(100 * d["fwd_ret"].mean(), 4)},
        {"Comparator": "Random (seed=42)", "Accuracy %": round(100 * (rand_up == actual_up).mean(), 2), "Mean Fwd Ret %": round(100 * d.loc[rand_up, "fwd_ret"].mean(), 4)},
    ]
    if "above_sma50" in d.columns:
        sma_hit = (d["above_sma50"] == actual_up).mean()
        sma_ret = d.loc[d["above_sma50"], "fwd_ret"].mean()
        rows.append({"Comparator": "SMA-50 Rule", "Accuracy %": round(100 * sma_hit, 2), "Mean Fwd Ret %": round(100 * sma_ret, 4)})
    return pd.DataFrame(rows)


def paired_tests(df, band):
    from scipy.stats import binomtest
    rows = []
    for other in ["Daily", "Weekly", "Monthly"]:
        d = df[(df["Combined"].sub(5).abs() > band) & (df[other].sub(5).abs() > band) & (df["fwd_ret"] != 0)]
        a, b = correct(d, "Combined"), correct(d, other)
        x, y = int((a & ~b).sum()), int((~a & b).sum())
        p = binomtest(x, x + y, 0.5).pvalue if x + y else float("nan")
        rows.append({"Comparison": f"Combined vs {other}", "Band": band, "Common calls": len(d),
                     "Combined acc %": round(100 * a.mean(), 2) if len(d) else np.nan,
                     f"{other} acc %": round(100 * b.mean(), 2) if len(d) else np.nan,
                     "Only Combined right": x, "Only other right": y, "McNemar exact p": round(p, 4)})
    d = called(df, "Combined", band)
    a = correct(d, "Combined")
    up = d["fwd_ret"] > 0
    x, y = int((a & ~up).sum()), int((~a & up).sum())
    p = binomtest(x, x + y, 0.5).pvalue if x + y else float("nan")
    rows.append({"Comparison": "Combined vs Always-UP", "Band": band, "Common calls": len(d),
                 "Combined acc %": round(100 * a.mean(), 2) if len(d) else np.nan,
                 "Always-UP acc %": round(100 * up.mean(), 2) if len(d) else np.nan,
                 "Only Combined right": x, "Only other right": y, "McNemar exact p": round(p, 4)})
    out_df = pd.DataFrame(rows)
    out_df["Holm-Bonferroni p"] = holm_bonferroni(out_df["McNemar exact p"].tolist())
    return out_df


# --------------------------------------------------------------------------- causality check
def verify_causality(symbol, daily, frames, dates, n=3):
    picks = [dates[i] for i in np.linspace(len(dates) // 4, len(dates) - 2, n).astype(int)]
    print(f"\n[verify] {symbol}: recomputing on truncated data (no future bars available)")
    ok = True
    for t in picks:
        trunc = daily.loc[:t]
        d_ind = calculate_all_indicators(ensure_float_columns(trunc))
        lo = max(0, len(trunc) - LOOKBACK_BARS)
        a = score_window(trunc.iloc[lo:], d_ind.iloc[lo:])[0]
        b = frames["Daily"].score_at(t)[0]
        wk = trunc.resample("W-FRI").agg(OHLCV).dropna(subset=["Close"])
        w_ind = calculate_all_indicators(ensure_float_columns(wk))
        lo = max(0, len(wk) - LOOKBACK_BARS)
        wa = score_window(wk.iloc[lo:], w_ind.iloc[lo:])[0]
        wb = frames["Weekly"].score_at(t)[0]
        same = abs(a - b) < 1e-9 and abs(wa - wb) < 1e-9
        ok &= same
        print(f"  {t.date()}  daily {a:.2f} vs {b:.2f} | weekly {wa:.2f} vs {wb:.2f} -> {'OK' if same else 'MISMATCH'}")
    print("[verify] RESULT:", "PASS - sliced scores equal truncated recomputation" if ok else "FAIL - investigate")
    return ok


# --------------------------------------------------------------------------- main
def main():
    global LOOKBACK_BARS, HORIZON, USE_ADAPTIVE, AUTO_ADJUST
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", nargs="*", default=None)
    ap.add_argument("--universe", choices=["default", "wide"], default="default")
    ap.add_argument("--download-start", default=DOWNLOAD_START)
    ap.add_argument("--test-start", default=TEST_START)
    ap.add_argument("--test-end", default=TEST_END)
    ap.add_argument("--horizon", type=int, default=HORIZON)
    ap.add_argument("--lookback", type=int, default=LOOKBACK_BARS)
    ap.add_argument("--holdout-months", type=int, default=18, help="final hold-out period reserved for single evaluation")
    ap.add_argument("--walk-forward", action="store_true", help="report expanding walk-forward vs final hold-out split")
    ap.add_argument("--adjusted", action="store_true", help="use dividend-adjusted OHLCV (auto_adjust=True)")
    ap.add_argument("--adaptive", action="store_true", help="apply adaptive weights via scoring.py")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--synthetic", action="store_true", help="random data, pipeline check ONLY")
    ap.add_argument("--max-tickers", type=int, default=None)
    ap.add_argument("--outdir", default="backtest_results")
    a = ap.parse_args()
    LOOKBACK_BARS, HORIZON, USE_ADAPTIVE, AUTO_ADJUST = a.lookback, a.horizon, a.adaptive, a.adjusted
    base_tickers = a.tickers if a.tickers is not None else (WIDE_TICKERS if a.universe == "wide" else TICKERS)
    tickers = base_tickers[: a.max_tickers] if a.max_tickers else base_tickers
    out = Path(a.outdir + ("_SYNTHETIC" if a.synthetic else ""))
    out.mkdir(exist_ok=True)
    if a.synthetic:
        print("*** SYNTHETIC DATA - results are meaningless and must NOT be reported ***")

    rows, diag = [], []
    t_start, t_end = pd.Timestamp(a.test_start), pd.Timestamp(a.test_end)
    for i, sym in enumerate(tickers):
        t0 = time.time()
        daily = synthetic(sym, a.download_start, a.test_end, i) if a.synthetic else download(sym, a.download_start, a.test_end, auto_adjust=AUTO_ADJUST)
        if len(daily) < 500:
            print(f"{sym}: insufficient data ({len(daily)} rows) - skipped")
            continue
        frames = build_frames(daily)
        dates = decision_dates(daily, t_start, t_end)
        if a.verify and not a.synthetic or (a.verify and i == 0):
            verify_causality(sym, daily, frames, dates)
        close = daily["Close"].values
        sma50 = daily["Close"].rolling(50).mean().values
        pos_map = {d: p for p, d in enumerate(daily.index)}
        used = 0
        for t in dates:
            p = pos_map[t]
            if p + HORIZON >= len(daily):
                continue
            res = {k: frames[k].score_at(t) for k in ("Daily", "Weekly", "Monthly")}
            if any(v is None or v[0] is None for v in res.values()):
                continue
            sc = {k: v[0] for k, v in res.items()}
            above_sma50 = bool(close[p] > sma50[p]) if np.isfinite(sma50[p]) else False
            rows.append({"symbol": sym, "date": t, **sc, "Combined": round(np.mean(list(sc.values())), 4),
                         "above_sma50": above_sma50,
                         "fwd_ret": close[p + HORIZON] / close[p] - 1})
            diag.append({"symbol": sym, **{f"{k}_gd_neutral": v[1] for k, v in res.items()}})
            used += 1
        print(f"{sym}: {used} decision dates scored in {time.time() - t0:.0f}s")

    df = pd.DataFrame(rows)
    if df.empty:
        print("No results.")
        return
    df.to_csv(out / "scores_and_returns.csv", index=False)
    dg = pd.DataFrame(diag)
    neutral = dg.drop(columns="symbol").mean().mul(100).round(1)
    print("\nGolden/Death Cross neutral fallback (<200 bars in window), % of evaluations:\n", neutral.to_string())

    print(f"\nSample: {df['symbol'].nunique()} stocks, {len(df)} weekly decision points, "
          f"{df['date'].min().date()} to {df['date'].max().date()}, horizon {HORIZON} trading days, "
          f"auto_adjust={AUTO_ADJUST}, adaptive={USE_ADAPTIVE}")
    print(f"Base rate of UP moves: {100 * (df['fwd_ret'] > 0).mean():.1f}%")
    acc = pd.concat([accuracy_table(df, b) for b in BANDS])
    pair = pd.concat([paired_tests(df, b) for b in BANDS])
    by_stock = pd.concat([accuracy_table(df[df.symbol == s], 0.0).assign(symbol=s) for s in df.symbol.unique()])
    comparators = compute_comparators(df)

    # Week-block bootstrap CIs for band 0.0
    boot_rows = []
    for col in SCORE_COLS:
        blo, bhi = week_block_bootstrap_ci(df, col, band=0.0)
        boot_rows.append({"Method": col, "Week-Block Boot 95% low": blo, "Week-Block Boot 95% high": bhi})
    boot_df = pd.DataFrame(boot_rows)

    acc.to_csv(out / "accuracy_overall.csv", index=False)
    pair.to_csv(out / "paired_tests.csv", index=False)
    by_stock.to_csv(out / "accuracy_by_stock.csv", index=False)
    comparators.to_csv(out / "comparators.csv", index=False)
    boot_df.to_csv(out / "bootstrap_ci.csv", index=False)

    if a.walk_forward:
        cutoff = df["date"].max() - pd.DateOffset(months=a.holdout_months)
        dev_df = df[df["date"] <= cutoff]
        holdout_df = df[df["date"] > cutoff]
        if not dev_df.empty:
            accuracy_table(dev_df, 0.0).assign(Split="Walk-Forward Dev").to_csv(out / "walk_forward_dev.csv", index=False)
        if not holdout_df.empty:
            accuracy_table(holdout_df, 0.0).assign(Split="Hold-Out").to_csv(out / "holdout_results.csv", index=False)
        print(f"\nWalk-forward cutoff: {cutoff.date()} (dev={len(dev_df)}, holdout={len(holdout_df)})")

    log_trial(out, {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "universe": a.universe,
        "n_tickers": df["symbol"].nunique(),
        "n_rows": len(df),
        "auto_adjust": AUTO_ADJUST,
        "adaptive": USE_ADAPTIVE,
        "horizon": HORIZON,
        "lookback": LOOKBACK_BARS,
        "synthetic": a.synthetic,
    })

    print("\nOVERALL ACCURACY\n", acc.to_string(index=False))
    print("\nCOMPARATORS\n", comparators.to_string(index=False))
    print("\nWEEK-BLOCK BOOTSTRAP 95% CI\n", boot_df.to_string(index=False))
    print("\nPAIRED TESTS (McNemar exact + Holm-Bonferroni)\n", pair.to_string(index=False))
    print("\nBY STOCK (band 0)\n", by_stock.pivot(index="symbol", columns="Method", values="Accuracy %").to_string())
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        t = acc[acc.Band == 0.0]
        err = [t["Accuracy %"] - t["CI95 low"], t["CI95 high"] - t["Accuracy %"]]
        plt.figure(figsize=(6, 4))
        plt.bar(t["Method"], t["Accuracy %"], yerr=err, capsize=5)
        plt.axhline(100 * (df["fwd_ret"] > 0).mean(), ls="--", c="grey", label="Always-UP")
        plt.ylim(40, 65); plt.ylabel("Five-day directional accuracy (%)"); plt.legend(); plt.tight_layout()
        plt.savefig(out / "rq1_accuracy.png", dpi=200)
    except Exception as e:
        print("chart skipped:", e)
    print(f"\nFiles written to: {out.resolve()}")


if __name__ == "__main__":
    main()

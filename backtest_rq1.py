"""
backtest_rq1.py  -  Stand-alone back-test for RQ1 (does NOT modify or import the Dash app).

Question tested
    Does combining Daily, Weekly and Monthly technical scores give higher five-day
    directional accuracy than any single timeframe, for a fixed sample of stocks
    over a fixed historical window?

How it reuses the application
    The indicator maths (data_processors.calculate_all_indicators), the 13 analysis
    functions (analysis_engine) and the RSI-divergence detector are imported unchanged.
    The scoring block replicates analysis_controller.perform_analysis: weights, RSI
    divergence score, bull/bear amplification (x1.15 / x0.85).

Method (fixed BEFORE looking at results)
    * Decision dates : last trading day of each week -> forward windows do not overlap.
    * Daily score    : daily bars up to the decision date.
    * Weekly score   : completed weekly bars (W-FRI) up to the decision date.
    * Monthly score  : completed monthly bars up to the decision date.
    * Combined score : equal-weight mean of the three scores (pre-specified rule).
    * Prediction     : UP if score > 5 (neutral mid-point), DOWN if score < 5.
                       Optional neutral band: no call if |score - 5| <= band.
    * Outcome        : sign of the close-to-close return over the next HORIZON trading days.
    * No look-ahead  : each score uses only bars completed on or before the decision date.
      Indicators are causal, so they are computed once and sliced; --verify proves this
      by recomputing on truncated data for a few dates.

Run
    python backtest_rq1.py --verify
    python backtest_rq1.py --synthetic --max-tickers 2 --test-start 2022-01-01   (pipeline check only)
"""
import argparse
import math
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_processors import calculate_all_indicators, ensure_float_columns
from divergence import detect_all_divergences
from analysis_engine import (
    analyze_golden_death_cross, analyze_ema, analyze_ichimoku, analyze_bollinger_bands,
    analyze_rsi, analyze_macd, analyze_price_trend, analyze_aroon, analyze_mfi,
    analyze_stochastic, analyze_support_resistance, analyze_atr, analyze_choppiness,
    adaptive_scoring_with_chop,
)

# --------------------------------------------------------------------------- config
TICKERS = ["AAPL", "MSFT", "NVDA", "JPM", "XOM", "JNJ", "PG", "HD", "HSBA.L", "BP.L"]
DOWNLOAD_START = "2000-01-01"
TEST_START = "2017-01-01"
TEST_END = "2026-10-30"
HORIZON = 5
LOOKBACK_BARS = 300
MIN_BARS = 60
BANDS = [0.0, 0.25, 0.5]
SCORE_COLS = ["Daily", "Weekly", "Monthly", "Combined"]

WEIGHTS = {
    "Golden/Death Cross": 0.052, "EMA": 0.190, "Ichimoku": 0.147, "MACD": 0.113,
    "Support/Resistance": 0.103, "Bollinger Bands": 0.079, "RSI": 0.061, "Price Trend": 0.052,
    "Choppiness Index": 0.065, "Aroon": 0.035, "MFI": 0.017, "Stochastic": 0.017,
    "ATR": 0.045, "RSI Divergence": 0.036,
}
NAMES = [
    "Golden/Death Cross", "EMA", "Ichimoku", "Bollinger Bands", "RSI", "MACD", "Price Trend",
    "Aroon", "MFI", "Stochastic", "Support/Resistance", "ATR", "RSI Divergence", "Choppiness Index",
]
OHLCV = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
USE_ADAPTIVE = False


# --------------------------------------------------------------------------- data
def download(symbol, start, end):
    import yfinance as yf
    df = yf.download(symbol, start=start, end=end, progress=False, group_by="ticker", auto_adjust=False)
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
    """Replicates analysis_controller.perform_analysis scoring for one window."""
    s = {
        "Golden/Death Cross": analyze_golden_death_cross(data)[0],
        "EMA": analyze_ema(ind, data)[0],
        "Ichimoku": analyze_ichimoku(ind, data)[0],
        "Bollinger Bands": analyze_bollinger_bands(data, ind)[0],
        "RSI": analyze_rsi(ind, data)[0],
        "MACD": analyze_macd(ind)[0],
        "Price Trend": analyze_price_trend(data)[0],
        "Aroon": analyze_aroon(ind)[0],
        "MFI": analyze_mfi(ind)[0],
        "Stochastic": analyze_stochastic(ind)[0],
        "Support/Resistance": analyze_support_resistance(data)[0],
        "ATR": analyze_atr(ind)[0],
        "Choppiness Index": analyze_choppiness(ind)[0],
    }
    try:
        dv = pd.DataFrame(index=data.index)
        dv["Close"] = data["Close"]
        dv["RSI_14"] = ind["RSI_14"]
        divs = detect_all_divergences(dv.dropna(), lookback=0, order=5)
        s["RSI Divergence"] = 0 if not divs else (1 if divs[-1]["divergence_type"] == "Bullish" else -1)
    except Exception:
        s["RSI Divergence"] = 0
    scores = [s[n] for n in NAMES]
    weights = [WEIGHTS[n] for n in NAMES]
    if USE_ADAPTIVE:
        adj = adaptive_scoring_with_chop(ind, scores, dict(WEIGHTS))
        weights = [adj[n] for n in NAMES]
    total = round(sum(round(a * b, 2) for a, b in zip(scores, weights)), 2)
    try:
        last = lambda c: ind[c].iloc[-1]
        bull = sum([
            last("EMA_short") > last("EMA_long") and last("EMA_short") - ind["EMA_short"].iloc[-8] > 0,
            last("MACD") > last("MACDs"),
            data["Close"].iloc[-1] > max(last("ICHIMOKU_SPANA"), last("ICHIMOKU_SPANB")),
            last("AROONU_25") > 70 and last("AROOND_25") < 30,
        ])
        bear = sum([
            last("EMA_short") < last("EMA_long") and last("EMA_short") - ind["EMA_short"].iloc[-8] < 0,
            last("MACD") < last("MACDs"),
            data["Close"].iloc[-1] < min(last("ICHIMOKU_SPANA"), last("ICHIMOKU_SPANB")),
            last("AROONU_25") < 30 and last("AROOND_25") > 70,
        ])
        if bull >= 3:
            total = round(total * 1.15, 2)
        elif bear >= 3:
            total = round(total * 0.85, 2)
    except Exception:
        pass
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
    return pd.DataFrame(rows)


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
    global LOOKBACK_BARS, HORIZON, USE_ADAPTIVE
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", nargs="*", default=TICKERS)
    ap.add_argument("--download-start", default=DOWNLOAD_START)
    ap.add_argument("--test-start", default=TEST_START)
    ap.add_argument("--test-end", default=TEST_END)
    ap.add_argument("--horizon", type=int, default=HORIZON)
    ap.add_argument("--lookback", type=int, default=LOOKBACK_BARS)
    ap.add_argument("--adaptive", action="store_true", help="apply adaptive weights (not used by the app's displayed score)")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--synthetic", action="store_true", help="random data, pipeline check ONLY")
    ap.add_argument("--max-tickers", type=int, default=None)
    ap.add_argument("--outdir", default="backtest_results")
    a = ap.parse_args()
    LOOKBACK_BARS, HORIZON, USE_ADAPTIVE = a.lookback, a.horizon, a.adaptive
    tickers = a.tickers[: a.max_tickers] if a.max_tickers else a.tickers
    out = Path(a.outdir + ("_SYNTHETIC" if a.synthetic else ""))
    out.mkdir(exist_ok=True)
    if a.synthetic:
        print("*** SYNTHETIC DATA - results are meaningless and must NOT be reported ***")

    rows, diag = [], []
    t_start, t_end = pd.Timestamp(a.test_start), pd.Timestamp(a.test_end)
    for i, sym in enumerate(tickers):
        t0 = time.time()
        daily = synthetic(sym, a.download_start, a.test_end, i) if a.synthetic else download(sym, a.download_start, a.test_end)
        if len(daily) < 500:
            print(f"{sym}: insufficient data ({len(daily)} rows) - skipped")
            continue
        frames = build_frames(daily)
        dates = decision_dates(daily, t_start, t_end)
        if a.verify and not a.synthetic or (a.verify and i == 0):
            verify_causality(sym, daily, frames, dates)
        close = daily["Close"].values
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
            rows.append({"symbol": sym, "date": t, **sc, "Combined": round(np.mean(list(sc.values())), 4),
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
          f"{df['date'].min().date()} to {df['date'].max().date()}, horizon {HORIZON} trading days")
    print(f"Base rate of UP moves: {100 * (df['fwd_ret'] > 0).mean():.1f}%")
    acc = pd.concat([accuracy_table(df, b) for b in BANDS])
    pair = pd.concat([paired_tests(df, b) for b in BANDS])
    by_stock = pd.concat([accuracy_table(df[df.symbol == s], 0.0).assign(symbol=s) for s in df.symbol.unique()])
    acc.to_csv(out / "accuracy_overall.csv", index=False)
    pair.to_csv(out / "paired_tests.csv", index=False)
    by_stock.to_csv(out / "accuracy_by_stock.csv", index=False)
    print("\nOVERALL ACCURACY\n", acc.to_string(index=False))
    print("\nPAIRED TESTS (McNemar exact)\n", pair.to_string(index=False))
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

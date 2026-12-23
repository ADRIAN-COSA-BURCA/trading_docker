"""
ai_audit.py — Automated audit of structured AI claims against ground-truth
application values (tolerance ±0.01 percentage points).

Usage:
    python ai_audit.py --live           # runs real analysis pipeline on yFinance + OpenAI API
    python ai_audit.py --offline-demo   # SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA
"""

import argparse
import csv
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import ai_engine
from scoring import compute_timeframe_alignment

logger = logging.getLogger(__name__)

STOCKS = ["AAPL", "MSFT", "NVDA", "JPM", "XOM", "JNJ", "PG", "HD", "HSBA.L", "BP.L"]
# Periods chosen so each timeframe has >=200 trading days for SMA200 / ma_200 calculation.
TIMEFRAME_PERIODS: List[Tuple[str, str]] = [
    ("Daily", "1y"),
    ("Weekly", "2y"),
    ("Monthly", "5y"),
]
TIMEFRAMES = [tf for tf, _ in TIMEFRAME_PERIODS]
TOLERANCE = 0.01

DEMO_DATA_SOURCE = "SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA"
LIVE_DATA_SOURCE = "yFinance + analysis_controller.perform_analysis / multi_timeframe_analysis"

_MA200_RE = re.compile(r"\b(200[\s-]*day|sma\s*200|ma[\s_]*200|200[\s-]*ma)\b", re.IGNORECASE)
_RSI_RE = re.compile(r"\brsi\b", re.IGNORECASE)
_RSI_WINDOW_RE = re.compile(r"\b(?:rsi\s*[\(\-]\s*14\s*\)?|14[\s-]*(?:day|period|bar)\s*rsi)\b", re.IGNORECASE)
_RSI_VALUE_RE = re.compile(
    r"\brsi(?:\s*[\(\-\s]?\s*14\s*\)?)?\s*(?:is|at|of|stands at|reads|reading|near|=|:)?\s*(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_WINDOW_TOKEN_RE = re.compile(
    r"\b(?:52[\s-]*week|52w|200[\s-]*day|sma\s*200|ma[\s_]*200|200[\s-]*ma|14[\s-]*(?:day|period|bar)|rsi\s*\(\s*14\s*\)|rsi[\s-]*14)\b",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")

_NEGATED_AGREE_RE = re.compile(
    r"\b(do not agree|don't agree|does not agree|doesn't agree|not agree|not in agreement|disagree|not aligned|aren't aligned|are not aligned|isn't aligned|is not aligned)\b",
    re.IGNORECASE,
)
_POSITIVE_AGREE_RE = re.compile(
    r"\b(agree|agrees|agreed|aligned|in sync|same direction|unanimous)\b",
    re.IGNORECASE,
)
_MIXED_RE = re.compile(
    r"\b(mixed|diverg\w*|conflict\w*|split|no directional)\b",
    re.IGNORECASE,
)


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _collect_reference_numbers(facts: Dict[str, Any]) -> List[float]:
    nums: List[float] = []
    for v in (facts or {}).values():
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)):
            nums.append(float(v))
        elif isinstance(v, dict):
            for dv in v.values():
                if _is_number(dv):
                    nums.append(float(dv))
    return nums


def _extract_numbers_from_text(text: str) -> List[float]:
    cleaned = _WINDOW_TOKEN_RE.sub(" ", text or "")
    vals: List[float] = []
    for m in _NUMBER_RE.findall(cleaned):
        try:
            vals.append(float(m.replace(",", "")))
        except ValueError:
            continue
    return vals


def _extract_rsi_values(claim: Dict[str, Any]) -> List[float]:
    """Extract RSI reading(s) reliably while ignoring the window period 14."""
    text = str(claim.get("text") or "")
    has_rsi_window = bool(_RSI_WINDOW_RE.search(text))

    text_vals: List[float] = []
    for m in _RSI_VALUE_RE.findall(text):
        try:
            val = float(m)
        except ValueError:
            continue
        # Guard against regex capturing the window 14 itself when no reading follows
        if has_rsi_window and abs(val - 14.0) < 1e-9 and re.search(r"\brsi\s*[\(\-]?\s*14\s*\)?\s*$", text, re.IGNORECASE):
            continue
        text_vals.append(val)

    raw_nums = [float(x) for x in (claim.get("numbers") or []) if _is_number(x)]
    if raw_nums:
        if has_rsi_window:
            filtered = [n for n in raw_nums if abs(n - 14.0) > 1e-9]
            if filtered:
                return filtered
            if text_vals:
                return text_vals
        return raw_nums

    if text_vals:
        return text_vals

    return _extract_numbers_from_text(text)


def _audit_alignment_claim(text: str, facts: Dict[str, Any]) -> str:
    expected = (facts.get("mtfa_alignment") or "").lower()
    if not expected:
        return "unverifiable"

    text_low = text.lower()
    has_negated_agree = bool(_NEGATED_AGREE_RE.search(text_low))
    scrubbed = _NEGATED_AGREE_RE.sub(" ", text_low)
    has_positive_agree = bool(_POSITIVE_AGREE_RE.search(scrubbed))
    has_mixed = bool(_MIXED_RE.search(text_low))

    claims_non_aligned = has_mixed or has_negated_agree
    claims_aligned = has_positive_agree and not claims_non_aligned

    if expected == "aligned":
        if claims_non_aligned:
            return "inconsistent"
        if claims_aligned:
            return "consistent"
        return "unverifiable"

    if expected in ("mixed", "diverging"):
        if claims_aligned:
            return "inconsistent"
        if claims_non_aligned:
            return "consistent"
        return "unverifiable"

    return "unverifiable"


def _audit_ma200_claim(claim: Dict[str, Any], facts: Dict[str, Any], tolerance: float) -> str:
    ma_200 = facts.get("ma_200")
    if not _is_number(ma_200):
        ma_200 = facts.get("sma_200")
    expected_dir = (facts.get("price_vs_200ma") or "").lower()

    if not _is_number(ma_200) and not expected_dir:
        return "unverifiable"

    text = str(claim.get("text") or "")
    text_low = text.lower()
    has_above = bool(re.search(r"\babove\b", text_low))
    has_below = bool(re.search(r"\bbelow\b", text_low))

    verified_any = False

    # Direction check against price_vs_200ma
    if expected_dir in ("above", "below") and (has_above or has_below):
        if has_above and has_below:
            return "inconsistent"
        claimed_dir = "above" if has_above else "below"
        if claimed_dir != expected_dir:
            return "inconsistent"
        verified_any = True

    # Numeric SMA200 value check (ignoring window integer 200)
    raw_nums = [float(x) for x in (claim.get("numbers") or []) if _is_number(x)]
    if raw_nums:
        claimed_vals = [n for n in raw_nums if not (abs(n - 200.0) < 1e-9 and _MA200_RE.search(text))]
    else:
        claimed_vals = _extract_numbers_from_text(text)

    if claimed_vals:
        if not _is_number(ma_200):
            return "unverifiable"
        target = float(ma_200)
        for val in claimed_vals:
            if abs(val - target) > tolerance:
                return "inconsistent"
        verified_any = True

    return "consistent" if verified_any else "unverifiable"


def audit_claim(claim: Dict[str, Any], facts: Dict[str, Any], tolerance: float = TOLERANCE) -> str:
    """Label a structured claim consistent, inconsistent, or unverifiable."""
    ctype = (claim.get("type") or "").lower()
    text = str(claim.get("text") or "")
    text_low = text.lower()

    # 1. Alignment claims (explicit type or clear alignment language without MA/RSI focus)
    is_alignment_text = bool(
        _NEGATED_AGREE_RE.search(text_low)
        or _POSITIVE_AGREE_RE.search(text_low)
        or _MIXED_RE.search(text_low)
    )
    if ctype == "alignment" or (ctype != "news" and is_alignment_text and not _MA200_RE.search(text) and not _RSI_RE.search(text)):
        return _audit_alignment_claim(text, facts)

    # 2. 200-day moving average / SMA200 claims
    if ctype in ("moving_average", "ma_200", "sma_200") or _MA200_RE.search(text):
        return _audit_ma200_claim(claim, facts, tolerance)

    # 3. RSI claims with reliable extraction (ignoring the 14-period window)
    if ctype == "rsi" or _RSI_RE.search(text):
        actual_rsi = facts.get("rsi")
        if not _is_number(actual_rsi):
            return "unverifiable"
        claimed_rsi = _extract_rsi_values(claim)
        if not claimed_rsi:
            return "unverifiable"
        for val in claimed_rsi:
            if abs(val - float(actual_rsi)) > tolerance:
                return "inconsistent"
        return "consistent"

    # 4. General numeric claims (price_range, indicator_value, etc.)
    claimed_nums = [float(x) for x in (claim.get("numbers") or []) if _is_number(x)]
    if not claimed_nums:
        claimed_nums = _extract_numbers_from_text(text)
    if not claimed_nums:
        return "unverifiable"

    ref_nums = _collect_reference_numbers(facts)
    if not ref_nums:
        return "unverifiable"

    pct_high = facts.get("pct_from_52w_high")
    says_below_high = bool(
        re.search(r"\b(below|down|off|under|from (?:its |the )?52[\s-]*week high)\b", text_low)
    )
    says_above_high = bool(re.search(r"\babove (?:its |the )?52[\s-]*week high\b", text_low))

    for num in claimed_nums:
        matched = any(abs(num - ref) <= tolerance for ref in ref_nums)
        if not matched and _is_number(pct_high) and float(pct_high) < 0:
            if says_above_high and abs(num - abs(float(pct_high))) <= tolerance:
                return "inconsistent"
            if says_below_high and not says_above_high and abs(num - abs(float(pct_high))) <= tolerance:
                matched = True
        if not matched:
            return "inconsistent"
    return "consistent"


def _demo_facts(symbol: str, tf: str, i: int) -> Dict[str, Any]:
    """Synthetic fixture facts used ONLY in --offline-demo pipeline checks."""
    daily_sc = round(4.6 + (i % 5) * 0.25, 2)
    weekly_sc = round(5.05 + (i % 4) * 0.2, 2)
    monthly_sc = round(5.25 + (i % 3) * 0.3, 2)
    scores = {"Daily": daily_sc, "Weekly": weekly_sc, "Monthly": monthly_sc}
    al = compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)
    ma200 = round(100.0 + (i % 6) * 12.5, 2)
    return {
        "sector": "Energy" if symbol in ("XOM", "BP.L") else "Technology",
        "currency": "GBP" if symbol.endswith(".L") else "USD",
        "pct_from_52w_high": round(-5.0 - (i % 7) * 2.1, 2),
        "pct_from_52w_low": round(12.0 + (i % 6) * 4.5, 2),
        "rsi": round(40.0 + (i % 8) * 3.5, 1),
        "ma_200": ma200,
        "price_vs_200ma": "above" if i % 2 == 0 else "below",
        "mtfa_scores": scores,
        "mtfa_alignment": al["alignment"],
        "mtfa_alignment_summary": al["summary"],
        "timeframe": tf,
    }


def _build_live_facts(
    symbol: str,
    timeframe: str,
    period: str,
    mtfa_data: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Run the real application analysis pipeline and build verified AI facts."""
    from analysis_callbacks import build_technical_facts
    from analysis_controller import perform_analysis
    from uk_stock_utils import convert_uk_price, is_uk_stock

    result = perform_analysis(symbol, period)
    if not (isinstance(result, tuple) and len(result) == 13 and result[0] is not None):
        logger.warning("Live perform_analysis failed for %s (%s / %s).", symbol, timeframe, period)
        return None

    (data, indicators, _summary_data, _explanations_data, _company_name,
     _total_score, _candlestick_data, _rsi_fig, current_price, _change_percent,
     _market_open, company_info_dict, _intraday_data) = result

    info = dict(company_info_dict or {})
    if is_uk_stock(symbol) and info:
        if current_price and current_price > 50:
            current_price = convert_uk_price(current_price)
            for field in (
                "currentPrice", "previousClose", "dayHigh", "dayLow",
                "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
            ):
                if info.get(field) is not None and info[field] > 50:
                    info[field] = convert_uk_price(info[field])

    stored_data = {
        "data_df": data.to_dict("records") if hasattr(data, "to_dict") else [],
        "data_df_index": data.index.strftime("%Y-%m-%d %H:%M:%S").tolist() if hasattr(data, "index") else [],
        "indicators_df": indicators.to_dict("records") if hasattr(indicators, "to_dict") else [],
        "company_info_dict": info,
        "current_price": current_price,
        "mtfa_data": mtfa_data or {},
    }

    facts = build_technical_facts(stored_data, symbol, include_live_lookups=True)
    facts["timeframe"] = timeframe
    facts["period"] = period
    return facts


def run_audit(
    mode: str = "offline-demo",
    outdir: str = "results/after",
    stocks: Optional[List[str]] = None,
) -> Dict[str, Any]:
    symbols = list(stocks) if stocks is not None else list(STOCKS)
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)

    run_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data_source = LIVE_DATA_SOURCE if mode == "live" else DEMO_DATA_SOURCE

    rows: List[Dict[str, Any]] = []
    counts = {"consistent": 0, "inconsistent": 0, "unverifiable": 0}
    completed_outputs = 0
    failed_outputs = 0

    idx = 0
    for sym in symbols:
        mtfa_data: Dict[str, Any] = {}
        if mode == "live":
            from analysis_controller import multi_timeframe_analysis
            try:
                mtfa_data = multi_timeframe_analysis(sym) or {}
            except Exception as e:
                logger.warning("multi_timeframe_analysis failed for %s: %s", sym, e)
                mtfa_data = {}

        for tf, period in TIMEFRAME_PERIODS:
            idx += 1
            if mode == "live":
                facts = _build_live_facts(sym, tf, period, mtfa_data)
                if facts is None:
                    failed_outputs += 1
                    continue
                res = ai_engine.generate_structured_insights(sym, facts)
                claims = res.get("claims", []) if isinstance(res, dict) else []
                completed_outputs += 1
            else:
                # Deterministic offline pipeline check ONLY (synthetic fixtures)
                facts = _demo_facts(sym, tf, idx)
                al = facts["mtfa_alignment"]
                al_text = (
                    "Daily, weekly and monthly signals agree relative to the 5.0 midpoint."
                    if al == "aligned"
                    else "Daily, weekly and monthly signals are mixed relative to the 5.0 midpoint."
                )
                claims = [
                    {
                        "type": "price_range",
                        "numbers": [facts["pct_from_52w_high"], facts["pct_from_52w_low"]],
                        "text": f"{sym} is {facts['pct_from_52w_high']}% from its 52-week high and {facts['pct_from_52w_low']}% above its low.",
                    },
                    {
                        "type": "indicator_value",
                        "numbers": [facts["rsi"]],
                        "text": f"RSI(14) stands at {facts['rsi']}.",
                    },
                    {
                        "type": "moving_average",
                        "numbers": [facts["ma_200"]],
                        "text": f"{sym} is trading {facts['price_vs_200ma']} its 200-day average of {facts['ma_200']}.",
                    },
                    {
                        "type": "alignment",
                        "numbers": [],
                        "text": al_text,
                    },
                ]
                completed_outputs += 1

            for c in claims:
                label = audit_claim(c, facts)
                counts[label] += 1
                rows.append({
                    "run_date": run_date,
                    "data_source": data_source,
                    "symbol": sym,
                    "timeframe": tf,
                    "period": period,
                    "mode": mode,
                    "claim_type": c.get("type", ""),
                    "numbers": c.get("numbers", []),
                    "label": label,
                    "text": c.get("text", ""),
                })

    csv_path = out / "ai_audit_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "run_date", "data_source", "symbol", "timeframe", "period",
                "mode", "claim_type", "numbers", "label", "text",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    expected_outputs = len(symbols) * len(TIMEFRAME_PERIODS)
    total_claims = sum(counts.values())
    denom = max(total_claims, 1)
    summary_lines = [
        f"AI Output Audit Summary (mode={mode})",
        f"Sample: {len(symbols)} symbols x {len(TIMEFRAME_PERIODS)} timeframes = {expected_outputs} outputs",
        f"Completed outputs: {completed_outputs} | Failed outputs: {failed_outputs}",
        f"Run Date (UTC): {run_date}",
        f"Data Source: {data_source}",
        f"Total claims audited: {total_claims}",
        f"- consistent:   {counts['consistent']} ({100.0 * counts['consistent'] / denom:.1f}%)",
        f"- inconsistent: {counts['inconsistent']} ({100.0 * counts['inconsistent'] / denom:.1f}%)",
        f"- unverifiable: {counts['unverifiable']} ({100.0 * counts['unverifiable'] / denom:.1f}%)",
        f"Tolerance: +/-{TOLERANCE}",
    ]
    if mode == "offline-demo":
        summary_lines.append(
            "WARNING: SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA. "
            "No live yFinance or OpenAI calls were made. Run `python ai_audit.py --live` on host for real results."
        )
    summary_path = out / "ai_audit_summary.txt"
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    return {
        "counts": counts,
        "total_claims": total_claims,
        "expected_outputs": expected_outputs,
        "completed_outputs": completed_outputs,
        "failed_outputs": failed_outputs,
        "run_date": run_date,
        "data_source": data_source,
        "csv": str(csv_path),
        "summary": str(summary_path),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Automated AI output audit against application facts.")
    ap.add_argument("--live", action="store_true", help="Run real analysis pipeline on yFinance and audit live OpenAI outputs.")
    ap.add_argument("--offline-demo", action="store_true", help="SYNTHETIC PIPELINE CHECK ONLY (no network or OpenAI calls).")
    ap.add_argument("--outdir", default="results/after")
    args = ap.parse_args()
    res = run_audit(mode="live" if args.live else "offline-demo", outdir=args.outdir)
    print(res)

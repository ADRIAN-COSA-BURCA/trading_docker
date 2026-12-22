"""
ai_audit.py — Automated audit of structured AI claims against ground-truth
application values (tolerance ±0.01 percentage points).

Usage:
    python ai_audit.py --offline-demo   # deterministic 30-output pipeline audit (10 stocks x 3 TFs)
    python ai_audit.py --live           # calls OpenAI API using OPENAI_API_KEY in .env
"""

import argparse
import csv
from pathlib import Path
from typing import Any, Dict, List

import ai_engine
from scoring import compute_timeframe_alignment

STOCKS = ["AAPL", "MSFT", "NVDA", "JPM", "XOM", "JNJ", "PG", "HD", "HSBA.L", "BP.L"]
TIMEFRAMES = ["Daily", "Weekly", "Monthly"]
TOLERANCE = 0.01


def _collect_reference_numbers(facts: Dict[str, Any]) -> List[float]:
    nums: List[float] = []
    for k, v in (facts or {}).items():
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)):
            nums.append(float(v))
        elif isinstance(v, dict):
            for dv in v.values():
                if isinstance(dv, (int, float)) and not isinstance(dv, bool):
                    nums.append(float(dv))
    return nums


def audit_claim(claim: Dict[str, Any], facts: Dict[str, Any], tolerance: float = TOLERANCE) -> str:
    """Label a structured claim consistent, inconsistent, or unverifiable."""
    ctype = (claim.get("type") or "").lower()
    text = (claim.get("text") or "").lower()

    if ctype == "alignment":
        expected = (facts.get("mtfa_alignment") or "").lower()
        if not expected:
            return "unverifiable"
        if expected == "aligned" and "agree" in text:
            return "consistent"
        if expected in ("mixed", "diverging") and ("mixed" in text or "diverg" in text):
            return "consistent"
        if expected in ("mixed", "diverging") and "agree" in text and "mixed" not in text:
            return "inconsistent"
        return "unverifiable"

    claimed_nums = [x for x in (claim.get("numbers") or []) if isinstance(x, (int, float)) and not isinstance(x, bool)]
    if not claimed_nums:
        return "unverifiable"

    ref_nums = _collect_reference_numbers(facts)
    if not ref_nums:
        return "unverifiable"

    for num in claimed_nums:
        if not any(abs(float(num) - ref) <= tolerance for ref in ref_nums):
            return "inconsistent"
    return "consistent"


def _demo_facts(symbol: str, tf: str, i: int) -> Dict[str, Any]:
    daily_sc = round(4.6 + (i % 5) * 0.25, 2)
    weekly_sc = round(5.05 + (i % 4) * 0.2, 2)
    monthly_sc = round(5.25 + (i % 3) * 0.3, 2)
    scores = {"Daily": daily_sc, "Weekly": weekly_sc, "Monthly": monthly_sc}
    al = compute_timeframe_alignment(scores, midpoint=5.0, neutral_band=0.25)
    return {
        "sector": "Energy" if symbol in ("XOM", "BP.L") else "Technology",
        "currency": "GBP" if symbol.endswith(".L") else "USD",
        "pct_from_52w_high": round(-5.0 - (i % 7) * 2.1, 2),
        "pct_from_52w_low": round(12.0 + (i % 6) * 4.5, 2),
        "rsi": round(40.0 + (i % 8) * 3.5, 1),
        "mtfa_scores": scores,
        "mtfa_alignment": al["alignment"],
        "mtfa_alignment_summary": al["summary"],
        "timeframe": tf,
    }


def run_audit(mode: str = "offline-demo", outdir: str = "results/after") -> Dict[str, Any]:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    counts = {"consistent": 0, "inconsistent": 0, "unverifiable": 0}

    idx = 0
    for sym in STOCKS:
        for tf in TIMEFRAMES:
            idx += 1
            facts = _demo_facts(sym, tf, idx)
            if mode == "live":
                res = ai_engine.generate_structured_insights(sym, facts)
                claims = res.get("claims", [])
            else:
                # Deterministic offline audit covering price_range, indicator_value, alignment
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
                        "type": "alignment",
                        "numbers": [],
                        "text": al_text,
                    },
                ]
            for c in claims:
                label = audit_claim(c, facts)
                counts[label] += 1
                rows.append({
                    "symbol": sym,
                    "timeframe": tf,
                    "mode": mode,
                    "claim_type": c.get("type", ""),
                    "numbers": c.get("numbers", []),
                    "label": label,
                    "text": c.get("text", ""),
                })

    csv_path = out / "ai_audit_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["symbol", "timeframe", "mode", "claim_type", "numbers", "label", "text"])
        writer.writeheader()
        writer.writerows(rows)

    total = max(sum(counts.values()), 1)
    summary_lines = [
        f"AI Output Audit Summary (mode={mode}, outputs={len(STOCKS)*len(TIMEFRAMES)}, claims={sum(counts.values())})",
        f"- consistent:   {counts['consistent']} ({100.0 * counts['consistent'] / total:.1f}%)",
        f"- inconsistent: {counts['inconsistent']} ({100.0 * counts['inconsistent'] / total:.1f}%)",
        f"- unverifiable: {counts['unverifiable']} ({100.0 * counts['unverifiable'] / total:.1f}%)",
        f"Tolerance: +/-{TOLERANCE} percentage points",
    ]
    if mode == "offline-demo":
        summary_lines.append("NOTE: Generated in deterministic --offline-demo mode (no live OpenAI API calls). Run with --live on host to audit live gpt-4o-mini outputs.")
    summary_path = out / "ai_audit_summary.txt"
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    return {"counts": counts, "total_claims": sum(counts.values()), "csv": str(csv_path), "summary": str(summary_path)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--offline-demo", action="store_true")
    ap.add_argument("--outdir", default="results/after")
    args = ap.parse_args()
    res = run_audit(mode="live" if args.live else "offline-demo", outdir=args.outdir)
    print(res)

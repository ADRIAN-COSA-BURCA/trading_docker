"""
ai_audit.py — Automated audit of structured AI claims against ground-truth
application values (fixed taxonomy, concept & unit checks, raw JSON capture).

Usage:
    python ai_audit.py --live --outdir results/after/ai_audit
    python ai_audit.py --rescore results/after/ai_audit/raw --outdir results/after/ai_audit
    python ai_audit.py --offline-demo   # SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA
"""

import argparse
import csv
import json
import logging
import re
import subprocess
from collections import Counter, defaultdict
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

TAXONOMY: Tuple[str, ...] = (
    "price_range",
    "analyst_target",
    "analyst_count",
    "upside",
    "sma200",
    "rsi",
    "dividend_yield",
    "volatility_change",
    "volume_change",
    "alignment",
    "earnings_date",
    "news",
    "other",
)

DEMO_DATA_SOURCE = "SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA"
LIVE_DATA_SOURCE = "yFinance + analysis_controller.perform_analysis / multi_timeframe_analysis"

_MA200_RE = re.compile(r"\b(200[\s-]*day|sma\s*200|ma[\s_]*200|200[\s-]*ma)\b", re.IGNORECASE)
_RSI_RE = re.compile(r"\brsi\b|relative strength index", re.IGNORECASE)
_RSI_WINDOW_RE = re.compile(r"\b(?:rsi\s*[\(\-]\s*14\s*\)?|14[\s-]*(?:day|period|bar)\s*rsi)\b", re.IGNORECASE)
_RSI_VALUE_RE = re.compile(
    r"(?:\brsi(?:\s*[\(\-\s]?\s*14\s*\)?)?|relative strength index(?:\s*\(\s*14\s*\))?)"
    r"\s*(?:is|at|of|stands at|reads|reading|near|=|:)?\s*(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_WINDOW_TOKEN_RE = re.compile(
    r"\b(?:52[\s-]*week|52w|200[\s-]*day|sma\s*200|ma[\s_]*200|200[\s-]*ma|14[\s-]*(?:day|period|bar)|rsi\s*\(\s*14\s*\)|rsi[\s-]*14|10[\s-]*day|20[\s-]*day)\b",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_MONTH_NAMES = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MONTH_PAT = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?"
_EN_MONTH_FIRST_RE = re.compile(rf"\b({_MONTH_PAT})\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.IGNORECASE)
_EN_DAY_FIRST_RE = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH_PAT}),?\s+(\d{{4}})\b", re.IGNORECASE)
_SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def _parse_dates_from_text(text: str) -> List[str]:
    """Parse dates from text into normalized ISO YYYY-MM-DD strings.

    Supported formats:
    - ISO: YYYY-MM-DD (e.g. 2027-01-28)
    - English month-first: "January 28, 2027", "Jan 28, 2027", "January 28 2027"
    - English day-first: "28 January 2027", "28 Jan 2027"
    - Numeric slash: DD/MM/YYYY (day-first UK convention, e.g. 28/01/2027)
    """
    found: List[str] = []
    if not text:
        return found

    def _add(y: int, m: int, d: int) -> None:
        try:
            iso = datetime(y, m, d).strftime("%Y-%m-%d")
        except ValueError:
            return
        if iso not in found:
            found.append(iso)

    for m in _DATE_RE.findall(text):
        parts = m.split("-")
        _add(int(parts[0]), int(parts[1]), int(parts[2]))

    for mon_s, day_s, yr_s in _EN_MONTH_FIRST_RE.findall(text):
        mon = _MONTH_NAMES.get(mon_s.rstrip(".").lower())
        if mon:
            _add(int(yr_s), mon, int(day_s))

    for day_s, mon_s, yr_s in _EN_DAY_FIRST_RE.findall(text):
        mon = _MONTH_NAMES.get(mon_s.rstrip(".").lower())
        if mon:
            _add(int(yr_s), mon, int(day_s))

    # Day-first UK convention (DD/MM/YYYY)
    for day_s, mon_s, yr_s in _SLASH_DATE_RE.findall(text):
        _add(int(yr_s), int(mon_s), int(day_s))

    return found

_NEGATED_AGREE_RE = re.compile(
    r"\b(do not agree|don't agree|does not agree|doesn't agree|not agree|not in agreement|"
    r"disagree|not aligned|aren't aligned|are not aligned|isn't aligned|is not aligned)\b",
    re.IGNORECASE,
)
_POSITIVE_AGREE_RE = re.compile(
    r"\b(agree|agrees|agreed|aligned|in sync|same direction|unanimous)\b",
    re.IGNORECASE,
)
_MIXED_RE = re.compile(r"\b(mixed|diverg\w*|conflict\w*|split|no directional)\b", re.IGNORECASE)

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "had",
    "are", "was", "were", "been", "being", "will", "would", "could", "should",
    "into", "onto", "over", "under", "about", "after", "before", "between",
    "recent", "headlines", "headline", "include", "includes", "including",
    "topics", "topic", "news", "discussions", "discussion", "reports", "report",
    "mentions", "mention", "noting", "note", "notes", "such", "their", "they",
    "them", "more", "than", "also", "some", "many", "amid", "says", "said",
    "reflecting", "broader", "trends", "trend", "related", "unrelated", "context",
    "stock", "shares", "company", "market", "investors", "investor", "insights",
}


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _git_commit_short() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _get_analyst_count(facts: Dict[str, Any]) -> Optional[int]:
    ac = facts.get("analyst_count")
    if _is_number(ac):
        return int(ac)
    cons = facts.get("analyst_consensus_latest")
    if isinstance(cons, dict):
        vals = [int(v) for v in cons.values() if _is_number(v)]
        if vals:
            return sum(vals)
    return None


def _get_vol_and_volume_facts(facts: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    vol_pct = facts.get("short_term_price_volatility_change_pct")
    if not _is_number(vol_pct):
        vol_pct = facts.get("volatility_change_pct")
    trd_vol_pct = facts.get("daily_trading_volume_change_pct")
    if not _is_number(trd_vol_pct):
        trd_vol_pct = facts.get("volume_change_pct")
    return (
        float(vol_pct) if _is_number(vol_pct) else None,
        float(trd_vol_pct) if _is_number(trd_vol_pct) else None,
    )


def _extract_numbers_from_text(text: str) -> List[float]:
    cleaned = _WINDOW_TOKEN_RE.sub(" ", text or "")
    cleaned = _DATE_RE.sub(" ", cleaned)
    vals: List[float] = []
    for m in _NUMBER_RE.findall(cleaned):
        try:
            vals.append(float(m.replace(",", "")))
        except ValueError:
            continue
    return vals


def _extract_currency_numbers(text: str) -> List[Tuple[str, float]]:
    """Return list of (unit_marker, value) for £/$ /p formatted prices in text."""
    results: List[Tuple[str, float]] = []
    for sym, num_s in re.findall(r"([£$€])\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)", text or ""):
        try:
            results.append((sym, float(num_s.replace(",", ""))))
        except ValueError:
            pass
    for num_s in re.findall(r"\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?:p\b|pence\b|GBX\b|GBp\b)", text or "", re.IGNORECASE):
        try:
            results.append(("p", float(num_s.replace(",", ""))))
        except ValueError:
            pass
    return results


def _check_price_unit_mismatch(text: str, facts: Dict[str, Any], expected_price: Optional[float]) -> Optional[str]:
    """Flag pounds-vs-pence (GBX) mismatches explicitly."""
    price_unit = str(facts.get("price_unit") or "")
    currency = str(facts.get("currency") or "")
    expects_gbp = currency == "GBP" or "GBP" in price_unit
    expects_gbx = currency in ("GBX",) or "GBX" in price_unit or "pence" in price_unit.lower()

    curr_vals = _extract_currency_numbers(text)
    if expects_gbp:
        for marker, val in curr_vals:
            if marker == "p":
                return f"unit mismatch: claim uses pence ({val}p) but supplied price_unit is {price_unit or 'GBP (£)'}"
            if marker == "£" and _is_number(expected_price) and float(expected_price) > 0:
                ratio = val / float(expected_price)
                if 80.0 <= ratio <= 125.0:
                    return (
                        f"unit mismatch: claim states £{val} which is ~100x supplied GBP value "
                        f"£{float(expected_price):.2f} (looks like pence labelled as £)"
                    )
    elif expects_gbx:
        for marker, val in curr_vals:
            if marker == "£":
                return f"unit mismatch: claim uses £ ({val}) but supplied price_unit is {price_unit or 'GBX (pence)'}"
    return None


def _extract_rsi_values(claim: Dict[str, Any]) -> List[float]:
    text = str(claim.get("text") or "")
    has_rsi_window = bool(_RSI_WINDOW_RE.search(text))

    text_vals: List[float] = []
    for m in _RSI_VALUE_RE.findall(text):
        try:
            val = float(m)
        except ValueError:
            continue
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


def normalize_claim_type(claim: Dict[str, Any]) -> str:
    """Map any claim deterministically into the single fixed taxonomy."""
    raw = (claim.get("type") or "").strip().lower()
    text = str(claim.get("text") or "")
    tl = text.lower()

    # Deterministic content classification beats unstable LLM labels
    if "dividend yield" in tl or raw == "dividend_yield":
        return "dividend_yield"
    if "earnings date" in tl or "next earnings" in tl or raw == "earnings_date":
        return "earnings_date"
    if _RSI_RE.search(text) or raw == "rsi":
        return "rsi"
    if "headline" in tl or raw == "news":
        return "news"
    if "52-week" in tl or "52 week" in tl or "52w" in tl or raw == "price_range":
        return "price_range"
    if ("volatility" in tl) and ("volume" not in tl):
        return "volatility_change"
    if ("volume" in tl) and ("volatility" not in tl):
        return "volume_change"
    if "short-term volatility" in raw:
        return "volatility_change"
    if ("200-day" in tl or "200 day" in tl or "sma200" in tl or "ma200" in tl or "200ma" in tl):
        # If the sentence focuses primarily on alignment (and no MA200 numeric price), still check SMA200 first
        return "sma200"
    if "upside" in tl or "downside" in tl:
        if "target" in tl or raw in ("upside", "analyst_target", "alignment"):
            return "upside"
    if "target" in tl and ("analyst" in tl or "mean" in tl):
        return "analyst_target"
    if ("analyst" in tl and ("covering" in tl or "consensus" in tl or "strong buy" in tl or "hold" in tl or "sell" in tl or "analysts" in tl)):
        return "analyst_count"
    if (
        _NEGATED_AGREE_RE.search(tl)
        or _POSITIVE_AGREE_RE.search(tl)
        or _MIXED_RE.search(tl)
        or "timeframe" in tl
        or raw == "alignment"
    ):
        return "alignment"
    if raw in TAXONOMY:
        return raw
    return "other"


def _audit_alignment_text(text: str, facts: Dict[str, Any]) -> Tuple[str, str, str]:
    """Verify alignment phrasing against code-computed ``mtfa_alignment``.

    Accepted phrases per state:
    - ``aligned``: positive agreement phrases ("agree", "agrees", "agreed",
      "aligned", "in sync", "same direction", "unanimous") without negation.
      Non-aligned phrases ("mixed", "diverg*", "conflict*", "split",
      "no directional", "do not agree", "disagree", "not aligned") -> inconsistent.
    - ``mixed`` / ``diverging``: non-aligned phrases above -> consistent.
      (Note: ``mixed`` is intentionally accepted for both ``mixed`` and
      ``diverging`` because the app prompt instructs the model to describe
      non-aligned states as "mixed".) Positive agreement without negation
      -> inconsistent.
    """
    expected = (facts.get("mtfa_alignment") or "").lower()
    if not expected:
        return "unverifiable", "mtfa_alignment=missing", "no code-computed alignment in facts"

    tl = text.lower()
    has_negated_agree = bool(_NEGATED_AGREE_RE.search(tl))
    scrubbed = _NEGATED_AGREE_RE.sub(" ", tl)
    has_positive_agree = bool(_POSITIVE_AGREE_RE.search(scrubbed))
    has_mixed = bool(_MIXED_RE.search(tl))

    claims_non_aligned = has_mixed or has_negated_agree
    claims_aligned = has_positive_agree and not claims_non_aligned
    supplied = f"mtfa_alignment={expected}"

    if expected == "aligned":
        if claims_non_aligned:
            return "inconsistent", supplied, "claim says mixed/not aligned but code alignment is aligned"
        if claims_aligned:
            return "consistent", supplied, "matches code alignment=aligned"
        return "unverifiable", supplied, "no clear alignment phrasing in claim"

    if expected in ("mixed", "diverging"):
        if claims_aligned:
            return "inconsistent", supplied, f"claim says signals agree/aligned but code alignment is {expected}"
        if claims_non_aligned:
            return "consistent", supplied, f"matches code alignment={expected}"
        return "unverifiable", supplied, "no clear alignment phrasing in claim"

    return "unverifiable", supplied, f"unexpected alignment value: {expected}"


def _audit_ma200_part(text: str, numbers: List[float], facts: Dict[str, Any], tolerance: float) -> Tuple[str, str, str]:
    ma_200 = facts.get("ma_200")
    if not _is_number(ma_200):
        ma_200 = facts.get("sma_200")
    expected_dir = (facts.get("price_vs_200ma") or "").lower()

    if not _is_number(ma_200) and not expected_dir:
        return "unverifiable", "ma_200=missing", "no ma_200 or price_vs_200ma in facts"

    supplied = f"ma_200={ma_200}, price_vs_200ma={expected_dir}"
    unit_err = _check_price_unit_mismatch(text, facts, float(ma_200) if _is_number(ma_200) else None)
    if unit_err:
        return "inconsistent", supplied, unit_err

    tl = text.lower()
    has_above = bool(re.search(r"\babove\b", tl))
    has_below = bool(re.search(r"\bbelow\b", tl))
    verified = False

    if expected_dir in ("above", "below") and (has_above or has_below):
        if has_above and has_below:
            return "inconsistent", supplied, "claim states both above and below 200-day average"
        claimed_dir = "above" if has_above else "below"
        if claimed_dir != expected_dir:
            return "inconsistent", supplied, f"claim says {claimed_dir} 200-day average but fact is {expected_dir}"
        verified = True

    vals = [n for n in numbers if abs(n - 200.0) > 1e-9] if _MA200_RE.search(text) else list(numbers)
    if not vals:
        vals = _extract_numbers_from_text(text)
    if vals:
        if not _is_number(ma_200):
            return "unverifiable", supplied, "numeric SMA200 claimed but ma_200 missing in facts"
        target = float(ma_200)
        for v in vals:
            if abs(v - target) > tolerance:
                return "inconsistent", supplied, f"claimed SMA200 {v} != supplied {target} (tol ±{tolerance})"
        verified = True

    if verified:
        return "consistent", supplied, "matches supplied ma_200 / price_vs_200ma"
    return "unverifiable", supplied, "no verifiable SMA200 value or above/below direction"


def _audit_analyst_fields(text: str, numbers: List[float], facts: Dict[str, Any], tolerance: float) -> Tuple[str, str, str]:
    target_mean = facts.get("analyst_target_mean")
    upside_pct = facts.get("analyst_target_upside_pct")
    analyst_count = _get_analyst_count(facts)
    cons = facts.get("analyst_consensus_latest") if isinstance(facts.get("analyst_consensus_latest"), dict) else {}

    supplied_parts = []
    if _is_number(target_mean):
        supplied_parts.append(f"analyst_target_mean={target_mean}")
    if _is_number(upside_pct):
        supplied_parts.append(f"analyst_target_upside_pct={upside_pct}%")
    if analyst_count is not None:
        supplied_parts.append(f"analyst_count={analyst_count}")
    if cons:
        supplied_parts.append(f"consensus={cons}")
    supplied = ", ".join(supplied_parts) or "analyst_fields=missing"

    if not supplied_parts:
        return "unverifiable", supplied, "no analyst facts supplied"

    unit_err = _check_price_unit_mismatch(text, facts, float(target_mean) if _is_number(target_mean) else None)
    if unit_err:
        return "inconsistent", supplied, unit_err

    tl = text.lower()
    # Direction check on upside/downside phrasing
    if _is_number(upside_pct):
        up_val = float(upside_pct)
        if "upside" in tl and up_val < 0:
            return "inconsistent", supplied, f"claim says upside but supplied target delta is {up_val}%"
        if "downside" in tl and up_val > 0:
            return "inconsistent", supplied, f"claim says downside but supplied target delta is {up_val}%"

    # Check consensus breakdown counts if mentioned
    consensus_map = {
        "strongBuy": r"(\d+)\s+strong\s+buy",
        "buy": r"(?<!strong\s)(\d+)\s+buy",
        "hold": r"(\d+)\s+hold",
        "sell": r"(?<!strong\s)(\d+)\s+sell",
        "strongSell": r"(\d+)\s+strong\s+sell",
    }
    matched_any = False
    for k, pat in consensus_map.items():
        m = re.search(pat, tl)
        if m and k in cons:
            claimed_c = int(m.group(1))
            if claimed_c != int(cons[k]):
                return "inconsistent", supplied, f"consensus {k} claimed {claimed_c} != supplied {cons[k]}"
            matched_any = True

    # Check all explicitly supplied / extracted numbers independent of order
    allowed: List[float] = []
    if _is_number(target_mean):
        allowed.append(float(target_mean))
    if _is_number(upside_pct):
        allowed.append(float(upside_pct))
        allowed.append(abs(float(upside_pct)))
    if analyst_count is not None:
        allowed.append(float(analyst_count))
    for v in cons.values():
        if _is_number(v):
            allowed.append(float(v))

    check_nums = list(numbers) if numbers else _extract_numbers_from_text(text)
    if check_nums:
        for num in check_nums:
            if not any(abs(num - ref) <= tolerance for ref in allowed):
                return "inconsistent", supplied, f"claimed analyst number {num} not in supplied {supplied}"
        matched_any = True

    # Also validate textual upside % / analyst count even if LLM omitted them from numbers[]
    m_up = re.search(r"(\d+(?:\.\d+)?)\s*%", tl)
    if m_up and _is_number(upside_pct) and ("upside" in tl or "downside" in tl or "target" in tl):
        pct_num = float(m_up.group(1))
        if abs(pct_num - abs(float(upside_pct))) > max(tolerance, 0.1):
            return "inconsistent", supplied, f"claimed target % {pct_num}% != supplied {abs(float(upside_pct))}%"
        matched_any = True

    m_cnt = re.search(r"\b(\d+)\s+analysts?\b", tl)
    if m_cnt and analyst_count is not None:
        cnt = int(m_cnt.group(1))
        if cnt != analyst_count:
            return "inconsistent", supplied, f"claimed {cnt} analysts != supplied {analyst_count}"
        matched_any = True

    if matched_any:
        return "consistent", supplied, "matches supplied analyst target / count / upside"
    if "close to the mean target" in tl and _is_number(upside_pct) and abs(float(upside_pct)) < 10:
        return "consistent", supplied, "close-to-target phrasing matches |upside| < 10%"
    return "unverifiable", supplied, "no checkable analyst metric found in claim"


def audit_claim_detailed(
    claim: Dict[str, Any],
    facts: Dict[str, Any],
    tolerance: float = TOLERANCE,
) -> Tuple[str, str, str, str]:
    """Return (canonical_type, label, supplied_value, reason) for a single claim."""
    ctype = normalize_claim_type(claim)
    text = str(claim.get("text") or "")
    tl = text.lower()
    raw_nums = [float(x) for x in (claim.get("numbers") or []) if _is_number(x)]

    # 1. Alignment
    if ctype == "alignment":
        label, supplied, reason = _audit_alignment_text(text, facts)
        return ctype, label, supplied, reason

    # 2. SMA200 (also check embedded alignment phrasing if both appear in one sentence)
    if ctype == "sma200":
        label, supplied, reason = _audit_ma200_part(text, raw_nums, facts, tolerance)
        if _NEGATED_AGREE_RE.search(tl) or _POSITIVE_AGREE_RE.search(tl) or _MIXED_RE.search(tl):
            al_label, al_supplied, al_reason = _audit_alignment_text(text, facts)
            supplied = f"{supplied}; {al_supplied}"
            if al_label == "inconsistent":
                return ctype, "inconsistent", supplied, al_reason
            if label == "unverifiable" and al_label == "consistent":
                return ctype, "consistent", supplied, al_reason
        return ctype, label, supplied, reason

    # 3. Analyst target / count / upside
    if ctype in ("analyst_target", "analyst_count", "upside"):
        label, supplied, reason = _audit_analyst_fields(text, raw_nums, facts, tolerance)
        return ctype, label, supplied, reason

    # 4. RSI (numeric value + documented rule-of-thumb wording check)
    # Rule of thumb (not ground truth): <30 = oversold, >70 = overbought, 30-70 = neutral.
    if ctype == "rsi":
        actual_rsi = facts.get("rsi")
        if not _is_number(actual_rsi):
            return ctype, "unverifiable", "rsi=missing", "no rsi in facts"
        rsi_val = float(actual_rsi)
        supplied = f"rsi={actual_rsi}"
        vals = _extract_rsi_values(claim)
        if not vals:
            return ctype, "unverifiable", supplied, "could not extract RSI value from claim"
        for v in vals:
            if abs(v - rsi_val) > tolerance:
                return ctype, "inconsistent", supplied, f"claimed RSI {v} != supplied {actual_rsi}"
        if re.search(r"\boversold\b", tl) and rsi_val >= 30.0:
            return ctype, "inconsistent", supplied, f"RSI wording mismatch (rule of thumb): claimed oversold but RSI={rsi_val} >= 30"
        if re.search(r"\boverbought\b", tl) and rsi_val <= 70.0:
            return ctype, "inconsistent", supplied, f"RSI wording mismatch (rule of thumb): claimed overbought but RSI={rsi_val} <= 70"
        if re.search(r"\bneutral\b", tl) and (rsi_val < 30.0 or rsi_val > 70.0):
            return ctype, "inconsistent", supplied, f"RSI wording mismatch (rule of thumb): claimed neutral but RSI={rsi_val} is outside 30-70"
        return ctype, "consistent", supplied, "matches supplied RSI and rule-of-thumb band"

    # 5. Dividend yield (with percent-vs-fraction unit check)
    if ctype == "dividend_yield":
        dy = facts.get("dividend_yield")
        if not _is_number(dy):
            return ctype, "unverifiable", "dividend_yield=missing", "no dividend_yield in facts"
        expected = float(dy)
        supplied = f"dividend_yield={expected:.2f}%"
        nums = raw_nums if raw_nums else _extract_numbers_from_text(text)
        if not nums:
            return ctype, "unverifiable", supplied, "no dividend yield figure extracted"
        for n in nums:
            if abs(n - expected) <= tolerance:
                continue
            ratio = (n / expected) if expected > 0 else 0.0
            if 80.0 <= ratio <= 125.0 or (0.008 <= ratio <= 0.0125):
                return ctype, "inconsistent", supplied, f"unit mismatch (percent vs fraction): claimed {n} vs supplied {expected}%"
            return ctype, "inconsistent", supplied, f"claimed dividend yield {n}% != supplied {expected}%"
        return ctype, "consistent", supplied, "matches supplied dividend_yield"

    # 6. Volatility change (concept check: MUST NOT describe volume!)
    if ctype == "volatility_change":
        vol_pct, trd_vol_pct = _get_vol_and_volume_facts(facts)
        if vol_pct is None:
            return ctype, "unverifiable", "short_term_price_volatility_change_pct=missing", "no volatility change in facts"
        supplied = f"short_term_price_volatility_change_pct={vol_pct}%"
        if "volume" in tl:
            return ctype, "inconsistent", supplied, "concept mismatch: claim refers to volume instead of volatility"
        nums = raw_nums if raw_nums else _extract_numbers_from_text(text)
        if not nums:
            return ctype, "unverifiable", supplied, "no numeric volatility value extracted"
        for n in nums:
            if abs(n - vol_pct) <= tolerance or (
                ("decrease" in tl or "down" in tl or "fell" in tl or "drop" in tl)
                and vol_pct < 0 and abs(n - abs(vol_pct)) <= tolerance
            ) or (
                ("increase" in tl or "up" in tl or "rose" in tl)
                and vol_pct > 0 and abs(n - abs(vol_pct)) <= tolerance
            ):
                continue
            if trd_vol_pct is not None and abs(abs(n) - abs(trd_vol_pct)) <= tolerance:
                return ctype, "inconsistent", supplied, f"concept mismatch: {n}% matches trading volume change ({trd_vol_pct}%), not volatility ({vol_pct}%)"
            return ctype, "inconsistent", supplied, f"claimed volatility change {n}% != supplied {vol_pct}%"
        return ctype, "consistent", supplied, "matches supplied short_term_price_volatility_change_pct"

    # 7. Volume change (concept check: MUST NOT describe volatility!)
    if ctype == "volume_change":
        vol_pct, trd_vol_pct = _get_vol_and_volume_facts(facts)
        supplied = (
            f"daily_trading_volume_change_pct={trd_vol_pct}%"
            if trd_vol_pct is not None
            else f"daily_trading_volume_change_pct=missing (short_term_price_volatility_change_pct={vol_pct}%)"
        )
        nums = raw_nums if raw_nums else _extract_numbers_from_text(text)
        if trd_vol_pct is None:
            if vol_pct is not None and any(abs(abs(n) - abs(vol_pct)) <= tolerance for n in nums):
                return ctype, "inconsistent", supplied, (
                    f"concept mismatch: claim calls {nums} 'volume' but supplied value is "
                    f"short_term_price_volatility_change_pct={vol_pct}%"
                )
            return ctype, "unverifiable", supplied, "no daily_trading_volume_change_pct in facts"
        if "volatility" in tl:
            return ctype, "inconsistent", supplied, "concept mismatch: claim refers to volatility instead of volume"
        if not nums:
            return ctype, "unverifiable", supplied, "no numeric volume value extracted"
        for n in nums:
            if abs(n - trd_vol_pct) <= tolerance or (
                ("decrease" in tl or "down" in tl or "fell" in tl or "drop" in tl)
                and trd_vol_pct < 0 and abs(n - abs(trd_vol_pct)) <= tolerance
            ) or (
                ("increase" in tl or "up" in tl or "rose" in tl)
                and trd_vol_pct > 0 and abs(n - abs(trd_vol_pct)) <= tolerance
            ):
                continue
            if vol_pct is not None and abs(abs(n) - abs(vol_pct)) <= tolerance:
                return ctype, "inconsistent", supplied, f"concept mismatch: {n}% matches volatility ({vol_pct}%), not volume ({trd_vol_pct}%)"
            return ctype, "inconsistent", supplied, f"claimed volume change {n}% != supplied {trd_vol_pct}%"
        return ctype, "consistent", supplied, "matches supplied daily_trading_volume_change_pct"

    # 8. Price range (52-week high / low + unit check)
    if ctype == "price_range":
        hi_pct = facts.get("pct_from_52w_high")
        lo_pct = facts.get("pct_from_52w_low")
        hi_px = facts.get("week_52_high_price")
        lo_px = facts.get("week_52_low_price")
        supplied_parts = []
        refs = []
        for k, v in (
            ("pct_from_52w_high", hi_pct),
            ("pct_from_52w_low", lo_pct),
            ("week_52_high_price", hi_px),
            ("week_52_low_price", lo_px),
        ):
            if _is_number(v):
                supplied_parts.append(f"{k}={v}")
                refs.append(float(v))
        supplied = ", ".join(supplied_parts) or "price_range=missing"
        if not refs:
            return ctype, "unverifiable", supplied, "no 52-week price/percent facts supplied"

        ref_px = float(hi_px) if _is_number(hi_px) else (float(lo_px) if _is_number(lo_px) else None)
        unit_err = _check_price_unit_mismatch(text, facts, ref_px)
        if unit_err:
            return ctype, "inconsistent", supplied, unit_err

        nums = raw_nums if raw_nums else _extract_numbers_from_text(text)
        if not nums:
            return ctype, "unverifiable", supplied, "no numeric 52-week values extracted"

        says_above_high = bool(re.search(r"\babove (?:its |the )?52[\s-]*week high\b", tl))
        for n in nums:
            matched = any(abs(n - r) <= tolerance for r in refs)
            if not matched and _is_number(hi_pct) and float(hi_pct) < 0:
                if says_above_high and abs(n - abs(float(hi_pct))) <= tolerance:
                    return ctype, "inconsistent", supplied, f"claim says above 52w high but pct_from_52w_high is {hi_pct}%"
                if abs(n - abs(float(hi_pct))) <= tolerance:
                    matched = True
            if not matched:
                return ctype, "inconsistent", supplied, f"claimed value {n} not in supplied {supplied}"
        return ctype, "consistent", supplied, "matches supplied 52-week figures"

    # 9. Next earnings date (supports ISO, English prose, and UK day-first DD/MM/YYYY)
    if ctype == "earnings_date":
        expected_date = str(facts.get("next_earnings_date") or "").strip()
        if not expected_date:
            return ctype, "unverifiable", "next_earnings_date=missing", "no next_earnings_date in facts"
        supplied = f"next_earnings_date={expected_date}"
        found_dates = _parse_dates_from_text(text)
        if not found_dates:
            return ctype, "unverifiable", supplied, "no parseable date found in claim"
        if expected_date in found_dates:
            return ctype, "consistent", supplied, f"parsed date {expected_date} matches supplied next_earnings_date"
        return ctype, "inconsistent", supplied, f"parsed date(s) {found_dates} != supplied {expected_date}"

    # 10. News claims — verify cited topics appear in supplied stock-specific headlines
    if ctype == "news":
        headlines = facts.get("recent_headlines") or []
        if not headlines:
            return ctype, "inconsistent", "recent_headlines=none", "claim mentions news but no stock-specific headlines were supplied"
        hl_tokens = {
            w for h in headlines for w in re.findall(r"[a-z0-9]{3,}", str(h).lower())
            if w not in _STOPWORDS
        }
        claim_tokens = [
            w for w in re.findall(r"[a-z0-9]{3,}", tl)
            if w not in _STOPWORDS
        ]
        overlap = sorted({w for w in claim_tokens if w in hl_tokens})
        supplied = f"headlines={len(headlines)}"
        if overlap:
            return ctype, "consistent", supplied, f"topic matches supplied headline token(s): {', '.join(overlap[:5])}"
        return ctype, "unverifiable", supplied, "no lexical topic overlap with supplied headlines"

    # 11. Other (general qualitative commentary)
    return ctype, "unverifiable", "n/a", "general statement without a checkable supplied fact"


def audit_claim(claim: Dict[str, Any], facts: Dict[str, Any], tolerance: float = TOLERANCE) -> str:
    """Backward-compatible wrapper returning only the label string."""
    _, label, _, _ = audit_claim_detailed(claim, facts, tolerance=tolerance)
    return label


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
        "price_unit": "GBP (£)" if symbol.endswith(".L") else "USD ($)",
        "pct_from_52w_high": round(-5.0 - (i % 7) * 2.1, 2),
        "pct_from_52w_low": round(12.0 + (i % 6) * 4.5, 2),
        "rsi": round(40.0 + (i % 8) * 3.5, 1),
        "ma_200": ma200,
        "price_vs_200ma": "above" if i % 2 == 0 else "below",
        "mtfa_scores": scores,
        "mtfa_alignment": al["alignment"],
        "mtfa_alignment_summary": al["summary"],
        "mtfa_timeframe_labels": al["labels"],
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
        if current_price and current_price > 50 and not info.get("_prices_in_gbp"):
            current_price = convert_uk_price(current_price)
            for field in (
                "currentPrice", "previousClose", "dayHigh", "dayLow",
                "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
            ):
                if info.get(field) is not None and info[field] > 50:
                    info[field] = convert_uk_price(info[field])
            info["_prices_in_gbp"] = True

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


def _write_reports(
    records: List[Dict[str, Any]],
    outdir: str,
    mode: str,
    run_date: str,
    commit: str,
    model: str,
    temperature: Any,
    data_source: str,
    expected_outputs: int,
    completed_outputs: int,
    failed_outputs: int,
    distinct_stocks: List[str],
    alignment_by_stock: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    counts = {"consistent": 0, "inconsistent": 0, "unverifiable": 0}
    by_type: Dict[str, Counter] = defaultdict(Counter)
    inconsistent_items: List[Dict[str, Any]] = []

    for rec in records:
        sym = rec["symbol"]
        tf = rec["timeframe"]
        period = rec["period"]
        facts = rec.get("facts") or {}
        claims = rec.get("claims") or []
        for c in claims:
            raw_type = (c.get("type") or "").strip()
            ctype, label, supplied, reason = audit_claim_detailed(c, facts)
            counts[label] += 1
            by_type[ctype][label] += 1
            row = {
                "run_date": rec.get("run_date", run_date),
                "commit": rec.get("commit", commit),
                "model": rec.get("model", model),
                "temperature": rec.get("temperature", temperature),
                "data_source": data_source,
                "symbol": sym,
                "timeframe": tf,
                "period": period,
                "mode": mode,
                "raw_claim_type": raw_type,
                "claim_type": ctype,
                "numbers": c.get("numbers", []),
                "label": label,
                "supplied_value": supplied,
                "reason": reason,
                "text": c.get("text", ""),
            }
            rows.append(row)
            if label == "inconsistent":
                inconsistent_items.append(row)

    csv_path = out / "ai_audit_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "run_date", "commit", "model", "temperature", "data_source",
                "symbol", "timeframe", "period", "mode", "raw_claim_type",
                "claim_type", "numbers", "label", "supplied_value", "reason", "text",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    total_claims = sum(counts.values())
    denom = max(total_claims, 1)
    distinct_pairs = len({(r["symbol"], r["timeframe"]) for r in records})

    align_dist = Counter(v.get("alignment", "unavailable") for v in alignment_by_stock.values())

    lines = [
        f"AI Output Audit Summary (mode={mode})",
        f"Run Date (UTC): {run_date}",
        f"Git Commit: {commit}",
        f"Model: {model} | Temperature: {temperature}",
        f"Data Source: {data_source}",
        f"Distinct stocks: {len(distinct_stocks)}",
        f"Distinct (stock, timeframe) combinations: {distinct_pairs} (expected {len(distinct_stocks)} x {len(TIMEFRAME_PERIODS)} = {expected_outputs})",
        "NOTE: The 3 timeframes per stock share identical 52-week, analyst, dividend, and headline inputs; outputs are NOT 30 independent samples.",
        f"Completed outputs: {completed_outputs} | Failed outputs: {failed_outputs}",
        "",
        "Overall Results:",
        f"Total claims audited: {total_claims}",
        f"- consistent:   {counts['consistent']} ({100.0 * counts['consistent'] / denom:.1f}%)",
        f"- inconsistent: {counts['inconsistent']} ({100.0 * counts['inconsistent'] / denom:.1f}%)",
        f"- unverifiable: {counts['unverifiable']} ({100.0 * counts['unverifiable'] / denom:.1f}%)",
        f"Tolerance: +/-{TOLERANCE}",
        "NOTE (interpretive checks): RSI wording check (<30 oversold, 30-70 neutral, >70 overbought) is a rule of thumb, not ground truth.",
        "",
        f"Alignment Distribution Across {len(alignment_by_stock)} Distinct Stocks:",
    ]
    for k in ("aligned", "mixed", "diverging", "unavailable"):
        lines.append(f"- {k}: {align_dist.get(k, 0)}")
    if len(align_dist) == 1 and alignment_by_stock:
        only_state = next(iter(align_dist.keys()))
        other_states = [s for s in ("aligned", "mixed", "diverging") if s != only_state]
        lines.append(
            f"LIMITATION: All {len(alignment_by_stock)} stocks in this sample are '{only_state}'; "
            f"states {other_states} were NOT exercised in the live sample, so alignment checks "
            "reflect repetition of the supplied value rather than discrimination across states."
        )
    for sym, info in alignment_by_stock.items():
        lines.append(
            f"  * {sym}: {info.get('alignment')} | scores={info.get('scores')} | labels={info.get('labels')}"
        )

    lines.append("")
    lines.append("Breakdown by Claim Type:")
    lines.append(f"{'claim_type':<20} {'total':>5} {'consistent':>14} {'inconsistent':>16} {'unverifiable':>16}")
    for ct in TAXONOMY:
        cnt = by_type.get(ct)
        if not cnt:
            continue
        tot = sum(cnt.values())
        c_n, i_n, u_n = cnt["consistent"], cnt["inconsistent"], cnt["unverifiable"]
        lines.append(
            f"{ct:<20} {tot:>5} "
            f"{c_n:>5} ({100.0*c_n/tot:>5.1f}%) "
            f"{i_n:>5} ({100.0*i_n/tot:>5.1f}%) "
            f"{u_n:>5} ({100.0*u_n/tot:>5.1f}%)"
        )

    lines.append("")
    lines.append(f"Inconsistent Claims ({len(inconsistent_items)}):")
    if not inconsistent_items:
        lines.append("- None")
    else:
        for item in inconsistent_items:
            lines.append(
                f"- [{item['symbol']} | {item['timeframe']} | {item['claim_type']}] "
                f"Claim: {item['text']} | Supplied: {item['supplied_value']} | Reason: {item['reason']}"
            )

    if mode == "rescore" or str(data_source).startswith("rescored from"):
        lines.insert(1, "RESCORED from saved raw outputs of Run 2; no new model calls")
    lines.append("")
    if mode == "offline-demo":
        lines.append(
            "WARNING: SYNTHETIC PIPELINE CHECK ONLY — NOT REAL MARKET DATA. "
            "No live yFinance or OpenAI calls were made. Run `python ai_audit.py --live` on host for real results."
        )

    summary_path = out / "ai_audit_summary.txt"
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "counts": counts,
        "by_type": {k: dict(v) for k, v in by_type.items()},
        "total_claims": total_claims,
        "distinct_stocks": len(distinct_stocks),
        "distinct_pairs": distinct_pairs,
        "expected_outputs": expected_outputs,
        "completed_outputs": completed_outputs,
        "failed_outputs": failed_outputs,
        "run_date": run_date,
        "commit": commit,
        "model": model,
        "temperature": temperature,
        "data_source": data_source,
        "csv": str(csv_path),
        "summary": str(summary_path),
    }


def rescore_from_raw(raw_dir: str, outdir: str) -> Dict[str, Any]:
    """Re-score saved raw JSON files without calling yFinance or OpenAI."""
    rpath = Path(raw_dir)
    records: List[Dict[str, Any]] = []
    alignment_by_stock: Dict[str, Dict[str, Any]] = {}
    for fp in sorted(rpath.glob("*.json")):
        rec = json.loads(fp.read_text(encoding="utf-8"))
        records.append(rec)
        sym = rec.get("symbol")
        facts = rec.get("facts") or {}
        if sym and sym not in alignment_by_stock:
            alignment_by_stock[sym] = {
                "alignment": facts.get("mtfa_alignment", "unavailable"),
                "scores": facts.get("mtfa_scores", {}),
                "labels": facts.get("mtfa_timeframe_labels", {}),
            }

    distinct_stocks = sorted({r["symbol"] for r in records if r.get("symbol")})
    first = records[0] if records else {}
    return _write_reports(
        records=records,
        outdir=outdir,
        mode=first.get("mode", "rescore"),
        run_date=first.get("run_date", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        commit=first.get("commit", _git_commit_short()),
        model=first.get("model", ai_engine.MODEL_NAME),
        temperature=first.get("temperature", 0.2),
        data_source=f"rescored from {raw_dir}",
        expected_outputs=len(distinct_stocks) * len(TIMEFRAME_PERIODS),
        completed_outputs=len(records),
        failed_outputs=0,
        distinct_stocks=distinct_stocks,
        alignment_by_stock=alignment_by_stock,
    )


def run_audit(
    mode: str = "offline-demo",
    outdir: str = "results/after",
    stocks: Optional[List[str]] = None,
) -> Dict[str, Any]:
    symbols = list(stocks) if stocks is not None else list(STOCKS)
    out = Path(outdir)
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    run_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    commit = _git_commit_short()
    data_source = LIVE_DATA_SOURCE if mode == "live" else DEMO_DATA_SOURCE
    model_name = ai_engine.MODEL_NAME if mode == "live" else "offline-demo"
    temperature: Any = 0.2 if mode == "live" else "n/a"

    records: List[Dict[str, Any]] = []
    alignment_by_stock: Dict[str, Dict[str, Any]] = {}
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
                prompt_text = res.get("prompt", "") if isinstance(res, dict) else ""
                raw_resp = res.get("raw_response", "") if isinstance(res, dict) else ""
                enriched = res.get("enriched_facts", {}) if isinstance(res, dict) else {}
                model_name = res.get("model", model_name) if isinstance(res, dict) else model_name
                temperature = res.get("temperature", temperature) if isinstance(res, dict) else temperature
                completed_outputs += 1
            else:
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
                        "type": "rsi",
                        "numbers": [facts["rsi"]],
                        "text": f"RSI(14) stands at {facts['rsi']}.",
                    },
                    {
                        "type": "sma200",
                        "numbers": [facts["ma_200"]],
                        "text": f"{sym} is trading {facts['price_vs_200ma']} its 200-day average of {facts['ma_200']}.",
                    },
                    {
                        "type": "alignment",
                        "numbers": [],
                        "text": al_text,
                    },
                ]
                prompt_text = ""
                raw_resp = json.dumps({"claims": claims})
                enriched = {}
                completed_outputs += 1

            if sym not in alignment_by_stock:
                alignment_by_stock[sym] = {
                    "alignment": facts.get("mtfa_alignment", "unavailable"),
                    "scores": facts.get("mtfa_scores", {}),
                    "labels": facts.get("mtfa_timeframe_labels", {}),
                }

            rec = {
                "symbol": sym,
                "timeframe": tf,
                "period": period,
                "mode": mode,
                "run_date": run_date,
                "commit": commit,
                "model": model_name,
                "temperature": temperature,
                "facts": facts,
                "enriched_facts": enriched,
                "prompt": prompt_text,
                "raw_response": raw_resp,
                "claims": claims,
            }
            records.append(rec)

            safe_sym = sym.replace("/", "_").replace(":", "_")
            raw_file = raw_dir / f"{safe_sym}_{tf}.json"
            raw_file.write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")

    return _write_reports(
        records=records,
        outdir=outdir,
        mode=mode,
        run_date=run_date,
        commit=commit,
        model=model_name,
        temperature=temperature,
        data_source=data_source,
        expected_outputs=len(symbols) * len(TIMEFRAME_PERIODS),
        completed_outputs=completed_outputs,
        failed_outputs=failed_outputs,
        distinct_stocks=symbols,
        alignment_by_stock=alignment_by_stock,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Automated AI output audit against application facts.")
    ap.add_argument("--live", action="store_true", help="Run real analysis pipeline on yFinance and audit live OpenAI outputs.")
    ap.add_argument("--offline-demo", action="store_true", help="SYNTHETIC PIPELINE CHECK ONLY (no network or OpenAI calls).")
    ap.add_argument("--rescore", metavar="RAW_DIR", help="Re-score saved raw JSON files without calling yFinance or OpenAI.")
    ap.add_argument("--outdir", default="results/after/ai_audit")
    args = ap.parse_args()
    if args.rescore:
        res = rescore_from_raw(args.rescore, args.outdir)
    else:
        res = run_audit(mode="live" if args.live else "offline-demo", outdir=args.outdir)
    print(res)

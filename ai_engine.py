"""
ai_engine.py
Isolated AI insights module for the Trading Analytics Platform.
Zero dependencies on existing analysis/data/db modules.
Provides generate_stock_insights(symbol, facts_dict) -> list[str] (4-8 bullets).
"""

import os
import re
import logging
from typing import Dict, List, Any, Optional

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv("AI_MODEL_NAME", "gpt-4o-mini")
REQUEST_TIMEOUT = 20  # seconds
DEFAULT_ERROR_BULLET_COUNT = 4

_client: Optional[OpenAI] = None


def _get_client() -> Optional[OpenAI]:
    global _client
    if _client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("OPENAI_API_KEY not set. AI insights will be unavailable.")
            return None
        _client = OpenAI(api_key=api_key, timeout=REQUEST_TIMEOUT)
    return _client


def _clean_line(line: str) -> str:
    line = line.strip()
    line = re.sub(r"^[\-\*\u2022]+\s*", "", line)
    line = re.sub(r"^\d+[\.\)]\s*", "", line)
    line = re.sub(r"^#+\s*", "", line)
    return line.strip()


def _parse_bullets(raw_text: str) -> List[str]:
    if not raw_text or not raw_text.strip():
        return []

    lines = [_clean_line(l) for l in raw_text.split("\n")]
    lines = [l for l in lines if l]

    if len(lines) >= 2:
        return lines

    sentences = re.split(r"(?<=[.!?])\s+", raw_text.strip())
    sentences = [s.strip() for s in sentences if s.strip()]
    return sentences


def _pad_or_truncate(bullets: List[str], count: int = DEFAULT_ERROR_BULLET_COUNT) -> List[str]:
    cleaned = [b for b in bullets if b][:count]
    while len(cleaned) < count:
        cleaned.append("No additional insight available.")
    return cleaned

DIVIDEND_YIELD_MIN_PCT = 3.5   # below this, dividend isn't worth a bullet
INSIDER_MIN_SHARES = 5000      # below this, insider tx is noise vs. float size

SECTOR_LENS = {
    "Energy": "oil/gas price trends, OPEC supply decisions, and geopolitical supply risk",
    "Technology": "AI/cloud demand cycles, chip supply, and competitive moat trends",
    "Healthcare": "drug pipeline catalysts, regulatory approvals, and patent cliffs",
    "Financial Services": "interest rate sensitivity, credit quality, and lending margins",
    "Consumer Cyclical": "consumer spending trends, inventory levels, and same-store sales",
    "Industrials": "capex cycles, supply chain costs, and order backlog trends",
    "Basic Materials": "commodity price cycles and input cost inflation",
    "Utilities": "interest rate sensitivity and regulatory rate case outcomes",
    "Communication Services": "subscriber growth, ad spend cycles, and content costs",
    "Real Estate": "interest rate sensitivity, occupancy rates, and refinancing risk",
}


def _build_prompt(symbol: str, facts: Dict[str, Any]) -> str:
    facts_str = "\n".join(f"- {k}: {v}" for k, v in facts.items() if v is not None)
    sector = facts.get("sector")
    industry = facts.get("industry")
    lens = SECTOR_LENS.get(sector, "the company's core business drivers")

    rebound_note = ""
    if facts.get("rebound_from_depressed_low"):
        rebound_note = (
            " If rebound_from_depressed_low is true, describe the 52-week-low comparison "
            "in dollar terms (using week_52_low_price and current price context) or as "
            "'a strong rebound from a depressed low' rather than quoting the raw percentage, "
            "since the percentage figure alone would be misleading."
        )

    return (
        f"You are a professional equity analyst. Stock ticker: {symbol} "
        f"(Sector: {sector or 'Unknown'}, Industry: {industry or 'Unknown'}).\n\n"
        f"Verified facts:\n{facts_str}\n\n"
        "Using ONLY the facts above, write between 4 and 8 concise bullet points — write exactly "
        "as many as the facts genuinely support. Do not pad to hit a target count, and do not "
        "produce fewer than 4 unless the facts truly don't support it. Prioritize, but only "
        "include an angle if its underlying fact is present: "
        "(1) position relative to key levels: if both pct_from_52w_high and pct_from_52w_low (or "
        "rebound_from_depressed_low) are present in the facts, state both in the same bullet or "
        "in two adjacent bullets — never state only the high-side distance and omit the low-side "
        "one, "
        "(2) analyst sentiment or price target gap, "
        "(3) dividend/insider/earnings-date signals, "
        "(4) technical timeframe alignment (mtfa_scores/mtfa_alignment) ONLY if it is genuinely "
        "notable — never use the term 'MTFA', and never state the individual numeric score "
        "values (e.g. 'daily at 4.9, monthly at 7.57'); state only the aligned/diverging "
        "conclusion itself, "
        f"(5) one bullet framed through {lens}, but ONLY if the "
        "recent_headlines fact is present and the bullet directly references something in it — "
        "never write generic sector-level commentary when no headline fact is provided, and "
        "(6) an overall takeaway that commits to a specific, actionable read tied to a number "
        "already stated in an earlier bullet.\n\n"
        "Hard rules:\n"
        "- Do not invent any figures not listed above.\n"
        "- If a fact for one of these angles is missing, silently drop that entire bullet — "
        "never write a sentence noting that data, headlines, or news were unavailable or not "
        "provided.\n"
        "- The overall takeaway must commit to a direction (buy, sell, hold, accumulate, reduce, "
        "avoid) using a direct verb. Never soften it with 'consider', 'may want to', 'could look "
        "at', 'monitor closely', 'exercise caution', or 'keep an eye on' — state the "
        "recommendation plainly, e.g. 'X presents a buy opportunity' or 'reduce exposure to X', "
        "not 'consider buying X'.\n"
        f"{rebound_note}"
        " One bullet per line, no numbering, no markdown, plain text, under 25 words each."
    )


def generate_stock_insights(symbol: str, facts: Dict[str, Any]) -> List[str]:
    """
    Generate 4-8 AI-driven bullet-point insights for a given stock symbol,
    using only verified facts computed elsewhere in the app (no hallucinated numbers).
    Always returns a non-empty list of strings, even on failure.
    """
    if not symbol:
        return _pad_or_truncate(["No stock symbol provided."])

    client = _get_client()
    if client is None:
        return _pad_or_truncate(["AI insights unavailable: missing API key configuration."])

    prompt = _build_prompt(symbol, facts or {})

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=400,
        )

        if not response or not getattr(response, "choices", None):
            logger.warning("AI insights: empty response object from OpenAI for %s", symbol)
            return _pad_or_truncate(["AI insight unavailable: empty response from model."])

        message = response.choices[0].message
        text = getattr(message, "content", None) or ""

        bullets = _parse_bullets(text)
        target_count = max(4, min(len(bullets), 8)) if bullets else 4
        return _pad_or_truncate(bullets, count=target_count)

    except Exception as e:
        logger.error("AI insights generation failed for %s: %s", symbol, e)
        return _pad_or_truncate([f"AI insight unavailable: {e}"])
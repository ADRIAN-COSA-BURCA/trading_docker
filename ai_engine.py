"""
ai_engine.py
Isolated AI insights module for the Trading Analytics Platform.
Zero dependencies on existing analysis/data/db modules.
Provides generate_stock_insights(symbol, facts_dict) -> list[str] (4-8 bullets).
"""

import os
import re
import logging
import threading
from typing import Dict, List, Any, Optional

from dotenv import load_dotenv
from openai import (
    OpenAI,
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)

load_dotenv()

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv("AI_MODEL_NAME", "gpt-4o-mini")
REQUEST_TIMEOUT = 20  # seconds
MAX_RETRIES = 2

_client: Optional[OpenAI] = None
_client_lock = threading.Lock()


def _get_client() -> Optional[OpenAI]:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                api_key = os.getenv("OPENAI_API_KEY")
                if not api_key:
                    logger.warning("OPENAI_API_KEY not set. AI insights will be unavailable.")
                    return None
                _client = OpenAI(api_key=api_key, timeout=REQUEST_TIMEOUT, max_retries=MAX_RETRIES)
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


def _truncate(bullets: List[str], count: int = 8) -> List[str]:
    return [b for b in bullets if b][:count]


_INSIDER_KEYWORDS = ("purchase", "buy", "bought", "sale", "sell", "sold")

_DIRECTIVE_PATTERN = re.compile(
    r"(^(buy|sell|reduce|accumulate|avoid|add|trim|hold)\b)"
    r"|(\bpresents? an? (buy|sell)\b)"
    r"|(\b(buy|sell) opportunity\b)"
    r"|(\b(reduce|trim|add to|increase|cut) (your )?(exposure|position|holding)s?\b)"
    r"|(\bshould (buy|sell|reduce|accumulate|avoid)\b)",
    re.IGNORECASE,
)


# Materiality threshold (in percentage points): dividends below 3.5% are omitted
# from AI commentary facts to avoid spending bullets on immaterial yields (e.g.
# US mega-caps paying <1%). The underlying normalized percentage value is still
# computed accurately in data_fetchers.normalize_dividend_yield_pct() and used
# unchanged in valuation/database paths.
DIVIDEND_YIELD_MIN_PCT = 3.5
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
    "Consumer Defensive": "input cost inflation, pricing power, and volume trends in staple categories",
}


def _enrich_facts(facts: Dict[str, Any]) -> Dict[str, Any]:
    """Compute materiality in code so the model doesn't have to guess."""
    f = {k: v for k, v in (facts or {}).items() if v is not None}

    # Never expose numbers the prompt forbids quoting
    f.pop("mtfa_scores", None)
    if f.get("rebound_from_depressed_low"):
        f.pop("pct_from_52w_low", None)

    # Short interest is only worth a bullet when elevated
    sp = f.get("short_percent_of_float")
    if isinstance(sp, (int, float)) and sp < 5:
        f.pop("short_percent_of_float", None)

    # Target gap materiality
    up = f.get("analyst_target_upside_pct")
    if isinstance(up, (int, float)):
        if abs(up) < 10:
            f["target_gap_read"] = "price is close to the mean target"
        elif up > 0:
            f["target_gap_read"] = f"meaningful upside of {up:.1f}% to the mean target"
        else:
            f["target_gap_read"] = f"meaningful downside of {abs(up):.1f}% to the mean target"
        f.pop("analyst_target_upside_pct", None)

    # Pre-format prices with the explicit currency unit so the model never mixes £ and pence (GBX)
    price_unit = f.get("price_unit") or ""
    if f.get("currency") == "GBX" or "GBX" in price_unit or "pence" in price_unit.lower():
        for k in ("week_52_high_price", "week_52_low_price", "ma_200", "analyst_target_mean"):
            if isinstance(f.get(k), (int, float)):
                f[k] = f"{f[k]:,.2f}p"
    else:
        symbols = {"USD": "$", "GBP": "£", "GBp": "£", "GBX": "£", "EUR": "€", "CAD": "CA$", "JPY": "¥"}
        sym = symbols.get(f.get("currency"))
        if sym:
            for k in ("week_52_high_price", "week_52_low_price", "ma_200", "analyst_target_mean"):
                if isinstance(f.get(k), (int, float)):
                    f[k] = f"{sym}{f[k]:,.2f}"

    # Analyst sample size
    cons = f.get("analyst_consensus_latest")
    if isinstance(cons, dict):
        total = sum(v for v in cons.values() if isinstance(v, (int, float)))
        f["analyst_count"] = total
        if total < 8:
            f["analyst_sample_note"] = "small sample (fewer than 8 analysts)"

    # Technical read: diverging carries no direction; aligned means signals agree, not bullish
    align = f.get("mtfa_alignment")
    if align == "diverging":
        f["technical_read"] = "mixed signals across timeframes, no directional call"
    elif align == "aligned":
        f["technical_read"] = "daily, weekly and monthly signals agree (direction not implied)"

    # Insider transactions only count if explicitly a purchase or sale
    tx = f.get("latest_insider_transaction")
    if isinstance(tx, dict):
        text = f"{tx.get('transaction_type', '')} {tx.get('text', '')}".lower()
        if not any(k in text for k in _INSIDER_KEYWORDS):
            f.pop("latest_insider_transaction", None)

    dy = f.get("dividend_yield")
    if isinstance(dy, (int, float)):
        f["dividend_yield"] = f"{dy:.2f}%"
    
    return f


def _sanitize_bullets(bullets: List[str]) -> List[str]:
    """Drop any bullet that reads as a buy/sell instruction."""
    clean = []
    for b in bullets:
        if _DIRECTIVE_PATTERN.search(b):
            logger.info("AI insights: dropped directive bullet: %s", b)
            continue
        clean.append(b)
    return clean


def _build_prompt(symbol: str, facts: Dict[str, Any]) -> str:
    facts = _enrich_facts(facts)
    facts_str = "\n".join(f"- {k}: {v}" for k, v in facts.items())
    sector = facts.get("sector")
    industry = facts.get("industry")
    lens = SECTOR_LENS.get(sector, "the company's core business drivers")

    rebound_note = ""
    if facts.get("rebound_from_depressed_low"):
        rebound_note = (
            "- If rebound_from_depressed_low is true, describe the 52-week-low comparison "
            "using week_52_low_price, or as 'a strong rebound from a depressed low'. "
            "Do not quote a percentage for it.\n"
        )

    return (
        "You are a professional equity analyst writing neutral, fact-based notes. "
        f"Stock ticker: {symbol} (Sector: {sector or 'Unknown'}, Industry: {industry or 'Unknown'}).\n\n"
        f"Verified facts:\n{facts_str}\n\n"
        "Using ONLY the facts above, write between 3 and 7 concise bullet points, as many as the "
        "facts genuinely support. Do not pad. Only include an angle if its fact is present, "
        "in this order:\n"
        "1. Position relative to key levels: if both pct_from_52w_high and pct_from_52w_low "
        "(or rebound_from_depressed_low) are present, state both.\n"
        "2. Analyst sentiment and price target: describe the gap using target_gap_read, and the "
        "analyst counts if present.\n"
        "3. Dividend yield, insider transaction, earnings date, and short_percent_of_float "
        "(only if present).\n"
        "4. Trend and technicals: price versus ma_200, then the conclusion from technical_read "
        "or mtfa_alignment.\n"
        "5. Short-term price volatility change (short_term_price_volatility_change_pct) and/or "
        "daily trading volume change (daily_trading_volume_change_pct), ONLY if the exact field is "
        "present. Never confuse trading volume with price volatility.\n"
        f"6. One bullet framed through {lens}, ONLY if recent_headlines is present and the "
        "bullet directly references one of those headlines. If recent_headlines is absent, say nothing "
        "about news or unrelated headlines.\n\n"
        "Hard rules:\n"
        "- Do not invent any figures not listed above, and do not round or restate them differently.\n"
        "- Use each price, target and moving average exactly as written in the facts, including the "
        "stated price_unit / currency symbol already attached to it (never write £ for pence/GBX values, "
        "and never multiply or divide prices by 100).\n"
        "- Never tell the reader to buy, sell, hold, reduce, add, accumulate or avoid, and never give "
        "an overall verdict such as 'supportive', 'cautious', 'bullish' or 'bearish'.\n"
        "- Do not add a closing summary or recap bullet. End after the last fact-based bullet.\n"
        "- When target_gap_read says the price is close to the mean target, write exactly that and "
        "do not quote any gap percentage. Never describe the price as above or below the target "
        "unless target_gap_read says so.\n"
        "- When target_gap_read states a meaningful upside or downside, use that figure and direction "
        "exactly as given.\n"
        "- If analyst_sample_note is present, mention the small analyst sample.\n"
        "- Describe an insider transaction as a purchase or sale only as transaction_type states. "
        "Never infer confidence or intent from it.\n"
        "- If technical_read says the signals agree, write 'daily, weekly and monthly signals agree' "
        "and do not imply they are bullish or bearish.\n"
        "- Describe price versus ma_200 as 'trading above/below its 200-day average'.\n"
        "- If technicals are mixed or diverging, say the signals are mixed and give no directional view. "
        "Never use the term 'MTFA' and never quote individual timeframe scores.\n"
        "- If short_term_price_volatility_change_pct is present, call it 'short-term price volatility change'. "
        "Never call it volume or annual volatility, and do not infer market activity from it.\n"
        "- If daily_trading_volume_change_pct is present, call it 'daily trading volume change'. "
        "Never call it volatility.\n"
        "- State dividend yield as a figure only. Do not call it steady, reliable or supportive income.\n"
        "- If a fact is missing, silently drop that bullet. Never mention missing data.\n"
        f"{rebound_note}"
        "- Format: one bullet per line, no numbering, no markdown, plain text, under 25 words each."
    )
    


def generate_structured_insights(symbol: str, facts: Dict[str, Any]) -> Dict[str, Any]:
    """
    Request structured JSON claims from OpenAI so numeric claims can be audited
    programmatically. Uses a fixed claim taxonomy and returns prompt/raw metadata
    so audit runs can be saved and re-scored without calling the API again.
    """
    import json as _json

    temperature = 0.2
    enriched = _enrich_facts(facts or {})

    if not symbol:
        return {
            "claims": [],
            "bullets": ["No stock symbol provided."],
            "prompt": "",
            "raw_response": "",
            "model": MODEL_NAME,
            "temperature": temperature,
            "enriched_facts": enriched,
        }

    client = _get_client()
    if client is None:
        return {
            "claims": [],
            "bullets": ["AI insights unavailable: missing API key configuration."],
            "prompt": "",
            "raw_response": "",
            "model": MODEL_NAME,
            "temperature": temperature,
            "enriched_facts": enriched,
        }

    base_prompt = _build_prompt(symbol, facts or {})
    json_prompt = (
        base_prompt
        + "\n\nReturn ONLY a JSON object of the form:\n"
        '{"claims": [{"type": "price_range|analyst_target|analyst_count|upside|'
        'sma200|rsi|dividend_yield|volatility_change|volume_change|alignment|'
        'earnings_date|news|other", '
        '"numbers": [numeric_values_used], "text": "single concise factual sentence"}]}\n'
        "Use ONLY those exact claim type values. Put at most one main concept per claim where possible."
    )
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": json_prompt}],
            temperature=temperature,
            max_tokens=700,
            response_format={"type": "json_object"},
        )
        raw = getattr(response.choices[0].message, "content", None) or ""
        parsed = _json.loads(raw)
        claims = parsed.get("claims", []) if isinstance(parsed, dict) else []
        texts = [c.get("text", "").strip() for c in claims if isinstance(c, dict) and c.get("text")]
        texts = _sanitize_bullets(texts)
        return {
            "claims": claims,
            "bullets": _truncate(texts, 8) or ["No insights could be generated from the available data."],
            "prompt": json_prompt,
            "raw_response": raw,
            "model": MODEL_NAME,
            "temperature": temperature,
            "enriched_facts": enriched,
        }
    except Exception as e:
        logger.warning("Structured JSON AI call failed for %s (%s); falling back to text mode.", symbol, e)
        return {
            "claims": [],
            "bullets": generate_stock_insights(symbol, facts),
            "prompt": json_prompt,
            "raw_response": "",
            "model": MODEL_NAME,
            "temperature": temperature,
            "enriched_facts": enriched,
        }


def generate_stock_insights(symbol: str, facts: Dict[str, Any]) -> List[str]:
    """
    Generate 4-8 neutral, fact-grounded bullets for a stock.
    Always returns a non-empty list of strings, even on failure.
    """
    if not symbol:
        return ["No stock symbol provided."]

    client = _get_client()
    if client is None:
        return ["AI insights unavailable: missing API key configuration."]

    prompt = _build_prompt(symbol, facts or {})

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=500,
        )

        if not response or not getattr(response, "choices", None):
            logger.warning("AI insights: empty response from OpenAI for %s", symbol)
            return ["AI insight unavailable: empty response from model."]

        usage = getattr(response, "usage", None)
        if usage is not None:
            logger.info(
                "AI insights token usage for %s: prompt=%s completion=%s total=%s",
                symbol,
                getattr(usage, "prompt_tokens", None),
                getattr(usage, "completion_tokens", None),
                getattr(usage, "total_tokens", None),
            )

        choice = response.choices[0]
        text = getattr(choice.message, "content", None) or ""
        bullets = _parse_bullets(text)

        # A cut-off response leaves a partial last bullet; drop it
        if getattr(choice, "finish_reason", None) == "length" and len(bullets) > 1:
            bullets = bullets[:-1]

        bullets = _sanitize_bullets(bullets)
        bullets = _truncate(bullets, 8)

        return bullets or ["No insights could be generated from the available data."]

    except AuthenticationError as e:
        logger.error("OpenAI authentication failed for %s: %s", symbol, e)
        return ["AI insight unavailable: invalid API key configuration."]
    except RateLimitError as e:
        logger.warning("OpenAI rate limit reached for %s: %s", symbol, e)
        return ["AI insight unavailable: rate limit reached. Please try again shortly."]
    except APITimeoutError as e:
        logger.warning("OpenAI request timed out for %s: %s", symbol, e)
        return ["AI insight unavailable: request timed out. Please try again."]
    except APIConnectionError as e:
        logger.warning("OpenAI connection error for %s: %s", symbol, e)
        return ["AI insight unavailable: unable to reach AI service."]
    except Exception as e:
        logger.error("AI insights generation failed for %s: %s", symbol, e)
        return ["AI insight unavailable: an unexpected error occurred."]
        

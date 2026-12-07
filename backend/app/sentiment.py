"""Free market mood enrichment from GDELT headlines, India VIX and scan breadth.

The output is an explainable sentiment proxy, not a validated measure of investor
emotion. All external data is best-effort and carries availability metadata.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import httpx

POSITIVE = {
    "beats": 2, "beat": 1, "growth": 1, "upgrade": 2, "buyback": 2, "profit": 1,
    "surge": 2, "record high": 2, "strong": 1, "outperform": 2, "approval": 1,
    "order win": 2, "rally": 1, "positive": 1, "expansion": 1, "dividend": 1,
    "optimism": 1, "confidence": 1, "bullish": 2,
}
NEGATIVE = {
    "misses": -2, "miss": -1, "downgrade": -2, "fraud": -3, "probe": -2,
    "investigation": -2, "default": -3, "loss": -1, "crash": -3, "plunge": -2,
    "selloff": -2, "weak": -1, "layoff": -1, "penalty": -2, "ban": -2,
    "resign": -1, "resignation": -1, "recall": -1, "negative": -1,
    "fear": -1, "panic": -2, "uncertainty": -1, "risk-off": -2, "bearish": -2,
}
ALIASES = {
    "RELIANCE": ("reliance industries",), "HDFCBANK": ("hdfc bank",),
    "ICICIBANK": ("icici bank",), "INFY": ("infosys",),
    "TCS": ("tata consultancy services",), "SBIN": ("state bank of india",),
    "LT": ("larsen & toubro", "l&t"), "ITC": ("itc limited",),
    "AXISBANK": ("axis bank",), "KOTAKBANK": ("kotak mahindra bank",),
    "BAJFINANCE": ("bajaj finance",), "MARUTI": ("maruti suzuki",),
    "SUNPHARMA": ("sun pharmaceutical", "sun pharma"),
    "TATAMOTORS": ("tata motors",), "TATASTEEL": ("tata steel",),
}
RISK_TERMS = ("war", "attack", "sanction", "tariff", "rate hike", "inflation",
              "recession", "default", "crisis", "geopolitical", "terror", "conflict")


def _headline_score(text: str) -> int:
    value = text.lower()
    score = sum(weight for term, weight in POSITIVE.items() if term in value)
    score += sum(weight for term, weight in NEGATIVE.items() if term in value)
    return max(-3, min(3, score))


def _india_vix() -> dict[str, Any]:
    try:
        response = httpx.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/%5EINDIAVIX",
            params={"interval": "1d", "range": "5d"},
            headers={"User-Agent": "Mozilla/5.0 TradePilot research app"},
            timeout=8.0,
        )
        response.raise_for_status()
        chart = (response.json().get("chart", {}).get("result") or [None])[0]
        if not chart:
            return {"available": False}
        meta = chart.get("meta", {})
        values = (chart.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
        value = meta.get("regularMarketPrice") or next((v for v in reversed(values) if v is not None), None)
        if value is None:
            return {"available": False}
        value = float(value)
        if value < 13:
            mood, score = "LOW_FEAR", 72
        elif value < 18:
            mood, score = "NORMAL", 58
        elif value < 25:
            mood, score = "ELEVATED_FEAR", 38
        else:
            mood, score = "HIGH_FEAR", 20
        return {"available": True, "value": value, "mood": mood, "score": score,
                "as_of": datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc).isoformat()
                if meta.get("regularMarketTime") else None}
    except Exception as exc:
        return {"available": False, "error": str(exc)[:120]}


def fetch_market_sentiment(symbols: list[str], changes: dict[str, float | None] | None = None) -> dict[str, Any]:
    query = '(NSE OR Nifty OR Sensex OR "Indian stock market" OR RBI OR "India equities")'
    params = {"query": query, "mode": "ArtList", "format": "json",
              "maxrecords": "75", "timespan": "24h", "sort": "DateDesc"}
    try:
        response = httpx.get("https://api.gdeltproject.org/api/v2/doc/doc",
                             params=params, timeout=12.0,
                             headers={"User-Agent": "TradePilot personal research/1.0"})
        response.raise_for_status()
        payload = response.json()
        articles = payload.get("articles", []) or []
    except Exception as exc:
        articles = []
        news_error = str(exc)[:180]
    else:
        news_error = None

    scored = []
    for article in articles:
        title = str(article.get("title") or "")
        if title:
            scored.append((title, _headline_score(title), article))
    news_score = int(max(0, min(100, 50 + (sum(row[1] for row in scored) / len(scored) * 16)))) if scored else None

    valid_changes = [float(v) for v in (changes or {}).values() if v is not None]
    breadth = None
    if valid_changes:
        advancing = sum(1 for value in valid_changes if value > 0)
        declining = sum(1 for value in valid_changes if value < 0)
        breadth = {"advancing": advancing, "declining": declining,
                   "unchanged": len(valid_changes) - advancing - declining,
                   "advance_ratio": advancing / len(valid_changes),
                   "score": int(round(100 * advancing / len(valid_changes)))}

    vix = _india_vix()
    components: list[tuple[float, float]] = []
    if news_score is not None:
        components.append((news_score, 0.50))
    if breadth is not None:
        components.append((breadth["score"], 0.25))
    if vix.get("available"):
        components.append((vix["score"], 0.25))
    total_weight = sum(weight for _, weight in components)
    score = int(round(sum(value * weight for value, weight in components) / total_weight)) if total_weight else 50
    available = bool(components)
    titles_text = " ".join(row[0] for row in scored).lower()
    risk_event = any(term in titles_text for term in RISK_TERMS) or (
        vix.get("available") and float(vix.get("value", 0)) >= 25
    )
    label = "POSITIVE" if score >= 60 else "NEGATIVE / FEARFUL" if score <= 40 else "MIXED / NEUTRAL"

    by_symbol: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        aliases = ALIASES.get(symbol, ())
        matching = [row for row in scored if re.search(rf"\b{re.escape(symbol)}\b", row[0], re.I)
                    or any(alias in row[0].lower() for alias in aliases)]
        if matching:
            local_news = int(max(0, min(100, 50 + (sum(row[1] for row in matching) / len(matching) * 16))))
            local_score = int(round(local_news * 0.5 + score * 0.5))
        else:
            local_score = score
        by_symbol[symbol] = {"score": local_score, "article_count": len(matching),
                             "matched_headlines": [row[0] for row in matching[:3]],
                             "scope": "ticker_plus_market_context" if matching else "broad_market_fallback"}

    return {
        "available": available, "score": score, "label": label,
        "article_count": len(scored), "risk_event": bool(risk_event),
        "source": "GDELT DOC 2.0 + Yahoo India VIX + scanned-watchlist breadth",
        "as_of": datetime.now(timezone.utc).isoformat(),
        "components": {"headline_score": news_score, "india_vix": vix, "watchlist_breadth": breadth},
        "articles": [{"title": row[0], "tone_score": row[1],
                      "url": row[2].get("url"), "domain": row[2].get("domain"),
                      "seen_date": row[2].get("seendate")} for row in scored[:20]],
        "by_symbol": by_symbol,
        "error": news_error,
        "note": "News lexicon + India VIX + scanned-watchlist breadth proxy. Not a validated investor-emotion measure; coverage is biased and can be manipulated.",
    }

"""Free news sentiment enrichment using GDELT DOC 2.0.

Headlines are a weak/noisy proxy for investor emotion. The output includes
coverage count and freshness so consumers can avoid treating silence as neutral.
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
}
NEGATIVE = {
    "misses": -2, "miss": -1, "downgrade": -2, "fraud": -3, "probe": -2,
    "investigation": -2, "default": -3, "loss": -1, "crash": -3, "plunge": -2,
    "selloff": -2, "weak": -1, "layoff": -1, "penalty": -2, "ban": -2,
    "resign": -1, "resignation": -1, "recall": -1, "negative": -1,
}
RISK_TERMS = ("war", "attack", "sanction", "tariff", "rate hike", "inflation",
              "recession", "default", "crisis", "geopolitical", "terror", "conflict")


def _headline_score(text: str) -> int:
    value = text.lower()
    score = sum(weight for term, weight in POSITIVE.items() if term in value)
    score += sum(weight for term, weight in NEGATIVE.items() if term in value)
    return max(-3, min(3, score))


def fetch_market_sentiment(symbols: list[str]) -> dict[str, Any]:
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
        return {"available": False, "score": 50, "label": "UNAVAILABLE",
                "article_count": 0, "risk_event": False, "error": str(exc)[:180],
                "source": "GDELT DOC 2.0", "as_of": datetime.now(timezone.utc).isoformat(),
                "note": "Sentiment unavailable; technical score is not sentiment-adjusted."}

    scored = []
    for article in articles:
        title = str(article.get("title") or "")
        if not title:
            continue
        scored.append((title, _headline_score(title), article))
    if scored:
        average = sum(row[1] for row in scored) / len(scored)
        score = int(max(0, min(100, 50 + average * 16)))
    else:
        score = 50
    titles = [row[0] for row in scored]
    risk_event = any(term in " ".join(titles).lower() for term in RISK_TERMS)
    by_symbol: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        matching = [row for row in scored if re.search(rf"\b{re.escape(symbol)}\b", row[0], re.I)]
        if matching:
            avg = sum(row[1] for row in matching) / len(matching)
            local_score = int(max(0, min(100, 50 + avg * 16)))
        else:
            local_score = score
        by_symbol[symbol] = {"score": local_score, "article_count": len(matching),
                             "matched_headlines": [row[0] for row in matching[:3]],\n                             "scope": "ticker" if matching else "broad_market_fallback"}
    label = "POSITIVE" if score >= 60 else "NEGATIVE" if score <= 40 else "MIXED / NEUTRAL"
    return {"available": bool(scored), "score": score, "label": label,
            "article_count": len(scored), "risk_event": risk_event,
            "source": "GDELT DOC 2.0", "as_of": datetime.now(timezone.utc).isoformat(),
            "articles": [{"title": row[0], "tone_score": row[1],
                          "url": row[2].get("url"), "domain": row[2].get("domain"),
                          "seen_date": row[2].get("seendate")} for row in scored[:20]],
            "by_symbol": by_symbol,
            "note": "Headline lexicon proxy, not a validated investor-emotion measure. Coverage and tone can be biased."}

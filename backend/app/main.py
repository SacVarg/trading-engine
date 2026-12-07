"""Private, read-only NSE research API for TradePilot."""
from __future__ import annotations

import os
import secrets
import threading
import time
from datetime import datetime
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query

from .scanner import scan_market
from .upstox import UpstoxError, UpstoxProvider

load_dotenv()
app = FastAPI(
    title="TradePilot Market Research API",
    version="1.1.0",
    description="Private personal NSE stock scanner. Read-only: no broker order placement.",
)

_cache: dict[str, Any] = {"at": 0.0, "key": None, "payload": None}
_cache_lock = threading.Lock()


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    expected = os.getenv("APP_API_KEY", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="Backend is not configured: set a private APP_API_KEY of at least 32 characters.")
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key.")


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "provider_configured": bool(os.getenv("UPSTOX_ACCESS_TOKEN")),
        "api_key_configured": len(os.getenv("APP_API_KEY", "")) >= 32,
        "server_time": datetime.now().astimezone().isoformat(),
    }


@app.get("/api/v1/scan/top", dependencies=[Depends(require_api_key)])
def top_scan(
    limit: int = Query(default=10, ge=1, le=10),
    risk_budget: float = Query(default=500.0, ge=50, le=100000),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    if not os.getenv("UPSTOX_ACCESS_TOKEN"):
        raise HTTPException(status_code=503, detail="Market provider not connected. Configure UPSTOX_ACCESS_TOKEN on the backend.")
    ttl = max(0, min(600, int(os.getenv("CACHE_SECONDS", "90"))))
    cache_key = (limit, float(risk_budget))
    with _cache_lock:
        now = time.time()
        if not refresh and _cache["payload"] is not None and _cache["key"] == cache_key and now - _cache["at"] < ttl:
            payload = dict(_cache["payload"])
            payload["cache_hit"] = True
            return payload
    provider = None
    try:
        provider = UpstoxProvider(os.environ["UPSTOX_ACCESS_TOKEN"])
        payload = scan_market(provider, limit=limit, risk_budget=risk_budget)
        payload["cache_hit"] = False
        with _cache_lock:
            _cache["at"] = time.time()
            _cache["key"] = cache_key
            _cache["payload"] = payload
        return payload
    except UpstoxError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        if provider is not None:
            provider.close()


@app.get("/api/v1/methodology", dependencies=[Depends(require_api_key)])
def methodology() -> dict[str, Any]:
    return {
        "scoring": {
            "daily_trend": ["EMA 9/20/50/200", "SMA 20/50"],
            "momentum": ["RSI 14", "MACD 12/26/9", "Stochastic 14/3", "CCI 20", "Williams %R 14", "MFI 14", "ROC 10"],
            "trend_strength": ["ADX 14", "+DI/-DI"],
            "volatility": ["ATR 14", "Bollinger Bands 20/2"],
            "volume": ["20-day median volume comparison", "OBV"],
            "intraday_confirmation": ["5-minute VWAP", "5-minute EMA 9/20", "5-minute ATR"],
            "trade_plan": ["Breakout trigger over last completed 5-minute high", "ATR/VWAP-derived stop", "1R and 2R targets", "risk-budget quantity estimate"],
        },
        "limitations": [
            "Rules-based scoring; not an ML model or a guarantee of positive returns.",
            "No fundamental analysis, news sentiment, market breadth, slippage, taxes, or brokerage costs yet.",
            "Only the configured liquid NSE watchlist is scanned; it is not every NSE listing.",
            "Signals are disabled when current-session five-minute data is stale or the market is closed.",
            "The current integration uses live quote snapshots and five-minute candle REST calls; continuous WebSocket tick streaming is a follow-on enhancement.",
            "Read-only architecture: this API cannot place orders.",
        ],
    }

"""Private, read-only NSE research API for TradePilot."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel

from .provider_config import get_active_provider, set_active_provider
from .providers import ProviderError, make_provider
from .scanner import scan_market
from .upstox import UpstoxError

load_dotenv()
app = FastAPI(
    title="TradePilot Market Research API",
    version="2.0.0",
    description="Private personal NSE research service. Read-only: no broker order placement.",
)
_cache: dict[str, Any] = {"at": 0.0, "key": None, "payload": None}
_cache_lock = threading.Lock()
_kite_states: dict[str, float] = {}
_kite_state_lock = threading.Lock()


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    expected = os.getenv("APP_API_KEY", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="Backend is not configured: set a private APP_API_KEY of at least 32 characters.")
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key.")


class ProviderSelection(BaseModel):
    provider: str


def _kite_token_path() -> Path:
    return Path(os.getenv("DATA_CACHE_DIR", ".cache")) / "kite_access_token.json"


def _provider_rows() -> list[dict[str, Any]]:
    kite_token = os.getenv("KITE_ACCESS_TOKEN", "").strip()
    if not kite_token:
        try:
            kite_token = json.loads(_kite_token_path().read_text()).get("access_token", "")
        except (OSError, ValueError, AttributeError):
            kite_token = ""
    return [
        {"id": "free_yahoo", "name": "Free historical / delayed (Yahoo Finance)",
         "available": True, "connected": True, "description": "Free best-effort NSE chart history and delayed/variable intraday data. No reliable live execution signals."},
        {"id": "kite", "name": "Zerodha Kite Connect (optional paid)",
         "available": bool(os.getenv("KITE_API_KEY") and os.getenv("KITE_API_SECRET")),
         "connected": bool(kite_token), "description": "Requires Kite Connect subscription and daily broker login. Credentials remain on backend."},
        {"id": "upstox", "name": "Upstox (optional)",
         "available": bool(os.getenv("UPSTOX_ACCESS_TOKEN")),
         "connected": bool(os.getenv("UPSTOX_ACCESS_TOKEN")), "description": "Existing optional Upstox adapter; private personal use only."},
    ]


@app.get("/health")
def health() -> dict[str, Any]:
    active = get_active_provider()
    rows = _provider_rows()
    selected = next((row for row in rows if row["id"] == active), rows[0])
    return {
        "status": "ok", "provider": active, "provider_configured": selected["connected"],
        "api_key_configured": len(os.getenv("APP_API_KEY", "")) >= 32,
        "server_time": datetime.now().astimezone().isoformat(),
    }


@app.get("/api/v1/providers", dependencies=[Depends(require_api_key)])
def providers() -> dict[str, Any]:
    return {"active": get_active_provider(), "providers": _provider_rows(),
            "credentials_note": "Broker API secrets and access tokens are stored only on the backend, never in the Android app."}


@app.post("/api/v1/providers/active", dependencies=[Depends(require_api_key)])
def select_provider(selection: ProviderSelection) -> dict[str, Any]:
    try:
        requested = selection.provider.strip().lower()
        # Validate before persisting so a failed connection cannot strand the app on an unusable source.
        if requested != "free_yahoo":
            provider = make_provider(requested)
            provider.close()
        active = set_active_provider(requested)
        with _cache_lock:
            _cache.update({"at": 0.0, "key": None, "payload": None})
        return {"active": active, "providers": _provider_rows()}
    except (ValueError, ProviderError, UpstoxError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/providers/kite/login", dependencies=[Depends(require_api_key)])
def kite_login() -> dict[str, Any]:
    api_key = os.getenv("KITE_API_KEY", "").strip()
    api_secret = os.getenv("KITE_API_SECRET", "").strip()
    redirect_url = os.getenv("KITE_REDIRECT_URL", "").strip()
    if not api_key or not api_secret or not redirect_url.startswith("https://"):
        raise HTTPException(status_code=503, detail="Configure KITE_API_KEY, KITE_API_SECRET and HTTPS KITE_REDIRECT_URL on the backend; register the same redirect URL in Kite developer settings.")
    state = secrets.token_urlsafe(32)
    with _kite_state_lock:
        now = time.time()
        for old, expiry in list(_kite_states.items()):
            if expiry < now:
                _kite_states.pop(old, None)
        _kite_states[state] = now + 600
    login_url = "https://kite.zerodha.com/connect/login?v=3&" + urlencode({
        "api_key": api_key, "redirect_params": urlencode({"state": state})
    })
    return {"login_url": login_url, "expires_in_seconds": 600,
            "instruction": "Open this URL, sign in to Zerodha, and allow the registered redirect to return to this backend."}


@app.get("/api/v1/providers/kite/callback")
def kite_callback(request_token: str = Query(...), state: str = Query(...)) -> dict[str, Any]:
    with _kite_state_lock:
        expiry = _kite_states.pop(state, None)
    if not expiry or expiry < time.time():
        raise HTTPException(status_code=400, detail="Kite login state is invalid or expired. Start the login again.")
    api_key = os.getenv("KITE_API_KEY", "").strip()
    api_secret = os.getenv("KITE_API_SECRET", "").strip()
    if not api_key or not api_secret:
        raise HTTPException(status_code=503, detail="Kite API credentials are not configured on the backend.")
    checksum = hashlib.sha256(f"{api_key}{request_token}{api_secret}".encode()).hexdigest()
    try:
        response = httpx.post("https://api.kite.trade/session/token",
                              data={"api_key": api_key, "request_token": request_token, "checksum": checksum},
                              timeout=15.0)
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "success" or not payload.get("data", {}).get("access_token"):
            raise ValueError(payload.get("message", "Kite token exchange failed"))
        token = payload["data"]["access_token"]
        path = _kite_token_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"access_token": token, "login_time": payload["data"].get("login_time")}), encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return {"status": "connected", "provider": "kite",
                "message": "Kite session connected. The access token expires at 6 AM on the next day; repeat login when required. You can return to TradePilot."}
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=502, detail=f"Kite authentication failed: {str(exc)[:200]}") from exc


@app.get("/api/v1/scan/top", dependencies=[Depends(require_api_key)])
def top_scan(
    limit: int = Query(default=10, ge=1, le=10),
    risk_budget: float = Query(default=500.0, ge=50, le=100000),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    active = get_active_provider()
    ttl = max(0, min(600, int(os.getenv("CACHE_SECONDS", "90"))))
    cache_key = (active, limit, float(risk_budget))
    with _cache_lock:
        now = time.time()
        if not refresh and _cache["payload"] is not None and _cache["key"] == cache_key and now - _cache["at"] < ttl:
            payload = dict(_cache["payload"])
            payload["cache_hit"] = True
            return payload
    provider = None
    try:
        provider = make_provider(active)
        payload = scan_market(provider, limit=limit, risk_budget=risk_budget)
        payload["cache_hit"] = False
        with _cache_lock:
            _cache.update({"at": time.time(), "key": cache_key, "payload": payload})
        return payload
    except (ProviderError, UpstoxError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        if provider is not None:
            provider.close()


@app.get("/api/v1/methodology", dependencies=[Depends(require_api_key)])
def methodology() -> dict[str, Any]:
    return {
        "technical": {
            "trend": ["EMA 9/20/50/200", "SMA 20/50", "swing structure"],
            "momentum": ["RSI 14", "MACD 12/26/9", "Stochastic 14/3", "CCI 20", "Williams %R 14", "MFI 14", "ROC 10"],
            "trend_strength": ["ADX 14", "+DI/-DI"],
            "volatility": ["ATR 14", "Bollinger Bands 20/2"],
            "volume": ["20-day median volume comparison", "OBV"],
            "levels": ["5-bar swing pivot support/resistance zones clustered by ATR"],
            "intraday": ["5-minute VWAP", "5-minute EMA 9/20", "5-minute ATR"],
            "trade_plan": ["breakout trigger", "ATR/VWAP stop", "1R/2R targets", "risk-budget quantity"],
        },
        "sentiment": ["GDELT news headlines", "positive/negative and emotional headline lexicon", "India VIX fear gauge", "scanned-watchlist advance/decline breadth", "broad event-risk flag", "company-alias headline matching"],
        "ranking": "70% technical + 30% headline sentiment when sentiment is available; technical-only fallback otherwise",
        "limitations": [
            "Yahoo free chart data is best-effort, may be delayed or unavailable, and is not an exchange-authorized live feed.",
            "Free provider never produces BUY_SETUP signals because quote timing and intraday freshness cannot be relied on.",
            "GDELT headline tone is a noisy proxy, not a validated measure of investor emotion; missing news is not neutral evidence.",
            "Rules-based scoring is not a trained ML model and has not been proven profitable.",
            "No order placement or broker execution is implemented.",
            "The default watchlist is a configured liquid NSE subset, not every NSE listing.",
            "No slippage, brokerage, taxes, fundamentals or point-in-time backtesting yet.",
        ],
    }

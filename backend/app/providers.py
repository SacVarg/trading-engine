"""Provider adapters with one normalized candle/quote contract.

The free Yahoo adapter is best-effort research data, not an exchange-authorized
real-time feed. It is deliberately labelled delayed/unverified. Kite and
Upstox adapters require private server-side credentials.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import time

from .upstox import UpstoxProvider, UpstoxError


class ProviderError(RuntimeError):
    pass


class YahooFinanceProvider:
    supports_live_entries = False
    name = "Yahoo Finance (free)"
    mode = "free Yahoo Finance chart data; delayed/availability varies; not an exchange-authorized live feed"

    def __init__(self):
        self._cache: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
        self.client = httpx.Client(
            headers={"User-Agent": "Mozilla/5.0 TradePilot research app"},
            timeout=httpx.Timeout(20.0, connect=10.0),
        )

    def close(self):
        self.client.close()

    def _chart(self, symbol: str, interval: str, period: str) -> dict[str, Any]:
        cache_key = (symbol, interval, period)
        cached = self._cache.get(cache_key)
        if cached and time.time() - cached[0] < 60:
            return cached[1]
        ticker = symbol if symbol.endswith(".NS") else f"{symbol}.NS"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
        try:
            response = self.client.get(url, params={"interval": interval, "range": period, "events": "div,splits"})
            response.raise_for_status()
            payload = response.json()
            result = payload.get("chart", {}).get("result") or []
            if not result:
                raise ProviderError(f"No Yahoo Finance chart data returned for {symbol}")
            self._cache[cache_key] = (time.time(), result[0])
            return result[0]
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Free market data request failed for {symbol}: {exc}") from exc

    def instruments(self):
        symbols = [s.strip().upper() for s in os.getenv("UNIVERSE_SYMBOLS", "").split(",") if s.strip()]
        if not symbols:
            from .scanner import DEFAULT_SYMBOLS
            symbols = DEFAULT_SYMBOLS
        return [{"segment": "NSE_EQ", "instrument_type": "EQ", "trading_symbol": s,
                 "instrument_key": s, "name": s} for s in symbols[:15]]

    def _candles(self, symbol: str, interval: str, period: str) -> list[list[Any]]:
        result = self._chart(symbol, interval, period)
        timestamps = result.get("timestamp") or []
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        opens, highs, lows = quote.get("open") or [], quote.get("high") or [], quote.get("low") or []
        closes, volumes = quote.get("close") or [], quote.get("volume") or []
        rows = []
        for i, stamp in enumerate(timestamps):
            values = [opens[i], highs[i], lows[i], closes[i], volumes[i]]
            if any(v is None for v in values):
                continue
            rows.append([datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
                         float(opens[i]), float(highs[i]), float(lows[i]),
                         float(closes[i]), float(volumes[i] or 0), 0])
        return rows

    def quotes(self, instrument_keys: list[str]) -> dict[str, dict[str, Any]]:
        result = {}
        for symbol in instrument_keys:
            try:
                chart = self._chart(symbol, "1d", "2y")
            except ProviderError:
                continue
            meta = chart.get("meta", {})
            price = meta.get("regularMarketPrice")
            previous = meta.get("chartPreviousClose") or meta.get("previousClose")
            if price is None:
                candles = self._candles(symbol, "1d", "5d")
                if not candles:
                    continue
                price = candles[-1][4]
            result[symbol] = {
                "instrument_token": symbol,
                "last_price": float(price),
                "ohlc": {"close": float(previous or 0)},
                "timestamp": datetime.fromtimestamp(meta.get("regularMarketTime"), timezone.utc).isoformat()
                    if meta.get("regularMarketTime") else None,
                "last_trade_time": None,
            }
        return result

    def daily_candles(self, instrument_key: str, lookback_days: int = 420):
        # Yahoo's chart API limits daily history to the selected range and may
        # revise/adjust history. This is suitable for exploratory analysis.
        period = "2y" if lookback_days > 365 else "1y"
        return self._candles(instrument_key, "1d", period)

    def intraday_candles(self, instrument_key: str, interval: int = 5):
        rows = self._candles(instrument_key, f"{interval}m", "5d")
        if not rows:
            return rows
        # Yahoo returns several sessions; VWAP must be calculated only for
        # the most recent available trading session, not across five days.
        latest_day = datetime.fromisoformat(rows[-1][0]).astimezone(ZoneInfo("Asia/Kolkata")).date()
        return [row for row in rows
                if datetime.fromisoformat(row[0]).astimezone(ZoneInfo("Asia/Kolkata")).date() == latest_day]


class KiteProvider:
    supports_live_entries = True
    name = "Zerodha Kite Connect"
    mode = "Kite Connect REST quotes + historical candles; account token expires daily"

    def __init__(self):
        api_key = os.getenv("KITE_API_KEY", "").strip()
        access_token = os.getenv("KITE_ACCESS_TOKEN", "").strip()
        if not access_token:
            try:
                import json
                from pathlib import Path
                access_token = json.loads((Path(os.getenv("DATA_CACHE_DIR", ".cache")) / "kite_access_token.json").read_text()).get("access_token", "")
            except (OSError, ValueError, AttributeError):
                access_token = ""
        if not api_key or not access_token:
            raise ProviderError("Kite is not connected. Configure KITE_API_KEY and KITE_ACCESS_TOKEN securely on the backend.")
        self.client = httpx.Client(base_url="https://api.kite.trade",
            headers={"X-Kite-Version": "3", "Authorization": f"token {api_key}:{access_token}"},
            timeout=httpx.Timeout(20.0, connect=10.0))
        self._tokens: dict[str, str] = {}

    def close(self):
        self.client.close()

    def _get(self, path: str, params=None):
        try:
            response = self.client.get(path, params=params)
            response.raise_for_status()
            data = response.json()
            if data.get("status") != "success":
                raise ProviderError(str(data.get("message", "Kite request failed")))
            return data.get("data")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                raise ProviderError("Kite access token is invalid or expired. Re-authenticate in Kite and update the backend token.") from exc
            raise ProviderError(f"Kite API error: HTTP {exc.response.status_code}") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Kite connection error: {exc}") from exc

    def instruments(self):
        try:
            response = self.client.get("https://api.kite.trade/instruments/NSE")
            response.raise_for_status()
            import csv, io
            rows = list(csv.DictReader(io.StringIO(response.text)))
            rows = [r for r in rows if r.get("segment") == "NSE" and r.get("instrument_type") == "EQ"]
            self._tokens = {r["tradingsymbol"]: r["instrument_token"] for r in rows}
            return [{"segment": "NSE_EQ", "instrument_type": "EQ", "trading_symbol": r["tradingsymbol"],
                     "instrument_key": r["tradingsymbol"], "name": r.get("name") or r["tradingsymbol"]}
                    for r in rows]
        except (httpx.HTTPError, KeyError) as exc:
            raise ProviderError(f"Could not load Kite NSE instrument master: {exc}") from exc

    def quotes(self, instrument_keys):
        data = self._get("/quote", {"i": [f"NSE:{s}" for s in instrument_keys]}) or {}
        result = {}
        for key, row in data.items():
            symbol = key.split(":", 1)[-1]
            result[symbol] = {"instrument_token": symbol, "last_price": row.get("last_price"),
                "ohlc": row.get("ohlc", {}), "timestamp": row.get("timestamp"),
                "last_trade_time": None}
        return result

    def _history(self, symbol, interval, start, end):
        token = self._tokens.get(symbol)
        if not token:
            raise ProviderError(f"Kite instrument token missing for {symbol}")
        rows = self._get(f"/instruments/historical/{token}/{interval}",
                         {"from": start.strftime("%Y-%m-%d %H:%M:%S"),
                          "to": end.strftime("%Y-%m-%d %H:%M:%S")}) or []
        return [[r["date"], r["open"], r["high"], r["low"], r["close"], r.get("volume", 0), r.get("oi", 0)]
                for r in rows]

    def daily_candles(self, instrument_key, lookback_days=420):
        end = datetime.now()
        return self._history(instrument_key, "day", end - timedelta(days=lookback_days), end)

    def intraday_candles(self, instrument_key, interval=5):
        end = datetime.now()
        return self._history(instrument_key, f"{interval}minute", end - timedelta(days=5), end)


def make_provider(name: str):
    provider = (name or "free_yahoo").lower()
    if provider in ("free", "free_yahoo", "yahoo"):
        return YahooFinanceProvider()
    if provider == "kite":
        return KiteProvider()
    if provider == "upstox":
        token = os.getenv("UPSTOX_ACCESS_TOKEN", "")
        if not token:
            raise ProviderError("Upstox access token is not configured on the backend.")
        return UpstoxProvider(token)
    raise ProviderError(f"Unknown market provider: {provider}")

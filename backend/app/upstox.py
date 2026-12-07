"""Private Upstox market-data adapter. No order-placement methods are implemented."""
from __future__ import annotations

import gzip
import json
import os
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

BASE_URL = "https://api.upstox.com"
INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
CACHE_DIR = Path(os.getenv("DATA_CACHE_DIR", ".cache"))
INSTRUMENTS_CACHE = CACHE_DIR / "upstox-nse-instruments.json"
INSTRUMENTS_TTL = 6 * 60 * 60


class UpstoxError(RuntimeError):
    pass


class UpstoxProvider:
    supports_live_entries = True
    name = "Upstox"
    mode = "Upstox quote snapshots + historical daily and intraday candles"
    def __init__(self, access_token: str):
        if not access_token:
            raise UpstoxError("UPSTOX_ACCESS_TOKEN is not configured")
        self.client = httpx.Client(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(20.0, connect=10.0),
        )

    def close(self) -> None:
        self.client.close()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self.client.get(path, params=params)
        if response.status_code in (401, 403):
            raise UpstoxError("Upstox rejected the access token. Generate a fresh personal token and restart the backend.")
        if response.status_code == 429:
            raise UpstoxError("Upstox rate limit reached. Wait before scanning again.")
        try:
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            detail = response.text[:400] if response is not None else str(exc)
            raise UpstoxError(f"Upstox API request failed: {detail}") from exc
        if payload.get("status") == "error":
            raise UpstoxError(str(payload.get("errors", payload)))
        return payload

    def instruments(self) -> list[dict[str, Any]]:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        if INSTRUMENTS_CACHE.exists() and time.time() - INSTRUMENTS_CACHE.stat().st_mtime < INSTRUMENTS_TTL:
            try:
                return json.loads(INSTRUMENTS_CACHE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass

        try:
            response = httpx.get(INSTRUMENTS_URL, timeout=30.0)
            response.raise_for_status()
            raw = response.content
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            rows = json.loads(raw.decode("utf-8"))
            if not isinstance(rows, list):
                raise ValueError("Instrument master was not a JSON array")
            INSTRUMENTS_CACHE.write_text(json.dumps(rows), encoding="utf-8")
            return rows
        except (httpx.HTTPError, OSError, ValueError, gzip.BadGzipFile) as exc:
            raise UpstoxError(f"Could not refresh Upstox's official NSE instrument master: {exc}") from exc

    def quotes(self, instrument_keys: list[str]) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for offset in range(0, len(instrument_keys), 500):
            batch = instrument_keys[offset:offset + 500]
            payload = self._get("/v2/market-quote/quotes", {"instrument_key": ",".join(batch)})
            for quote_row in payload.get("data", {}).values():
                token = quote_row.get("instrument_token")
                if token:
                    result[token] = quote_row
        return result

    def daily_candles(self, instrument_key: str, lookback_days: int = 420) -> list[list[Any]]:
        end = date.today()
        start = end - timedelta(days=lookback_days)
        key = quote(instrument_key, safe="")
        payload = self._get(f"/v3/historical-candle/{key}/days/1/{end.isoformat()}/{start.isoformat()}")
        return payload.get("data", {}).get("candles", [])

    def intraday_candles(self, instrument_key: str, interval: int = 5) -> list[list[Any]]:
        key = quote(instrument_key, safe="")
        payload = self._get(f"/v3/historical-candle/intraday/{key}/minutes/{interval}")
        return payload.get("data", {}).get("candles", [])

"""Market scan orchestration and explainable setup ranking."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, time as wall_time
from zoneinfo import ZoneInfo
from typing import Any

from .indicators import build_frame, daily_indicators, intraday_indicators, score_setup, support_resistance
from .providers import ProviderError
from .sentiment import fetch_market_sentiment

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_SYMBOLS = [
    "RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "SBIN", "LT", "ITC", "AXISBANK", "KOTAKBANK",
    "BAJFINANCE", "MARUTI", "SUNPHARMA", "TATAMOTORS", "TATASTEEL", "NTPC", "POWERGRID", "ONGC",
    "COALINDIA", "ADANIPORTS", "HINDUNILVR", "HINDALCO", "JSWSTEEL", "ULTRACEMCO", "ASIANPAINT",
    "BAJAJFINSV", "TECHM", "WIPRO", "GRASIM", "INDUSINDBK", "DRREDDY", "CIPLA", "APOLLOHOSP",
    "EICHERMOT", "HEROMOTOCO", "M&M", "TRENT", "BEL", "SHRIRAMFIN", "DMART", "BRITANNIA",
    "NESTLEIND", "PIDILITIND", "SBILIFE", "HDFCLIFE", "BAJAJ-AUTO", "IOC", "IRCTC", "HAL", "LTIM",
]


def configured_symbols() -> list[str]:
    raw = os.getenv("UNIVERSE_SYMBOLS", "")
    symbols = [part.strip().upper() for part in raw.split(",") if part.strip()] if raw.strip() else DEFAULT_SYMBOLS
    max_symbols = max(1, min(100, int(os.getenv("MAX_SCAN_SYMBOLS", "50"))))
    return list(dict.fromkeys(symbols))[:max_symbols]


def _current_session(now: datetime, latest_candle: datetime | None) -> bool:
    local = now.astimezone(IST)
    if local.weekday() >= 5 or not (wall_time(9, 15) <= local.time() <= wall_time(15, 30)):
        return False
    if latest_candle is None:
        return False
    candle_local = latest_candle.astimezone(IST)
    age_seconds = (local - candle_local).total_seconds()
    return candle_local.date() == local.date() and -60 <= age_seconds <= 20 * 60


def _quote_time(quote_row: dict[str, Any]) -> str | None:
    ms = quote_row.get("last_trade_time")
    if ms:
        try:
            return datetime.fromtimestamp(int(ms) / 1000, tz=IST).isoformat()
        except (TypeError, ValueError, OSError):
            pass
    return quote_row.get("timestamp")


def scan_market(provider: Any, limit: int = 10, risk_budget: float = 500.0) -> dict[str, Any]:
    symbols = configured_symbols()
    master = provider.instruments()
    wanted = set(symbols)
    selected = [
        row for row in master
        if row.get("segment") == "NSE_EQ"
        and row.get("instrument_type") == "EQ"
        and row.get("trading_symbol") in wanted
        and row.get("security_type", "NORMAL") not in ("SME", "PREF")
    ]
    by_symbol = {row["trading_symbol"]: row for row in selected if row.get("instrument_key")}
    if not by_symbol:
        raise UpstoxError("No configured symbols matched Upstox's current NSE equity instrument master.")

    keys = [by_symbol[s]["instrument_key"] for s in symbols if s in by_symbol]
    quote_rows = provider.quotes(keys)
    now = datetime.now(IST)
    results: list[dict[str, Any]] = []
    failures: list[str] = []

    def load_one(symbol: str) -> tuple[str, list[list[Any]], list[list[Any]]]:
        instrument_key = by_symbol[symbol]["instrument_key"]
        return symbol, provider.daily_candles(instrument_key), provider.intraday_candles(instrument_key, 5)

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(load_one, symbol): symbol for symbol in symbols if symbol in by_symbol}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                symbol, daily_raw, intraday_raw = future.result()
                row = by_symbol[symbol]
                key = row["instrument_key"]
                quote_row = quote_rows.get(key)
                if not quote_row:
                    failures.append(f"{symbol}: no current quote")
                    continue
                price = float(quote_row.get("last_price") or 0)
                if price <= 0:
                    failures.append(f"{symbol}: quote has no positive last price")
                    continue
                daily_frame = build_frame(daily_raw)
                intraday_frame = build_frame(intraday_raw)
                if len(daily_frame) < 60 or len(intraday_frame) < 3:
                    failures.append(f"{symbol}: not enough daily or intraday candles")
                    continue
                daily = daily_indicators(daily_frame)
                intra = intraday_indicators(intraday_frame)
                latest_ts = intraday_frame["timestamp"].iloc[-1].to_pydatetime()
                current = _current_session(now, latest_ts) and bool(getattr(provider, 'supports_live_entries', False))
                signal = score_setup(daily, intra, price, current, risk_budget)
                if not getattr(provider, "supports_live_entries", False):
                    signal["action"] = "WATCH" if signal["score"] >= 55 else "AVOID" if signal["score"] >= 35 else "NO_TRADE"
                    signal["entry_trigger"] = signal["stop_loss"] = signal["target_1r"] = signal["target_2r"] = None
                    signal["suggested_quantity"] = 0
                    signal["reasons"].append("Free data is delayed/unverified; this is a research watchlist candidate, not an executable entry signal")
                prev_close = float(quote_row.get("ohlc", {}).get("close") or 0)
                levels = support_resistance(daily_frame, price, daily.get("atr14"))
                results.append({
                    "symbol": symbol,
                    "name": row.get("name") or symbol,
                    "instrument_key": key,
                    "last_price": price,
                    "change_percent": ((price / prev_close) - 1) * 100 if prev_close > 0 else None,
                    "quote_timestamp": _quote_time(quote_row),
                    "current_session_data": current,
                    "daily_candle_count": len(daily_frame),
                    "intraday_candle_count": len(intraday_frame),
                    "score": signal["score"],
                    "technical_score": signal["score"],
                    "support_resistance": levels,
                    "action": signal["action"],
                    "reasons": signal["reasons"],
                    "entry_trigger": signal["entry_trigger"],
                    "stop_loss": signal["stop_loss"],
                    "target_1r": signal["target_1r"],
                    "target_2r": signal["target_2r"],
                    "risk_per_share": signal["risk_per_share"],
                    "suggested_quantity": signal["suggested_quantity"],
                    "reward_risk": signal["reward_risk"],
                    "indicators": {
                        "rsi14": daily["rsi14"],
                        "macd_hist": daily["macd_hist"],
                        "adx14": daily["adx14"],
                        "ema20": daily["ema20"],
                        "ema50": daily["ema50"],
                        "ema200": daily["ema200"],
                        "atr14": daily["atr14"],
                        "atr_percent": daily["atr_percent"],
                        "bb_percent_b": daily["bb_percent_b"],
                        "stoch_k": daily["stoch_k"],
                        "cci20": daily["cci20"],
                        "williams_r14": daily["williams_r14"],
                        "mfi14": daily["mfi14"],
                        "roc10": daily["roc10"],
                        "obv": daily["obv"],
                        "intraday_vwap": intra["vwap"],
                        "intraday_ema9": intra["ema9"],
                        "intraday_ema20": intra["ema20"],
                        "atr5m": intra["atr5m"],
                        "relative_volume": signal["relative_volume"],
                    },
                })
            except Exception as exc:
                failures.append(f"{symbol}: {str(exc)[:180]}")

    # One GDELT request supplies broad market tone and ticker-specific headlines.
    market_sentiment = fetch_market_sentiment(
        [item["symbol"] for item in results],
        {item["symbol"]: item.get("change_percent") for item in results},
    )
    sentiment_by_symbol = market_sentiment.get("by_symbol", {})
    for item in results:
        local = sentiment_by_symbol.get(item["symbol"], {})
        item["sentiment"] = local
        if market_sentiment.get("available"):
            item["sentiment_score"] = int(local.get("score", market_sentiment.get("score", 50)))
            item["combined_score"] = round(item["technical_score"] * 0.70 + item["sentiment_score"] * 0.30)
        else:
            item["sentiment_score"] = None
            item["combined_score"] = item["technical_score"]
        if market_sentiment.get("risk_event") and item["action"] == "BUY_SETUP":
            item["action"] = "WATCH"
            item["reasons"].append("Broad market event-risk flag is active; entry downgraded to WATCH")
            item["entry_trigger"] = item["stop_loss"] = item["target_1r"] = item["target_2r"] = None
            item["suggested_quantity"] = 0

    results.sort(key=lambda item: (item["combined_score"], item["action"] == "BUY_SETUP"), reverse=True)
    results = results[:max(1, min(10, limit))]
    return {
        "provider": getattr(provider, "name", provider.__class__.__name__),
        "data_mode": getattr(provider, "mode", "provider data"),
        "market_sentiment": market_sentiment,
        "ranking": "70% technical + 30% headline sentiment when available; technical-only fallback otherwise",
        "scan_timestamp": now.isoformat(),
        "market_session": ("DELAYED_OR_UNVERIFIED" if not getattr(provider, "supports_live_entries", False)
                           else "OPEN" if any(item["current_session_data"] for item in results) else "CLOSED_OR_STALE"),
        "universe": "Configured liquid NSE equity watchlist",
        "universe_count": len(by_symbol),
        "analysed_count": len(results),
        "risk_budget_inr": risk_budget,
        "ranked_stocks": results,
        "skipped_count": len(failures),
        "skipped_examples": failures[:10],
        "methodology": "Transparent multi-indicator rules score. Not a trained AI/ML model and not a forecast of profit.",
    }

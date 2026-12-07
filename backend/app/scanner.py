"""Market scan orchestration and explainable setup ranking."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, time as wall_time
from zoneinfo import ZoneInfo
from typing import Any

from .indicators import build_frame, daily_indicators, intraday_indicators, score_setup
from .upstox import UpstoxProvider, UpstoxError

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


def scan_market(provider: UpstoxProvider, limit: int = 10, risk_budget: float = 500.0) -> dict[str, Any]:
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
                current = _current_session(now, latest_ts)
                signal = score_setup(daily, intra, price, current, risk_budget)
                prev_close = float(quote_row.get("ohlc", {}).get("close") or 0)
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

    results.sort(key=lambda item: (item["score"], item["action"] == "BUY_SETUP"), reverse=True)
    results = results[:max(1, min(10, limit))]
    return {
        "provider": "Upstox",
        "data_mode": "live quote snapshots + current-session 5-minute candles + daily historical candles",
        "scan_timestamp": now.isoformat(),
        "market_session": "OPEN" if any(item["current_session_data"] for item in results) else "CLOSED_OR_STALE",
        "universe": "Configured liquid NSE equity watchlist",
        "universe_count": len(by_symbol),
        "analysed_count": len(results),
        "risk_budget_inr": risk_budget,
        "ranked_stocks": results,
        "skipped_count": len(failures),
        "skipped_examples": failures[:10],
        "methodology": "Transparent multi-indicator rules score. Not a trained AI/ML model and not a forecast of profit.",
    }

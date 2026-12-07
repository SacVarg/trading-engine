"""Transparent technical-indicator calculations used by the recommendation engine."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def _num(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def build_frame(candles: list[list[Any]]) -> pd.DataFrame:
    """Convert Upstox candles [timestamp, open, high, low, close, volume, oi] to a sorted frame."""
    rows = []
    for candle in candles or []:
        if len(candle) < 6:
            continue
        try:
            rows.append({
                "timestamp": pd.to_datetime(candle[0], utc=True),
                "open": float(candle[1]),
                "high": float(candle[2]),
                "low": float(candle[3]),
                "close": float(candle[4]),
                "volume": float(candle[5]),
            })
        except (TypeError, ValueError):
            continue
    if not rows:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    return pd.DataFrame(rows).drop_duplicates("timestamp").sort_values("timestamp").reset_index(drop=True)


def daily_indicators(frame: pd.DataFrame) -> dict[str, float | None]:
    if frame is None or len(frame) < 30:
        raise ValueError("At least 30 daily candles are required for indicator analysis")

    close = frame["close"].astype(float)
    high = frame["high"].astype(float)
    low = frame["low"].astype(float)
    volume = frame["volume"].astype(float)
    typical = (high + low + close) / 3

    ema9 = close.ewm(span=9, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((loss == 0) & (gain > 0), 100).mask((gain == 0) & (loss > 0), 0)

    macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_signal

    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std(ddof=0)
    bb_upper = bb_mid + 2 * bb_std
    bb_lower = bb_mid - 2 * bb_std
    bb_percent_b = (close - bb_lower) / (bb_upper - bb_lower).replace(0, np.nan)

    prev_close = close.shift(1)
    true_range = pd.concat([(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr = true_range.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()

    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    atr_safe = atr.replace(0, np.nan)
    plus_di = 100 * plus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / atr_safe
    minus_di = 100 * minus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / atr_safe
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()

    lowest = low.rolling(14).min()
    highest = high.rolling(14).max()
    stoch_k = 100 * (close - lowest) / (highest - lowest).replace(0, np.nan)
    stoch_d = stoch_k.rolling(3).mean()

    # Additional breadth of common indicators for confirmation, not as independent trade signals.
    cci_mean = typical.rolling(20).mean()
    cci_mad = typical.rolling(20).apply(lambda x: float(np.mean(np.abs(x - np.mean(x)))), raw=True)
    cci20 = (typical - cci_mean) / (0.015 * cci_mad.replace(0, np.nan))
    williams_r = -100 * (highest - close) / (highest - lowest).replace(0, np.nan)
    money_flow = typical * volume
    direction = np.sign(typical.diff())
    positive_flow = money_flow.where(direction > 0, 0.0).rolling(14).sum()
    negative_flow = money_flow.where(direction < 0, 0.0).rolling(14).sum()
    money_ratio = positive_flow / negative_flow.replace(0, np.nan)
    mfi14 = 100 - (100 / (1 + money_ratio))
    mfi14 = mfi14.mask((negative_flow == 0) & (positive_flow > 0), 100)
    roc10 = close.pct_change(10) * 100

    direction_obv = np.sign(close.diff()).fillna(0)
    obv = (direction_obv * volume).cumsum()
    volume_median20 = volume.rolling(20).median()

    last = len(frame) - 1
    return {
        "close": _num(close.iloc[last]),
        "ema9": _num(ema9.iloc[last]),
        "ema20": _num(ema20.iloc[last]),
        "ema50": _num(ema50.iloc[last]),
        "ema200": _num(ema200.iloc[last]) if len(frame) >= 200 else None,
        "sma20": _num(sma20.iloc[last]),
        "sma50": _num(sma50.iloc[last]),
        "rsi14": _num(rsi.iloc[last]),
        "macd": _num(macd_line.iloc[last]),
        "macd_signal": _num(macd_signal.iloc[last]),
        "macd_hist": _num(macd_hist.iloc[last]),
        "macd_hist_previous": _num(macd_hist.iloc[last - 1]),
        "bb_upper": _num(bb_upper.iloc[last]),
        "bb_middle": _num(bb_mid.iloc[last]),
        "bb_lower": _num(bb_lower.iloc[last]),
        "bb_percent_b": _num(bb_percent_b.iloc[last]),
        "atr14": _num(atr.iloc[last]),
        "atr_percent": _num(100 * atr.iloc[last] / close.iloc[last]) if close.iloc[last] else None,
        "adx14": _num(adx.iloc[last]),
        "plus_di14": _num(plus_di.iloc[last]),
        "minus_di14": _num(minus_di.iloc[last]),
        "stoch_k": _num(stoch_k.iloc[last]),
        "stoch_d": _num(stoch_d.iloc[last]),
        "cci20": _num(cci20.iloc[last]),
        "williams_r14": _num(williams_r.iloc[last]),
        "mfi14": _num(mfi14.iloc[last]),
        "roc10": _num(roc10.iloc[last]),
        "obv": _num(obv.iloc[last]),
        "volume_median20": _num(volume_median20.iloc[last]),
        "latest_daily_volume": _num(volume.iloc[last]),
    }


def intraday_indicators(frame: pd.DataFrame) -> dict[str, Any]:
    if frame is None or len(frame) < 3:
        raise ValueError("At least 3 intraday candles are required")
    high = frame["high"].astype(float)
    low = frame["low"].astype(float)
    close = frame["close"].astype(float)
    volume = frame["volume"].astype(float).clip(lower=0)
    typical = (high + low + close) / 3
    total_volume = float(volume.sum())
    vwap = float((typical * volume).sum() / total_volume) if total_volume > 0 else float(close.iloc[-1])

    prev_close = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr5m = tr.ewm(alpha=1 / 14, adjust=False, min_periods=3).mean()
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()

    return {
        "vwap": _num(vwap),
        "ema9": _num(ema9.iloc[-1]),
        "ema20": _num(ema20.iloc[-1]),
        "atr5m": _num(atr5m.iloc[-1]),
        "last_bar_high": _num(high.iloc[-1]),
        "last_bar_low": _num(low.iloc[-1]),
        "last_bar_close": _num(close.iloc[-1]),
        "last_bar_timestamp": frame["timestamp"].iloc[-1].isoformat(),
        "bar_count": int(len(frame)),
    }


def score_setup(
    daily: dict[str, float | None],
    intraday: dict[str, Any],
    last_price: float,
    current_session: bool,
    risk_budget: float,
) -> dict[str, Any]:
    """A deterministic 0-100 rules score; it is not a trained or predictive ML model."""
    score = 0
    reasons: list[str] = []

    ema20, ema50, ema200 = daily.get("ema20"), daily.get("ema50"), daily.get("ema200")
    if ema20 is not None and last_price > ema20:
        score += 8
        reasons.append("Price is above daily EMA 20")
    if ema20 is not None and ema50 is not None and ema20 > ema50:
        score += 8
        reasons.append("Daily EMA 20 is above EMA 50")
    if ema50 is not None and ema200 is not None and ema50 > ema200:
        score += 6
        reasons.append("Daily EMA 50 is above EMA 200")
    if daily.get("sma20") is not None and last_price > daily["sma20"]:
        score += 3
        reasons.append("Price is above daily SMA 20")

    rsi = daily.get("rsi14")
    if rsi is not None:
        if 52 <= rsi <= 68:
            score += 12
            reasons.append("RSI 14 shows positive momentum without an extreme reading")
        elif 45 <= rsi < 52:
            score += 4
        elif rsi > 75:
            score = max(0, score - 4)
            reasons.append("RSI is extended; avoid chasing strength")

    hist, hist_prev = daily.get("macd_hist"), daily.get("macd_hist_previous")
    if hist is not None and hist > 0:
        score += 8
        reasons.append("Daily MACD histogram is positive")
        if hist_prev is not None and hist > hist_prev:
            score += 4
            reasons.append("MACD histogram is improving")

    st_k, st_d = daily.get("stoch_k"), daily.get("stoch_d")
    if st_k is not None and st_d is not None and st_k > st_d and st_k < 85:
        score += 4
        reasons.append("Stochastic momentum is positive")

    cci = daily.get("cci20")
    if cci is not None and 50 <= cci <= 180:
        score += 3
        reasons.append("CCI 20 confirms positive momentum")
    mfi = daily.get("mfi14")
    if mfi is not None and 50 <= mfi <= 80:
        score += 3
        reasons.append("Money Flow Index confirms positive money flow")

    adx = daily.get("adx14")
    if adx is not None:
        if adx >= 25:
            score += 10
            reasons.append("ADX 14 indicates a stronger trend")
        elif adx >= 18:
            score += 6

    vwap = intraday.get("vwap")
    if vwap is not None and last_price > vwap:
        score += 14
        reasons.append("Live price is above today's 5-minute VWAP")
    elif vwap is not None:
        score = max(0, score - 8)
        reasons.append("Price is below VWAP; intraday long confirmation is missing")

    iema9, iema20 = intraday.get("ema9"), intraday.get("ema20")
    if iema9 is not None and iema20 is not None and iema9 > iema20:
        score += 7
        reasons.append("5-minute EMA 9 is above EMA 20")

    atr_percent = daily.get("atr_percent")
    if atr_percent is not None and 0.5 <= atr_percent <= 3.5:
        score += 5
        reasons.append("Daily ATR is within the configured volatility band")

    volume_median = daily.get("volume_median20")
    latest_volume = daily.get("latest_daily_volume")
    if volume_median and latest_volume:
        relative_volume = latest_volume / volume_median
        if relative_volume >= 1.5:
            score += 10
            reasons.append("Latest daily volume is at least 1.5× its 20-day median")
        elif relative_volume >= 1.1:
            score += 6
            reasons.append("Latest daily volume is above its 20-day median")
    else:
        relative_volume = None

    score = int(max(0, min(100, score)))
    atr5 = intraday.get("atr5m") or 0.0
    bar_high = intraday.get("last_bar_high")
    action = "NO_TRADE"
    if (current_session and score >= 75 and vwap is not None and last_price > vwap
            and rsi is not None and 50 <= rsi <= 72 and hist is not None and hist > 0
            and atr5 > 0 and bar_high is not None):
        action = "BUY_SETUP"
        reasons.append("All mandatory intraday confirmation checks passed")
    elif current_session and score >= 55:
        action = "WATCH"
        reasons.append("Score is promising, but one or more entry filters are not confirmed")
    elif current_session:
        action = "AVOID"
        reasons.append("The current indicator mix does not meet the setup threshold")
    else:
        reasons.append("Current-session 5-minute data is not fresh; no intraday entry is proposed")

    entry = stop = target1 = target2 = risk_per_share = None
    suggested_quantity = 0
    if action == "BUY_SETUP":
        entry = max(last_price, float(bar_high)) + max(last_price * 0.0005, atr5 * 0.05)
        stop = entry - 1.5 * atr5
        stop = min(stop, vwap - 0.1 * atr5)
        risk_per_share = max(0.01, entry - stop)
        target1 = entry + risk_per_share
        target2 = entry + 2 * risk_per_share
        suggested_quantity = max(0, int(risk_budget // risk_per_share))

    return {
        "score": score,
        "action": action,
        "reasons": reasons[:7],
        "relative_volume": _num(relative_volume),
        "entry_trigger": _num(entry),
        "stop_loss": _num(stop),
        "target_1r": _num(target1),
        "target_2r": _num(target2),
        "risk_per_share": _num(risk_per_share),
        "suggested_quantity": suggested_quantity,
        "reward_risk": 2.0 if action == "BUY_SETUP" else None,
    }


def support_resistance(frame: pd.DataFrame, last_price: float, atr: float | None = None) -> dict[str, Any]:
    """Estimate nearby horizontal zones from confirmed local swing highs/lows."""
    if frame is None or len(frame) < 25 or last_price <= 0:
        return {"support": None, "resistance": None, "method": "insufficient history"}
    highs = frame["high"].astype(float).to_numpy()
    lows = frame["low"].astype(float).to_numpy()
    candidates: list[tuple[float, str]] = []
    for i in range(2, len(frame) - 2):
        if highs[i] >= max(highs[i-2:i+3]):
            candidates.append((float(highs[i]), "resistance"))
        if lows[i] <= min(lows[i-2:i+3]):
            candidates.append((float(lows[i]), "support"))
    tolerance = max((atr or last_price * 0.01) * 0.35, last_price * 0.002)
    def nearest(kind: str, above: bool):
        levels = [p for p, k in candidates if k == kind and ((p < last_price) if not above else (p > last_price))]
        if not levels:
            return None
        target = max(levels) if not above else min(levels)
        cluster = [p for p, k in candidates if k == kind and abs(p - target) <= tolerance]
        return {"low": round(min(cluster), 2), "high": round(max(cluster), 2),
                "mid": round(sum(cluster) / len(cluster), 2), "touches": len(cluster)}
    return {
        "support": nearest("support", False),
        "resistance": nearest("resistance", True),
        "method": "5-bar swing pivots clustered within 0.35 ATR (or 0.2% price); heuristic zones, not guaranteed levels",
    }

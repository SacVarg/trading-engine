from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.indicators import build_frame, daily_indicators, intraday_indicators


def _candles(count: int, start: float = 100.0):
    rows = []
    base = datetime(2026, 1, 1, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata"))
    for i in range(count):
        close = start + i * 0.5
        rows.append([(base + timedelta(days=i)).isoformat(), close, close + 1, close - 1, close, 1000 + i, 0])
    return rows


def test_build_frame_sorts_and_parses_candles():
    frame = build_frame(_candles(40)[::-1])
    assert len(frame) == 40
    assert frame.iloc[0]["close"] < frame.iloc[-1]["close"]


def test_daily_indicators_return_expected_fields():
    frame = build_frame(_candles(240))
    values = daily_indicators(frame)
    assert values["ema20"] is not None
    assert values["ema50"] is not None
    assert values["rsi14"] is not None
    assert values["atr14"] is not None
    assert values["macd_hist"] is not None
    assert "cci20" in values and "mfi14" in values


def test_intraday_vwap_is_volume_weighted():
    rows = [
        ["2026-12-07T09:15:00+05:30", 100, 102, 99, 101, 100, 0],
        ["2026-12-07T09:20:00+05:30", 101, 104, 100, 103, 300, 0],
        ["2026-12-07T09:25:00+05:30", 103, 105, 102, 104, 600, 0],
    ]
    data = intraday_indicators(build_frame(rows))
    assert data["vwap"] is not None
    assert data["vwap"] > 102

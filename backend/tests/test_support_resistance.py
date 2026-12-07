from datetime import datetime, timezone

import pandas as pd

from app.indicators import support_resistance


def test_support_resistance_finds_nearby_pivot_zones():
    rows = []
    for i in range(40):
        base = 100 + (i % 8) * 0.2
        high = base + 2
        low = base - 2
        if i in (10, 20, 30):
            high = 112
        if i in (8, 18, 28):
            low = 96
        rows.append({
            "timestamp": pd.Timestamp(datetime(2025, 1, 1, tzinfo=timezone.utc)) + pd.Timedelta(days=i),
            "open": base, "high": high, "low": low, "close": base, "volume": 1000,
        })
    frame = pd.DataFrame(rows)
    levels = support_resistance(frame, 105, atr=2)
    assert levels["support"] is not None
    assert levels["resistance"] is not None
    assert levels["support"]["high"] < 105
    assert levels["resistance"]["low"] > 105
    assert "heuristic" in levels["method"]

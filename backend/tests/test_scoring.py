from app.indicators import score_setup


def test_score_does_not_create_entry_when_session_is_stale():
    daily = {
        "ema20": 100, "ema50": 95, "ema200": 90, "sma20": 100,
        "rsi14": 60, "macd_hist": 1, "macd_hist_previous": 0.5,
        "stoch_k": 70, "stoch_d": 60, "adx14": 30, "atr_percent": 1.5,
        "volume_median20": 1000, "latest_daily_volume": 2000,
    }
    intraday = {"vwap": 101, "ema9": 103, "ema20": 102, "atr5m": 1, "last_bar_high": 104}
    signal = score_setup(daily, intraday, 105, False, 500)
    assert signal["action"] == "NO_TRADE"
    assert signal["entry_trigger"] is None
    assert signal["suggested_quantity"] == 0


def test_current_confirmed_setup_has_a_defined_risk_plan():
    daily = {
        "ema20": 100, "ema50": 95, "ema200": 90, "sma20": 100,
        "rsi14": 60, "macd_hist": 1, "macd_hist_previous": 0.5,
        "stoch_k": 70, "stoch_d": 60, "adx14": 30, "atr_percent": 1.5,
        "volume_median20": 1000, "latest_daily_volume": 2000,
    }
    intraday = {"vwap": 101, "ema9": 103, "ema20": 102, "atr5m": 1, "last_bar_high": 104}
    signal = score_setup(daily, intraday, 105, True, 500)
    assert signal["action"] == "BUY_SETUP"
    assert signal["entry_trigger"] > 105
    assert signal["stop_loss"] < signal["entry_trigger"]
    assert signal["target_2r"] > signal["entry_trigger"]
    assert signal["suggested_quantity"] > 0

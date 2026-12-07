# TradePilot — private NSE stock research companion

TradePilot is a native Android research app plus a small private Python backend. It scans a configured watchlist of liquid NSE cash equities, ranks the top 10 candidates from live quote snapshots and historical/intraday candles, explains the indicator evidence, and creates an indicative entry/stop/target plan.

**It does not place orders.** You inspect the suggested plan and, if appropriate, place/exit the trade yourself in your broker's platform.

## Architecture

- **Android app:** connection settings, top-10 scan, indicator/rationale details, and a configurable per-trade risk budget.
- **Python backend:** FastAPI service; Upstox adapter; live quote snapshots; daily and 5-minute candles; indicator calculations; rule-based ranking and risk-plan calculations.
- **Secrets:** Upstox access token and backend app key are stored on the backend, never embedded into the APK.

See [backend/README.md](backend/README.md) for provider setup, account requirements, deployment, API routes, and limitations.

## Data provider

The first adapter is **Upstox Developer API**. Its standard API tier is currently documented as free, provides quote snapshots for up to 500 instruments per request, and allows 50 standard API requests/second. Its official APIs provide a full market quote endpoint, a live WebSocket feed, historical daily candles and current-session intraday candles.

For a personal private-use app, Upstox's current policy permits market-data analysis, storage, backtesting and paper trading without a separate exchange data licence. It prohibits redistribution or display of that data to other users. Therefore this implementation is intended for one user's private deployment only. Do not expose this service as a public multi-user market-data service.

## Indicators and recommendations

Daily: EMA 9/20/50/200, SMA 20/50, RSI 14, MACD 12/26/9, Bollinger Bands, ATR 14, ADX 14 / directional indicators, Stochastic, OBV and volume vs 20-day median.

Intraday: 5-minute VWAP, EMA 9/20 and ATR.

The 0–100 rating is a transparent deterministic technical-rules score, not a trained AI model or a reliable prediction of future returns. An actionable setup requires a current market session, fresh 5-minute data, VWAP confirmation, RSI confirmation and positive daily MACD. The engine produces an entry trigger, ATR/VWAP-based stop, 1R/2R target and approximate quantity from the user's risk budget.

## Safety and validation

No guaranteed-profit claim. No broker order execution. No fundamental analysis, financial statements, news sentiment, sector breadth, market impact, slippage, taxes or brokerage modelling yet. The configured universe is a curated watchlist, not the full NSE universe or a dynamically refreshed Nifty constituent feed. Backtesting and out-of-sample validation are required before relying on any strategy.

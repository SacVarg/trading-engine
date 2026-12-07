# TradePilot private market-analysis backend

This service connects TradePilot to **Upstox's official NSE market-data APIs**. It is a personal research/scanner service, not a trading bot. It has no order placement or broker trade permissions in its code.

## Data source and account setup

1. Create a personal Upstox Developer App: https://account.upstox.com/developer/apps
2. Generate a personal access token in the developer dashboard. The backend uses it as a bearer token; Upstox's OAuth authorization-code flow is also documented at https://upstox.com/developer/api-documentation/authentication/.
3. Copy `.env.example` to `.env`, set `UPSTOX_ACCESS_TOKEN`, and create a random `APP_API_KEY` with at least 32 characters.
4. Start the service using Docker or the local commands below.
5. Set the HTTPS backend URL and matching app API key in TradePilot's Risk / Connection settings, then request a scan.

Upstox documentation:
- API policy: https://upstox.com/developer/api-documentation/api-usage-policy/
- Live WebSocket feed: https://upstox.com/developer/api-documentation/v3/get-market-data-feed/
- Full live quote snapshot: https://upstox.com/developer/api-documentation/get-full-market-quote/
- Historical daily candles: https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/
- Current-day 5-minute candles: https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/
- Instrument master: https://upstox.com/developer/api-documentation/instruments/

**Usage restriction:** Upstox permits its API market data for your own private analysis, backtesting, and paper trading. Its current policy prohibits displaying/redistributing that data to other users or using it to serve other people's end-user apps. Keep this deployment private and do not offer it as a public data service. If this product is ever shared with other users, change to an exchange-authorised data vendor and confirm the data licence first. The NSE website itself prohibits automated scraping; do not use unofficial NSE website endpoints or scrape its option-chain/quote pages.

## Run locally

Python 3.11+ recommended:

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your own credentials. Never commit it.
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Health: `GET /health`

Protected top-10 scan:

```bash
curl -H "X-API-Key: YOUR_APP_API_KEY" "http://127.0.0.1:8000/api/v1/scan/top?limit=10&risk_budget=500&refresh=true"
```

For an Android phone, host the API on a private HTTPS endpoint you control (or use a private VPN/tunnel such as Tailscale). Do not expose an unauthenticated server to the public internet. The app does not receive or store your Upstox access token.

## What the scanner computes

Daily bars: EMA 9/20/50/200, SMA 20/50, RSI 14, MACD 12/26/9, Bollinger Bands (20, 2), ATR 14, ADX 14 and directional indicators, Stochastic 14/3, OBV, and volume versus the 20-day median.

Intraday bars: 5-minute VWAP, EMA 9/20 and ATR. The scanner uses Upstox's current quote snapshot for price and a 5-minute candle snapshot for session context.

The score is an explainable heuristic from 0–100. A `BUY_SETUP` is shown only when the score and mandatory market-session, VWAP, RSI, and MACD conditions align. Otherwise the action is `WATCH`, `AVOID`, or `NO_TRADE`. The entry trigger is above the last completed 5-minute high; the stop is ATR/VWAP-derived; the first/second targets are 1R/2R; suggested quantity is based on the risk budget supplied to the API.

The default scan universe is a configurable watchlist of 50 liquid large-cap NSE cash equities, not every listed NSE security and not a live index-constituent feed. Edit `UNIVERSE_SYMBOLS` to customize it.

## Important limitations

- Current integration uses live REST quote snapshots plus current-day 5-minute candles and historical daily candles. It is not a persistent tick-by-tick WebSocket stream yet. The official Upstox WebSocket feed is documented and is the next low-latency enhancement.
- This is a rules-based indicator ensemble, not a trained AI/ML model. It does not predict profits and is not validated as profitable.
- No fundamental data, earnings, news sentiment, sector breadth, slippage, brokerage, STT/GST, taxes, price impact, or trading-holiday calendar is included yet.
- Signals are suppressed when 5-minute session data is closed or stale. A scan outside market hours should not be read as a current entry recommendation.
- Historical API limits and live feed subscription limits apply. The server caches scans briefly to reduce requests.
- Keep `.env`, API tokens, and API keys out of Git. The mobile app's API key is a private app-service key, not your broker token.
- Use the app as a research aid; place any real order yourself in your broker's platform after checking liquidity, charges, and the live price.


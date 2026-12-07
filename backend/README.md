# TradePilot private market-analysis backend

TradePilot is a **provider-independent, read-only NSE research app**. It ranks a configurable liquid-stock watchlist, calculates technical levels and risk plans, and enriches the ranking with public-news sentiment. It has no order-placement code or broker trading permissions.

## Provider choices

The backend exposes a common provider interface. Select the provider in TradePilot → Risk & connection → Configure backend / switch data provider. You can change providers without changing the Android app.

| Provider | Cost / access | What it supplies | Important limits |
|---|---|---|---|
| Free historical / delayed (default) | Free best-effort Yahoo Finance chart endpoint | Daily history and recent 5-minute candles/quote metadata where available | Not an exchange-authorized live feed; timing and availability vary; rate limits/terms may change. TradePilot disables BUY_SETUP for this provider. |
| Zerodha Kite Connect | Optional paid Kite Connect subscription | Quote snapshots and historical daily/intraday candles | Requires Kite developer app and daily login; access token expires at 6 AM next day. |
| Upstox | Optional existing adapter | Quote snapshots and daily/intraday candles | Requires private Upstox token and remains optional. |

The free provider is a development/research starting point, not a substitute for a licensed real-time NSE feed. Do not treat its price as a live executable quote. NSE market data is subject to exchange usage and sharing terms; see https://www.nseindia.com/static/market-data/nse-data-policy.

## Free news sentiment

TradePilot calls the GDELT DOC 2.0 public news API (no API key) for India market headlines, reads the India VIX fear gauge where Yahoo Finance supplies it, and computes advancing/declining breadth across the scanned watchlist. A transparent headline lexicon includes financial and emotional terms; company-name aliases help match headlines to stocks. A broad event-risk flag can downgrade BUY_SETUP to WATCH.

This is a deliberately modest first implementation:
- Headline tone is not a validated measure of investor emotion.
- Ticker/company aliases are incomplete; generic market news and scanned-watchlist breadth may be used as fallbacks. India VIX thresholds are heuristic and the breadth calculation covers only the configured scan universe, not all NSE stocks.
- News coverage is biased, duplicate stories occur, and rumours can be wrong.
- If sentiment is unavailable, TradePilot falls back to the technical score and marks sentiment unavailable. Missing news is not interpreted as neutral.
- A future FinBERT model can replace the lexicon behind the same sentiment interface after licence and deployment requirements are checked.

## Technical analysis

Daily indicators: EMA 9/20/50/200, SMA 20/50, RSI 14, MACD 12/26/9, Bollinger Bands, ATR 14, ADX/+DI/-DI, Stochastic, CCI, Williams %R, MFI, ROC and OBV/volume comparisons.

Intraday indicators: 5-minute VWAP, EMA 9/20 and ATR. Support/resistance is estimated from local 5-bar swing pivots clustered into zones using ATR/price tolerance. These are heuristic zones, not guaranteed reversal levels.

When news sentiment is available, ranking uses 70% technical score + 30% headline sentiment score. When it is unavailable, the scanner uses the technical score alone. The model is rules-based, not a trained prediction model, and has not been proven profitable.

## Run locally

Python 3.11+ recommended:

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set APP_API_KEY to a random value of at least 32 characters.
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Health: `GET /health`

Protected endpoints (send `X-API-Key`):
- `GET /api/v1/providers` — available and connected provider status
- `POST /api/v1/providers/active` — body `{"provider":"free_yahoo"}`, `kite` or `upstox`
- `GET /api/v1/scan/top?limit=10&risk_budget=500&refresh=true`
- `GET /api/v1/methodology`
- `GET /api/v1/providers/kite/login` — obtains a short-lived Kite login URL

## Optional Kite Connect setup

1. Create a Kite Connect developer app at https://developers.kite.trade/signup and choose the paid market-data plan if you need live WebSocket or historical market data.
2. Set `KITE_API_KEY`, `KITE_API_SECRET`, and `KITE_REDIRECT_URL` in the backend environment. The redirect URL must be HTTPS and exactly match the URL registered in your Kite developer app.
3. Open TradePilot → Risk & connection → Connect / renew Zerodha Kite login. The backend returns a Kite login URL; sign in on Zerodha's page.
4. Zerodha redirects to the backend callback, which exchanges the short-lived request token and stores the access token in the private cache directory with restrictive file permissions.
5. Select Zerodha Kite Connect in the provider selector. Repeat the login daily when the token expires.

Kite's API secret and access token are never sent to the Android app. Do not paste credentials into chat or commit them to Git. Kite access tokens expire at 6 AM the next day. The backend callback uses a one-time random state with a 10-minute expiry.

Official Kite docs:
- Login flow: https://kite.trade/docs/connect/v3/user/
- Historical candles: https://kite.trade/docs/connect/v3/historical/
- Market quotes: https://kite.trade/docs/connect/v3/market-quotes/

## Security and data-use notes

- Use a private HTTPS backend and a long random `APP_API_KEY`. Prefer a private VPN/tunnel rather than exposing the API publicly.
- Keep `.env`, API keys, broker API secrets and access tokens out of Git.
- The app stores only the backend URL, app-service key and selected provider. Broker credentials stay on the backend.
- Market-data provider licences govern personal use and redistribution. Keep this a private personal research tool unless you have explicit rights to serve others.
- This service is read-only. It cannot place, modify or cancel orders.
- The free provider is capped to a small starter universe to reduce external API calls. Set `UNIVERSE_SYMBOLS` to customize it.

## Important limitations and validation

- Free Yahoo data is best-effort, may be delayed or unavailable, and is not an exchange-authorized real-time feed. TradePilot suppresses BUY_SETUP for this provider.
- The current implementation retrieves chart snapshots on scan, not continuous streaming. Kite/Upstox WebSocket streaming is a possible later enhancement.
- Sentiment uses a GDELT headline lexicon, India VIX and scanned-watchlist breadth, not a trained finance model. It should be validated before influencing real-money decisions.
- No fundamental analysis, earnings calendar, complete market breadth, FII/DII data, transaction costs, slippage, taxes, or walk-forward backtest is included yet.
- The default watchlist is a configurable subset of liquid NSE equities, not all listed companies.
- Risk quantity is based on distance to the proposed stop and does not guarantee maximum loss; gaps, slippage, liquidity and charges can increase loss.

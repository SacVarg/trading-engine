# TradePilot Android

Native Android paper-trading companion for the AI trading-engine project. V1 includes a market watchlist, explainable illustrative setups, virtual buy/close flows, portfolio P&L and a configurable per-trade risk limit. **Paper trading only:** no live quotes, broker connection, or real order execution.

## Build
Open in Android Studio with JDK 17 and Android SDK 35, or run `gradle testDebugUnitTest assembleDebug`.

The GitHub Actions workflow runs unit tests, builds an installable signed APK and publishes it as a GitHub Release. Each CI release uses a temporary signing key, so later builds cannot update-install over it; uninstall the previous build first.

Demo prices/signals are illustrative, not investment advice or evidence of a profitable strategy.

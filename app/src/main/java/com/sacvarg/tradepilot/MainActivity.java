package com.sacvarg.tradepilot;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.Intent;
import android.net.Uri;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private final int bg = Color.rgb(11, 18, 32);
    private final int panel = Color.rgb(21, 31, 48);
    private final int muted = Color.rgb(150, 163, 184);
    private final int green = Color.rgb(57, 214, 160);
    private final int amber = Color.rgb(255, 190, 90);
    private final int white = Color.WHITE;
    private final NumberFormat money = NumberFormat.getNumberInstance(new Locale("en", "IN"));
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ArrayList<JSONObject> stocks = new ArrayList<>();
    private SharedPreferences prefs;
    private LinearLayout root;
    private LinearLayout body;
    private TextView statusView;
    private JSONObject scanPayload;
    private double riskBudget = 500.0;
    private boolean scanning = false;
    private String activeProvider = "free_yahoo";

    private String engineUrl() {
        return prefs.getString("engine_url", "").trim().replaceAll("/+$", "");
    }

    private String apiKey() {
        return prefs.getString("app_api_key", "");
    }

    private String inr(double value) {
        if (value <= 0 || Double.isNaN(value)) return "—";
        return "₹" + money.format(value);
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("tradepilot_private", MODE_PRIVATE);
        riskBudget = prefs.getFloat("risk_budget", 500f);
        activeProvider = prefs.getString("active_provider", "free_yahoo");
        showOverview();
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        super.onDestroy();
    }

    private TextView label(String value, int size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextSize(size);
        t.setTextColor(color);
        if (bold) t.setTypeface(null, Typeface.BOLD);
        return t;
    }

    private void base(String title) {
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(bg);
        root.setPadding(20, 18, 20, 10);
        setContentView(root);

        root.addView(label("TRADEPILOT  •  NSE RESEARCH", 12, green, true));
        TextView heading = label(title, 25, white, true);
        LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(-1, -2);
        hp.topMargin = 8;
        hp.bottomMargin = 16;
        root.addView(heading, hp);

        ScrollView scroll = new ScrollView(this);
        body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        LinearLayout nav = new LinearLayout(this);
        nav.setGravity(Gravity.CENTER);
        String[] tabs = {"Overview", "Top 10", "Indicators", "Risk"};
        for (int i = 0; i < tabs.length; i++) {
            final int tab = i;
            Button b = new Button(this);
            b.setText(tabs[i]);
            b.setTextSize(10);
            b.setAllCaps(false);
            b.setOnClickListener(v -> {
                if (tab == 0) showOverview();
                else if (tab == 1) showMarkets();
                else if (tab == 2) showIndicators();
                else showRisk();
            });
            nav.addView(b, new LinearLayout.LayoutParams(0, 52, 1));
        }
        root.addView(nav);
    }

    private void card(String title, String detail) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setPadding(15, 14, 15, 14);
        c.setBackgroundColor(panel);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.bottomMargin = 10;
        body.addView(c, p);
        c.addView(label(title, 15, white, true));
        TextView d = label(detail, 12, muted, false);
        d.setPadding(0, 7, 0, 0);
        c.addView(d);
    }

    private void actionButton(String title, Runnable action) {
        Button b = new Button(this);
        b.setText(title);
        b.setAllCaps(false);
        b.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.bottomMargin = 9;
        body.addView(b, p);
    }

    private void showOverview() {
        base("Market intelligence");
        boolean configured = !engineUrl().isEmpty() && apiKey().length() >= 32;
        card("DATA ENGINE", configured
                ? "Backend configured\n" + engineUrl()
                : "Not connected. Configure your private HTTPS backend to load real market data.");
        actionButton("Connect / configure data engine", this::connectionDialog);
        actionButton(scanning ? "Scanning NSE watchlist…" : "Scan NSE Top 10", this::fetchScan);
        if (scanPayload != null) {
            card("LAST SCAN", scanPayload.optString("scan_timestamp", "—")
                    + "\nProvider: " + scanPayload.optString("provider", "—")
                    + "\nMarket data: " + scanPayload.optString("data_mode", "—")
                    + "\nCandidates returned: " + stocks.size());
        } else {
            card("WHAT THIS APP DOES", "Ranks a configured liquid NSE equity watchlist using daily history, live quote snapshots and intraday indicators. It proposes a setup plan; you place any trade yourself in your broker app.");
        }
        card("IMPORTANT", "No automatic order placement. No guaranteed-profit prediction. A BUY SETUP is a rules-based technical condition, not a promise that the trade will win.");
    }

    private void connectionDialog() {
        LinearLayout form = new LinearLayout(this);
        form.setPadding(18, 8, 18, 0);
        form.setOrientation(LinearLayout.VERTICAL);
        EditText url = new EditText(this);
        url.setSingleLine(true);
        url.setHint("https://your-private-backend.example");
        url.setText(engineUrl());
        form.addView(url);
        EditText key = new EditText(this);
        key.setSingleLine(true);
        key.setHint("Private app API key (32+ characters)");
        key.setInputType(129);
        key.setText(apiKey());
        form.addView(key);
        form.addView(label("MARKET DATA PROVIDER", 12, green, true));
        Spinner provider = new Spinner(this);
        String[] providerLabels = {"Free historical / delayed data", "Zerodha Kite Connect (optional paid)", "Upstox (optional)"};
        String[] providerIds = {"free_yahoo", "kite", "upstox"};
        provider.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, providerLabels));
        int selected = 0;
        for (int i = 0; i < providerIds.length; i++) if (providerIds[i].equals(activeProvider)) selected = i;
        provider.setSelection(selected);
        form.addView(provider);

        new AlertDialog.Builder(this)
                .setTitle("Connect market engine")
                .setMessage("Enter your private HTTPS backend and app key. Provider credentials are handled only by your backend, never stored in the APK.")
                .setView(form)
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Save & test", (dialog, which) -> {
                    String baseUrl = url.getText().toString().trim().replaceAll("/+$", "");
                    String secret = key.getText().toString().trim();
                    if (!baseUrl.startsWith("https://") || secret.length() < 32) {
                        new AlertDialog.Builder(this)
                                .setMessage("Use an HTTPS backend URL and an app API key at least 32 characters long.")
                                .setPositiveButton("OK", null).show();
                        return;
                    }
                    activeProvider = providerIds[provider.getSelectedItemPosition()];
                    prefs.edit().putString("engine_url", baseUrl).putString("app_api_key", secret)
                            .putString("active_provider", activeProvider).apply();
                    selectProviderAndTest();
                }).show();
    }

    private void selectProviderAndTest() {
        io.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("provider", activeProvider);
                postRequest("/api/v1/providers/active", body);
                ui.post(this::testConnection);
            } catch (Exception e) {
                ui.post(() -> new AlertDialog.Builder(this).setTitle("Provider unavailable")
                        .setMessage(e.getMessage()).setPositiveButton("OK", null).show());
            }
        });
    }

    private void connectKite() {
        if (engineUrl().isEmpty() || apiKey().length() < 32) {
            connectionDialog();
            return;
        }
        io.execute(() -> {
            try {
                JSONObject response = request("/api/v1/providers/kite/login");
                String loginUrl = response.optString("login_url", "");
                if (loginUrl.isEmpty()) throw new IllegalStateException("Backend did not return a Kite login URL.");
                ui.post(() -> startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(loginUrl))));
            } catch (Exception e) {
                ui.post(() -> new AlertDialog.Builder(this).setTitle("Kite login unavailable")
                        .setMessage(e.getMessage()).setPositiveButton("OK", null).show());
            }
        });
    }

    private JSONObject request(String path) throws Exception {
        String baseUrl = engineUrl();
        if (baseUrl.isEmpty()) throw new IllegalStateException("Configure the backend URL first.");
        URL url = new URL(baseUrl + path);
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setRequestMethod("GET");
        connection.setConnectTimeout(12000);
        connection.setReadTimeout(45000);
        connection.setRequestProperty("Accept", "application/json");
        connection.setRequestProperty("X-API-Key", apiKey());
        int status = connection.getResponseCode();
        InputStream stream = status >= 200 && status < 300
                ? connection.getInputStream() : connection.getErrorStream();
        StringBuilder text = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(stream))) {
            String line;
            while ((line = reader.readLine()) != null) text.append(line);
        }
        connection.disconnect();
        JSONObject payload = new JSONObject(text.toString());
        if (status < 200 || status >= 300) {
            throw new IllegalStateException(payload.optString("detail", "Backend request failed: HTTP " + status));
        }
        return payload;
    }

    private JSONObject postRequest(String path, JSONObject payload) throws Exception {
        URL url = new URL(engineUrl() + path);
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setRequestMethod("POST");
        connection.setDoOutput(true);
        connection.setConnectTimeout(12000);
        connection.setReadTimeout(20000);
        connection.setRequestProperty("Accept", "application/json");
        connection.setRequestProperty("Content-Type", "application/json");
        connection.setRequestProperty("X-API-Key", apiKey());
        try (OutputStream out = connection.getOutputStream()) {
            out.write(payload.toString().getBytes("UTF-8"));
        }
        int status = connection.getResponseCode();
        InputStream stream = status >= 200 && status < 300 ? connection.getInputStream() : connection.getErrorStream();
        StringBuilder text = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(stream))) {
            String line;
            while ((line = reader.readLine()) != null) text.append(line);
        }
        connection.disconnect();
        JSONObject result = new JSONObject(text.toString());
        if (status < 200 || status >= 300) throw new IllegalStateException(result.optString("detail", "HTTP " + status));
        return result;
    }

    private void testConnection() {
        statusToast("Testing backend connection…");
        io.execute(() -> {
            try {
                JSONObject result = request("/health");
                if (!result.optBoolean("api_key_configured", false)) {
                    throw new IllegalStateException("Backend is reachable but its APP_API_KEY is not configured.");
                }
                boolean providerReady = result.optBoolean("provider_configured", false);
                ui.post(() -> {
                    statusToast(providerReady
                            ? "Backend connected · provider: " + result.optString("provider", activeProvider)
                            : "Backend connected · finish " + result.optString("provider", activeProvider) + " authentication in Risk settings.");
                    showOverview();
                });
            } catch (Exception e) {
                ui.post(() -> new AlertDialog.Builder(this)
                        .setTitle("Connection not ready")
                        .setMessage(e.getMessage())
                        .setPositiveButton("OK", null).show());
            }
        });
    }

    private void fetchScan() {
        if (engineUrl().isEmpty() || apiKey().length() < 32) {
            connectionDialog();
            return;
        }
        if (scanning) return;
        scanning = true;
        showMarkets();
        statusToast("Fetching quotes and analysing historical candles…");
        io.execute(() -> {
            try {
                String path = "/api/v1/scan/top?limit=10&risk_budget=" + (int) riskBudget + "&refresh=true";
                JSONObject result = request(path);
                JSONArray rows = result.optJSONArray("ranked_stocks");
                ArrayList<JSONObject> fresh = new ArrayList<>();
                if (rows != null) for (int i = 0; i < rows.length(); i++) fresh.add(rows.getJSONObject(i));
                ui.post(() -> {
                    stocks.clear();
                    stocks.addAll(fresh);
                    scanPayload = result;
                    scanning = false;
                    showMarkets();
                    statusToast("Scan complete · " + stocks.size() + " stocks analysed");
                });
            } catch (Exception e) {
                ui.post(() -> {
                    scanning = false;
                    showMarkets();
                    new AlertDialog.Builder(this).setTitle("Scan failed")
                            .setMessage(e.getMessage())
                            .setPositiveButton("OK", null).show();
                });
            }
        });
    }

    private void showMarkets() {
        base("Top 10 NSE setups");
        card("MARKET DATA SOURCE", scanPayload == null ? "Selected provider: " + activeProvider : scanPayload.optString("provider", activeProvider) + "\n" + scanPayload.optString("data_mode", "Provider feed") + "\nFree data may be delayed; no free-feed BUY signal is enabled.");
        actionButton(scanning ? "Scanning…" : "Refresh Top 10", this::fetchScan);
        if (scanPayload != null) {
            JSONObject marketMood = scanPayload.optJSONObject("market_sentiment");
            if (marketMood != null) {
                String moodText = marketMood.optString("label", "UNAVAILABLE") + " · "
                        + marketMood.optInt("score", 50) + "/100 · "
                        + marketMood.optInt("article_count") + " headlines";
                JSONObject components = marketMood.optJSONObject("components");
                if (components != null) {
                    JSONObject vix = components.optJSONObject("india_vix");
                    JSONObject breadth = components.optJSONObject("watchlist_breadth");
                    if (vix != null && vix.optBoolean("available")) moodText += "\nIndia VIX: " + fmt(vix.optDouble("value")) + " · " + vix.optString("mood");
                    if (breadth != null) moodText += "\nWatchlist breadth: " + breadth.optInt("advancing") + " advancing / " + breadth.optInt("declining") + " declining";
                }
                if (marketMood.optBoolean("risk_event")) moodText += "\nEvent-risk flag active";
                moodText += "\n" + marketMood.optString("note", "");
                JSONArray headlines = marketMood.optJSONArray("articles");
                if (headlines != null) {
                    for (int h = 0; h < Math.min(3, headlines.length()); h++) {
                        JSONObject headline = headlines.optJSONObject(h);
                        if (headline != null) moodText += "\n• " + headline.optString("title", "")
                                + " (" + headline.optInt("tone_score") + ")";
                    }
                }
                card("MARKET MOOD", moodText);
            }
            card("SCAN STATUS", scanPayload.optString("market_session", "—")
                    + "  •  " + scanPayload.optString("scan_timestamp", "—")
                    + "\nUniverse: " + scanPayload.optString("universe_count", "—")
                    + "  •  Analysed: " + scanPayload.optString("analysed_count", "—")
                    + "  •  Skipped: " + scanPayload.optString("skipped_count", "—"));
        }
        if (stocks.isEmpty()) {
            card("NO LIVE RESULTS YET", "Connect the private backend and tap Refresh live Top 10. No placeholder prices or made-up stock scores are displayed.");
            return;
        }
        for (int i = 0; i < stocks.size(); i++) {
            JSONObject stock = stocks.get(i);
            String symbol = stock.optString("symbol", "—");
            String action = stock.optString("action", "NO_TRADE").replace('_', ' ');
            String change = stock.has("change_percent")
                    ? String.format(Locale.US, "%+.2f%%", stock.optDouble("change_percent")) : "—";
            String detail = inr(stock.optDouble("last_price", 0)) + "  •  " + change
                    + "\nCombined: " + stock.optInt("combined_score", stock.optInt("score")) + "/100  •  Technical: " + stock.optInt("score") + "  •  " + action
                    + "\nEntry trigger: " + inr(stock.optDouble("entry_trigger", 0))
                    + "  •  Stop: " + inr(stock.optDouble("stop_loss", 0))
                    + "\nTarget 1R: " + inr(stock.optDouble("target_1r", 0))
                    + "  •  Target 2R: " + inr(stock.optDouble("target_2r", 0));
            card((i + 1) + ". " + symbol + "  ·  " + action, detail);
            final JSONObject selected = stock;
            actionButton("View indicators & rationale · " + symbol, () -> showStockDetail(selected));
        }
        card("SIGNAL RULE", "BUY SETUP is only shown when the market session is open, the 5-minute data is fresh, price is above VWAP, RSI is in range and daily MACD is positive. Otherwise the scanner says WATCH, AVOID or NO TRADE.");
    }

    private void showStockDetail(JSONObject stock) {
        JSONObject indicators = stock.optJSONObject("indicators");
        JSONArray reasons = stock.optJSONArray("reasons");
        StringBuilder detail = new StringBuilder();
        detail.append("Signal: ").append(stock.optString("action")).append("\n");
        detail.append("Score: ").append(stock.optInt("score")).append("/100\n");
        detail.append("Last price: ").append(inr(stock.optDouble("last_price"))).append("\n");
        detail.append("Quote time: ").append(stock.optString("quote_timestamp", "—")).append("\n\n");
        detail.append("ENTRY PLAN (indicative only)\n");
        detail.append("Trigger: ").append(inr(stock.optDouble("entry_trigger"))).append("\n");
        detail.append("Stop: ").append(inr(stock.optDouble("stop_loss"))).append("\n");
        detail.append("Target 1R: ").append(inr(stock.optDouble("target_1r"))).append("\n");
        detail.append("Target 2R: ").append(inr(stock.optDouble("target_2r"))).append("\n");
        detail.append("Quantity at risk budget: ").append(stock.optInt("suggested_quantity")).append("\n\n");
        if (indicators != null) {
            detail.append("INDICATORS\n");
            detail.append("RSI 14: ").append(fmt(indicators.optDouble("rsi14", Double.NaN))).append("\n");
            detail.append("MACD histogram: ").append(fmt(indicators.optDouble("macd_hist", Double.NaN))).append("\n");
            detail.append("ADX 14: ").append(fmt(indicators.optDouble("adx14", Double.NaN))).append("\n");
            detail.append("EMA 20 / 50: ").append(inr(indicators.optDouble("ema20"))).append(" / ").append(inr(indicators.optDouble("ema50"))).append("\n");
            detail.append("VWAP (5m): ").append(inr(indicators.optDouble("intraday_vwap"))).append("\n");
            detail.append("ATR 14: ").append(inr(indicators.optDouble("atr14"))).append("\n");
            detail.append("Relative volume: ").append(fmt(indicators.optDouble("relative_volume", Double.NaN))).append("\n\n");
        }
        JSONObject levels = stock.optJSONObject("support_resistance");
        if (levels != null) {
            JSONObject support = levels.optJSONObject("support");
            JSONObject resistance = levels.optJSONObject("resistance");
            detail.append("SUPPORT / RESISTANCE\n");
            detail.append("Support: ").append(support == null ? "—" : inr(support.optDouble("low")) + "–" + inr(support.optDouble("high"))).append("\n");
            detail.append("Resistance: ").append(resistance == null ? "—" : inr(resistance.optDouble("low")) + "–" + inr(resistance.optDouble("high"))).append("\n");
        }
        JSONObject sentiment = stock.optJSONObject("sentiment");
        if (sentiment != null) {
            detail.append("NEWS SENTIMENT: ").append(sentiment.optInt("score", 50)).append("/100 · ")
                    .append(sentiment.optInt("article_count")).append(" ticker headlines (")
                    .append(sentiment.optString("scope", "market")).append(")\n");
            JSONArray matched = sentiment.optJSONArray("matched_headlines");
            if (matched != null) for (int h = 0; h < matched.length(); h++)
                detail.append("• ").append(matched.optString(h)).append("\n");
        }
        detail.append("WHY THIS RANKING\n");
        if (reasons != null) {
            for (int i = 0; i < reasons.length(); i++) detail.append("• ").append(reasons.optString(i)).append("\n");
        }
        detail.append("\nConfirm the live price, liquidity, spread, costs and stop placement in your broker platform. The app does not place orders.");
        new AlertDialog.Builder(this).setTitle(stock.optString("symbol", "Stock setup"))
                .setMessage(detail.toString()).setPositiveButton("Close", null).show();
    }

    private String fmt(double value) {
        if (Double.isNaN(value) || Double.isInfinite(value)) return "—";
        return String.format(Locale.US, "%.2f", value);
    }

    private void showIndicators() {
        base("Indicator engine");
        card("DAILY TREND", "EMA 9 / 20 / 50 / 200 and SMA 20 / 50. Checks whether price and shorter averages are aligned above longer averages.");
        card("MOMENTUM", "RSI 14, MACD 12 / 26 / 9 and Stochastic 14 / 3. Measures momentum and whether it is strengthening or becoming stretched.");
        card("TREND STRENGTH", "ADX 14 with +DI / −DI. Helps distinguish directional movement from a weak or sideways trend.");
        card("VOLATILITY", "ATR 14 and Bollinger Bands (20, 2). Used to understand range/volatility and derive an indicative stop distance.");
        card("VOLUME", "On-Balance Volume and latest daily volume versus its 20-day median. Volume is a confirmation input, not a standalone buy signal.");
        card("INTRADAY CONFIRMATION", "5-minute VWAP, EMA 9 / 20 and ATR. BUY SETUP requires a fresh current-session bar and price above VWAP.");
        card("ENTRY / EXIT PLAN", "Entry trigger above the most recent completed 5-minute high; stop derived from 5-minute ATR and VWAP; first target at 1R and second at 2R. Quantity is estimated from your rupee risk budget.");
        card("MODEL TRANSPARENCY", "This release uses a transparent weighted rules score, not a trained AI model. A later ML model should only be added after point-in-time data, walk-forward backtests and out-of-sample validation.");
    }

    private void showRisk() {
        base("Risk & connection");
        card("PER-TRADE RISK BUDGET", inr(riskBudget) + " maximum planned loss at the proposed stop, before slippage and charges.");
        SeekBar seek = new SeekBar(this);
        seek.setMax(199);
        seek.setProgress(Math.max(0, Math.min(199, (int) (riskBudget / 50) - 1)));
        body.addView(seek);
        TextView value = label("Risk budget: " + inr(riskBudget), 14, green, true);
        body.addView(value);
        seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int progress, boolean fromUser) {
                riskBudget = (progress + 1) * 50.0;
                value.setText("Risk budget: " + inr(riskBudget));
            }
            @Override public void onStartTrackingTouch(SeekBar bar) {}
            @Override public void onStopTrackingTouch(SeekBar bar) {
                prefs.edit().putFloat("risk_budget", (float) riskBudget).apply();
            }
        });
        actionButton("Configure backend / switch data provider", this::connectionDialog);
        actionButton("Connect / renew Zerodha Kite login", this::connectKite);
        card("SECURITY", "Broker API secrets and access tokens stay on the backend. The app stores only its private service key and provider selection. Use HTTPS. Kite sessions expire at 6 AM the next day and require a fresh login.");
        card("EXECUTION", "Research and suggestions only. No broker orders, auto-entry, auto-exit, or real-money execution are available.");
        card("RISK NOTE", "Suggested quantity is floor(risk budget ÷ distance from entry trigger to stop). Actual loss can exceed this due to gaps, slippage, liquidity, charges and execution.");
    }

    private void statusToast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }
}

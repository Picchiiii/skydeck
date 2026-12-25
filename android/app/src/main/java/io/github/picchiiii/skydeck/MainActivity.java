package io.github.picchiiii.skydeck;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.URLUtil;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.net.Inet4Address;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONException;

/**
 * Shows the pages of SkyDeck on the PC: at home over Wi-Fi, elsewhere through Tailscale, and
 * without the PC from the copies in {@link Store}.
 */
public final class MainActivity extends Activity {
    private static final String TAG = "SkyDeck";
    private static final int BASE = 0xFF0B1728, RAISED = 0xFF1E3552, INK = 0xFFF3F8FD, DIM = 0xFFA4BAD1, CAUTION = 0xFFFFB938;
    private static final int CHECK_MS = 5000;
    private static final int SYNC_EVERY_MS = 5 * 60_000;
    private static final int MISSES = 2;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService connector = Executors.newSingleThreadExecutor();
    private final ExecutorService copier = Executors.newSingleThreadExecutor();
    private SharedPreferences saved;
    private ConnectivityManager networks;
    private Store store;
    private Bridge bridge;
    private WebView web;
    private TextView bar;
    private View setup;
    private TextView setupStatus;

    private volatile String base; // address the page was loaded from
    private volatile boolean online;
    private int misses;
    private long lastSync;
    private boolean visible;

    private final ConnectivityManager.NetworkCallback changes = new ConnectivityManager.NetworkCallback() {
        @Override
        public void onAvailable(Network network) {
            main.post(MainActivity.this::checkSoon);
        }
    };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        saved = getSharedPreferences("pc", MODE_PRIVATE);
        networks = getSystemService(ConnectivityManager.class);
        store = new Store(new File(getFilesDir(), "pc"));
        bridge = new Bridge(this);
        setContentView(build());
        if (saved.getString("id", null) == null) showSetup();
        else openStored();
    }

    @Override
    protected void onStart() {
        super.onStart();
        visible = true;
        web.onResume();
        networks.registerDefaultNetworkCallback(changes);
        checkSoon();
    }

    @Override
    protected void onStop() {
        visible = false;
        main.removeCallbacks(check);
        networks.unregisterNetworkCallback(changes);
        web.onPause();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        connector.shutdownNow();
        copier.shutdownNow();
        web.destroy();
        bridge.close();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (setup.getVisibility() == View.VISIBLE) {
            if (saved.getString("id", null) == null) super.onBackPressed();
            else setup.setVisibility(View.GONE);
            return;
        }
        web.evaluateJavascript("window.skydeckBack?.() ?? false", handled -> {
            if (!"true".equals(handled)) moveTaskToBack(true);
        });
    }

    // --- Finding the PC -------------------------------------------------------------

    private final Runnable check = this::check;

    private void checkSoon() {
        main.removeCallbacks(check);
        if (visible) main.post(check);
    }

    private void check() {
        String id = saved.getString("id", null);
        if (id != null && setup.getVisibility() != View.VISIBLE) {
            connector.execute(() -> {
                // While connected through Tailscale, find() looks at home first, where the controls work.
                boolean home = online && base.equals(saved.getString("home", null));
                Pc.Found found = home ? Pc.ask(base, 3000) : null;
                if (found == null || !id.equals(found.id())) found = find(id);
                Pc.Found result = found;
                main.post(() -> use(result));
            });
        }
        main.removeCallbacks(check);
        if (visible) main.postDelayed(check, CHECK_MS);
    }

    /** Try the address at home, then the one for away. Search only in the home network. */
    private Pc.Found find(String id) {
        String home = saved.getString("home", null), away = saved.getString("away", null);
        Pc.Found found = home == null ? null : Pc.ask(home, 1500);
        if (found != null && id.equals(found.id())) return found;
        found = away == null ? null : Pc.ask(away, 4000);
        if (found != null && id.equals(found.id())) return found;
        // The router may have given the PC another address. Never search in foreign networks.
        Inet4Address own = wifiAddress();
        boolean atHome = own != null && home != null && home.startsWith("http://" + network(own));
        return atHome && !online ? Pc.search(own, id) : null;
    }

    private void use(Pc.Found found) {
        if (isDestroyed()) return;
        if (found == null) {
            if (online && ++misses < MISSES) return;
            online = false;
            bar.setVisibility(View.VISIBLE);
            return;
        }
        misses = 0;
        boolean first = !online;
        online = true;
        bar.setVisibility(View.GONE);
        remember(found);
        if (first || !found.url().equals(base)) web.evaluateJavascript("document.body?.dataset.view", view -> {
            // Stored pages may be older than the PC's, and another address needs a new page.
            // Neither is worth interrupting a replay.
            if (!"\"replay\"".equals(view)) load(found.url());
        });
        if (first || System.currentTimeMillis() - lastSync > SYNC_EVERY_MS) copy(found);
    }

    private void remember(Pc.Found found) {
        boolean away = found.url().equals(found.awayUrl());
        SharedPreferences.Editor edit = saved.edit().putString("id", found.id());
        if (!away) edit.putString("home", found.url());
        edit.putString("away", found.awayUrl()).apply();
    }

    private void copy(Pc.Found found) {
        lastSync = System.currentTimeMillis();
        boolean recordings = !networks.isActiveNetworkMetered();
        copier.execute(() -> {
            try {
                Sync.run(found.url(), found.version(), store, recordings);
            } catch (IOException | JSONException error) {
                Log.i(TAG, "Copying stopped: " + error.getMessage());
                main.post(() -> lastSync = 0); // Try again with the next check.
            }
        });
    }

    private Inet4Address wifiAddress() {
        for (Network network : networks.getAllNetworks()) {
            NetworkCapabilities can = networks.getNetworkCapabilities(network);
            LinkProperties link = networks.getLinkProperties(network);
            boolean local = can != null && !can.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                    && (can.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || can.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET));
            if (!local || link == null) continue;
            for (LinkAddress address : link.getLinkAddresses()) {
                if (address.getAddress() instanceof Inet4Address own && own.isSiteLocalAddress()) return own;
            }
        }
        return null;
    }

    /** The first three numbers of an address, such as {@code 192.168.1.} */
    private static String network(Inet4Address address) {
        String text = Objects.requireNonNull(address.getHostAddress());
        return text.substring(0, text.lastIndexOf('.') + 1);
    }

    // --- Pages ----------------------------------------------------------------------

    private void openStored() {
        if (!store.has("/")) return; // The first connection comes from check().
        String home = saved.getString("home", null);
        load(home != null ? home : saved.getString("away", ""));
    }

    private void load(String url) {
        base = url;
        web.loadUrl(url + "/");
    }

    private static WebResourceResponse respond(int code, String type, byte[] body) {
        String[] parts = type.split(";");
        WebResourceResponse response = new WebResourceResponse(parts[0].trim(), "utf-8", new ByteArrayInputStream(body));
        response.setStatusCodeAndReasonPhrase(code, code == 200 ? "OK" : "Not available");
        response.setResponseHeaders(Map.of("Cache-Control", "no-store"));
        return response;
    }

    /** Answer from the PC, or from the phone if the PC is away. */
    private WebResourceResponse answer(String path) {
        if (online) {
            try {
                Pc.Answer answer = Pc.get(base + path, 4000, 60000);
                if (answer.code() == 200) store.put(path, answer.type(), answer.body());
                return respond(answer.code(), answer.type(), answer.body());
            } catch (IOException error) {
                Log.i(TAG, "Using the copy of " + path);
            }
        }
        Store.Entry entry = store.get(path);
        if (entry != null) return respond(200, entry.type(), entry.body());
        String text = "{\"detail\": \"This is not stored on your phone. Connect to your PC first.\"}";
        return respond(504, "application/json", text.getBytes(StandardCharsets.UTF_8));
    }

    private final class Pages extends WebViewClient {
        private boolean ours(Uri url) {
            return base != null && base.equals(url.getScheme() + "://" + url.getAuthority());
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!ours(url) || !"GET".equals(request.getMethod())) return null;
            String path = url.getEncodedPath() + (url.getEncodedQuery() == null ? "" : "?" + url.getEncodedQuery());
            return online && !Sync.KEPT.matcher(path).matches() ? null : answer(path);
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            if (ours(request.getUrl())) return false;
            openOutside(request.getUrl());
            return true;
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, android.webkit.WebResourceError error) {
            if (!request.isForMainFrame() || !online) return;
            online = false; // The page itself did not load; show the stored one.
            bar.setVisibility(View.VISIBLE);
            if (store.has("/")) web.loadUrl(base + "/");
        }
    }

    private void openOutside(Uri url) {
        if (!"https".equals(url.getScheme()) && !"http".equals(url.getScheme())) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, url));
        } catch (ActivityNotFoundException error) {
            bridge.toast("No browser found");
        }
    }

    private void download(String url, String disposition, String type) {
        if (base == null || !url.startsWith(base + "/")) return;
        String name = URLUtil.guessFileName(url, disposition, type);
        copier.execute(() -> {
            try {
                Pc.Answer answer = Pc.get(url, 4000, 60000);
                if (answer.code() != 200) throw new IOException("Status " + answer.code());
                bridge.save(name, type, answer.body(), false);
            } catch (IOException error) {
                bridge.toast("Could not download the file. Is your PC connected?");
            }
        });
    }

    // --- Views ----------------------------------------------------------------------

    private View build() {
        web = new WebView(this);
        web.setBackgroundColor(BASE);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setSupportMultipleWindows(false);
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new WebChromeClient()); // Shows questions of the page.
        web.addJavascriptInterface(bridge, "SkyDeckApp");
        web.setDownloadListener((url, agent, disposition, type, length) -> download(url, disposition, type));
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);

        bar = text("Your PC is not connected. This is what your phone has stored.", 14, CAUTION);
        bar.setPadding(dp(18), dp(8), dp(18), dp(8));
        bar.setVisibility(View.GONE);

        LinearLayout pages = new LinearLayout(this);
        pages.setOrientation(LinearLayout.VERTICAL);
        pages.addView(bar);
        pages.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BASE);
        root.addView(pages);
        setup = buildSetup();
        root.addView(setup);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets edge = android.os.Build.VERSION.SDK_INT >= 30
                    ? insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime())
                    : insets.getSystemWindowInsets();
            view.setPadding(edge.left, edge.top, edge.right, edge.bottom);
            return android.os.Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : insets.consumeSystemWindowInsets();
        });
        return root;
    }

    private View buildSetup() {
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setGravity(Gravity.CENTER_VERTICAL);
        form.setPadding(dp(28), dp(32), dp(28), dp(32));

        TextView title = text("SkyDeck", 38, INK);
        title.setTypeface(Typeface.create("sans-serif-black", Typeface.NORMAL));
        Button search = button("Find my PC", INK, BASE);
        search.setOnClickListener(view -> pair(null));
        EditText field = new EditText(this);
        field.setHint("192.168.1.20");
        field.setContentDescription("Address of your PC");
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        field.setSingleLine(true);
        field.setTextColor(INK);
        field.setHintTextColor(DIM);
        Button connect = button("Connect", RAISED, INK);
        connect.setOnClickListener(view -> {
            String address = Pc.address(field.getText().toString());
            if (address == null) setupStatus.setText("That is not an address. SkyDeck shows it on your PC when it starts.");
            else pair(address);
        });
        setupStatus = text("", 16, CAUTION);
        setupStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        add(form, title, 0);
        add(form, text("Start SkyDeck on your PC and connect this phone to the same Wi-Fi. You need this only once.", 18, INK), 12);
        add(form, search, 28);
        add(form, setupStatus, 14);
        add(form, text("Or type the address that SkyDeck shows on your PC:", 16, DIM), 28);
        add(form, field, 6);
        add(form, connect, 10);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(BASE);
        scroll.addView(form);
        scroll.setVisibility(View.GONE);
        return scroll;
    }

    void showSetup() {
        setupStatus.setText("");
        setup.setVisibility(View.VISIBLE);
    }

    /** Connect for the first time, to a typed address or to the first SkyDeck in this network. */
    private void pair(String address) {
        Inet4Address own = wifiAddress();
        if (address == null && own == null) {
            setupStatus.setText("Connect this phone to your Wi-Fi first.");
            return;
        }
        setupStatus.setText(address == null ? "Searching your Wi-Fi…" : "Connecting…");
        connector.execute(() -> {
            Pc.Found found = address == null ? Pc.search(own, null) : Pc.ask(address, 4000);
            main.post(() -> {
                if (found == null) {
                    setupStatus.setText("No SkyDeck found. Check that it is running on your PC, and that Windows lets it through the firewall.");
                    return;
                }
                if (!found.id().equals(saved.getString("id", null))) {
                    store.clear(); // Another PC has another logbook.
                    saved.edit().clear().apply();
                }
                setup.setVisibility(View.GONE);
                online = false;
                base = null;
                use(found);
            });
        });
    }

    private static void add(LinearLayout form, View view, int marginDp) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = Math.round(marginDp * form.getResources().getDisplayMetrics().density);
        form.addView(view, params);
    }

    private TextView text(String content, int size, int colour) {
        TextView view = new TextView(this);
        view.setText(content);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, size);
        view.setTextColor(colour);
        return view;
    }

    private Button button(String label, int background, int colour) {
        Button view = new Button(this);
        view.setText(label);
        view.setAllCaps(false);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        view.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        view.setTextColor(colour);
        view.setStateListAnimator(null);
        view.setMinHeight(dp(54));
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(background);
        shape.setCornerRadius(dp(14));
        view.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(Color.argb(60, 95, 208, 255)), shape, null));
        return view;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}

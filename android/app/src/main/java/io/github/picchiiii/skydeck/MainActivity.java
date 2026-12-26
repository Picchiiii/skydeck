package io.github.picchiiii.skydeck;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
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
import android.webkit.CookieManager;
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
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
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
    private static final int SEARCH_EVERY_MS = 60_000;
    private static final int MISSES = 2;
    private static final int SCAN = 1;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService connector = Executors.newSingleThreadExecutor();
    private final ExecutorService copier = Executors.newSingleThreadExecutor();
    private final ExecutorService updater = Executors.newSingleThreadExecutor();
    private SharedPreferences saved;
    private SharedPreferences choices; // of the app itself; kept when the PC changes
    private boolean updating;
    private ConnectivityManager networks;
    private Store store;
    private Bridge bridge;
    private WebView web;
    private TextView bar;
    private View setup;
    private TextView setupStatus;
    private EditText codeField;
    private EditText addressField;

    private volatile String base; // address the page was loaded from
    private volatile boolean online;
    private int misses;
    private long lastSync;
    private long lastSearch; // used on the connector thread only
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
        choices = getSharedPreferences("app", MODE_PRIVATE);
        networks = getSystemService(ConnectivityManager.class);
        store = new Store(new File(getFilesDir(), "pc"));
        bridge = new Bridge(this);
        Pc.token = saved.getString("token", null);
        setContentView(build());
        if (saved.getString("id", null) == null) showSetup();
        else openStored();
        // After turning the phone the same link must not be used twice.
        if (state == null) followLink(getIntent());
        if (state == null && updatesAuto()) checkForUpdate(false);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        followLink(intent);
    }

    /** The camera app reads the code too; its page leads here. */
    private void followLink(Intent intent) {
        Uri link = intent.getData();
        if (link == null || !"skydeck".equals(link.getScheme())) return;
        Pc.Invitation invitation = Pc.invitation(link.getQueryParameter("u") + "/pair.html#" + link.getQueryParameter("k"));
        showSetup();
        if (invitation == null) setupStatus.setText("This link does not come from SkyDeck. Scan the code on your PC.");
        else pair(invitation);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request != SCAN || result != RESULT_OK) return;
        Pc.Invitation invitation = Pc.invitation(data.getStringExtra(ScanActivity.TEXT));
        if (invitation == null) setupStatus.setText("That is not the code of SkyDeck. It is on your PC's screen, in the SkyDeck window.");
        else pair(invitation);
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
        updater.shutdownNow();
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
                Pc.Found found = home ? Pc.ask(base, 3000, id) : null;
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
        Pc.Found found = home == null ? null : Pc.ask(home, 1500, id);
        if (found != null && id.equals(found.id())) return found;
        found = away == null ? null : Pc.ask(away, 4000, id);
        if (found != null && id.equals(found.id())) return found;
        // The router may have given the PC another address. Never search in foreign networks.
        Inet4Address own = wifiAddress();
        boolean atHome = own != null && home != null && home.startsWith("http://" + network(own));
        if (!atHome || online || System.currentTimeMillis() - lastSearch < SEARCH_EVERY_MS) return null;
        lastSearch = System.currentTimeMillis();
        return Pc.search(own, id);
    }

    private void use(Pc.Found found) {
        if (isDestroyed()) return;
        if (found == null) {
            if (online && ++misses < MISSES) return;
            offline("Your PC is not connected. This is what your phone has stored.");
            return;
        }
        if (!found.connected()) { // SkyDeck was restarted, or another device took over.
            offline("Your PC is on. Tap here and scan its code to connect.");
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

    private void offline(String text) {
        online = false;
        bar.setText(text);
        bar.setVisibility(View.VISIBLE);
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
        if (Pc.token != null) CookieManager.getInstance().setCookie(url, Pc.COOKIE + "=" + Pc.token + "; path=/; HttpOnly; SameSite=Strict");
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
            offline("Your PC is not connected. This is what your phone has stored."); // Show the stored page.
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

    // --- Updates --------------------------------------------------------------------

    boolean updatesAuto() {
        return choices.getBoolean("auto_update", true);
    }

    void setUpdatesAuto(boolean on) {
        choices.edit().putBoolean("auto_update", on).apply();
    }

    /** Look for a new version on the website. Quiet unless the user asked. */
    void checkForUpdate(boolean asked) {
        updater.execute(() -> {
            Updates.Release release = null;
            boolean reached = true;
            try {
                release = Updates.check(Updates.URL);
            } catch (IOException error) {
                reached = false;
                Log.i(TAG, "No update information: " + error.getMessage());
            }
            Updates.Release found = release;
            boolean answered = reached && found != null;
            main.post(() -> {
                if (isDestroyed()) return;
                if (Updates.isNewer(found, BuildConfig.VERSION_CODE)) offerUpdate(found);
                else if (asked) bridge.toast(answered ? "You have the latest version" : "Could not check for updates. Check your internet connection.");
            });
        });
    }

    private void offerUpdate(Updates.Release release) {
        if (updating) return;
        new AlertDialog.Builder(this)
                .setTitle("SkyDeck " + release.version() + " is out")
                .setMessage(release.notes().isEmpty() ? "You have " + BuildConfig.VERSION_NAME + "." : release.notes())
                .setPositiveButton("Download", (dialog, which) -> downloadUpdate(release))
                .setNegativeButton("Later", null)
                .show();
    }

    private void downloadUpdate(Updates.Release release) {
        updating = true;
        AtomicBoolean cancelled = new AtomicBoolean();
        ProgressBar bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        TextView percent = text("0%", 16, INK);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(12), dp(24), 0);
        box.addView(bar);
        box.addView(percent);
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("Downloading SkyDeck " + release.version())
                .setView(box)
                .setNegativeButton("Cancel", (d, which) -> cancelled.set(true))
                .setCancelable(false)
                .show();
        File apk = new File(getCacheDir(), "update.apk");
        long[] shown = {-1};
        updater.execute(() -> {
            String problem = null;
            try {
                Updates.download(release, apk, bytes -> {
                    long share = Math.min(100, bytes * 100 / release.size());
                    if (share == shown[0]) return; // Only when the number changes.
                    shown[0] = share;
                    main.post(() -> {
                        bar.setProgress((int) share);
                        percent.setText(share + "%");
                    });
                }, cancelled::get);
                main.post(() -> percent.setText("Checked. Android asks you to install it."));
                install(apk);
            } catch (Updates.Cancelled error) {
                problem = "Download cancelled";
            } catch (Updates.Damaged error) {
                problem = "The download was damaged, so SkyDeck deleted it. Try again later.";
            } catch (IOException | RuntimeException error) {
                Log.i(TAG, "Update stopped: " + error.getMessage());
                problem = "The update did not download. Try again later.";
            } finally {
                apk.delete(); // The installer has its own copy.
                main.post(() -> {
                    updating = false;
                    if (dialog.isShowing() && !isDestroyed()) dialog.dismiss();
                });
            }
            if (problem != null) bridge.toast(problem);
        });
    }

    /** Hand the checked file to Android, which asks the user and keeps only apps with the same key. */
    private void install(File apk) throws IOException {
        PackageInstaller installer = getPackageManager().getPackageInstaller();
        int id = installer.createSession(new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL));
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream in = new FileInputStream(apk); OutputStream out = session.openWrite("SkyDeck.apk", 0, apk.length())) {
                byte[] buffer = new byte[65536];
                for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
                session.fsync(out);
            }
            Intent done = new Intent(this, InstallDone.class);
            PendingIntent reply = PendingIntent.getBroadcast(this, id, done, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
            session.commit(reply.getIntentSender());
        } catch (IOException | RuntimeException error) {
            installer.abandonSession(id);
            throw error;
        }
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
        bar.setOnClickListener(view -> showSetup());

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
        Button scan = button("Scan the code", INK, BASE);
        scan.setOnClickListener(view -> startActivityForResult(new Intent(this, ScanActivity.class), SCAN));
        codeField = field("K7QM-3XFP", "Code");
        codeField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        addressField = field("Address, only if your PC is not found", "Address of your PC");
        addressField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        Button connect = button("Connect", RAISED, INK);
        connect.setOnClickListener(view -> {
            String key = codeField.getText().toString().replaceAll("[\\s-]", "");
            String typed = addressField.getText().toString().trim(), address = typed.isEmpty() ? null : Pc.address(typed);
            if (!key.matches("[A-Za-z0-9]{8}")) setupStatus.setText("The code has 8 letters and digits, such as K7QM-3XFP.");
            else if (!typed.isEmpty() && address == null) setupStatus.setText("That is not an address. SkyDeck shows it next to the code.");
            else pair(new Pc.Invitation(address, key));
        });
        setupStatus = text("", 16, CAUTION);
        setupStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        add(form, title, 0);
        add(form, text("Start SkyDeck on your PC. It shows a new code each time. Your phone must be on the same Wi-Fi to scan it.", 18, INK), 12);
        add(form, scan, 28);
        add(form, setupStatus, 14);
        add(form, text("Or type the code:", 16, DIM), 24);
        add(form, codeField, 6);
        add(form, addressField, 6);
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

    private EditText field(String hint, String description) {
        EditText field = new EditText(this);
        field.setHint(hint);
        field.setContentDescription(description);
        field.setSingleLine(true);
        field.setTextColor(INK);
        field.setHintTextColor(DIM);
        return field;
    }

    /** Use a code. Without an address, look for the PC where it was last, then in this Wi-Fi. */
    private void pair(Pc.Invitation invitation) {
        Inet4Address own = wifiAddress();
        String id = saved.getString("id", null), home = saved.getString("home", null);
        setupStatus.setText("Connecting…");
        connector.execute(() -> {
            Pc.Found found = null;
            if (invitation.url() != null) {
                found = Pc.ask(invitation.url(), 4000, null);
            } else {
                if (home != null) found = Pc.ask(home, 1500, null);
                if (found == null && own != null) found = Pc.search(own, null);
            }
            Pc.Found pc = found;
            main.post(() -> {
                if (pc == null) setupStatus.setText("Your PC does not answer. Check that this phone is on the same Wi-Fi and that Windows lets SkyDeck through the firewall.");
                else if (id == null || id.equals(pc.id())) use(pc, invitation.key());
                else askBeforeChange(pc, invitation.key());
            });
        });
    }

    /** A link could name any PC, and another PC replaces what is stored. */
    private void askBeforeChange(Pc.Found pc, String key) {
        new AlertDialog.Builder(this)
                .setTitle("Connect to another PC?")
                .setMessage("This phone then shows the logbook of the other PC. The copy of the present one is removed from this phone.")
                .setPositiveButton("Connect", (dialog, which) -> use(pc, key))
                .setNegativeButton("Cancel", (dialog, which) -> setupStatus.setText(""))
                .show();
    }

    private void use(Pc.Found pc, String key) {
        connector.execute(() -> {
            String token = null;
            try {
                token = Pc.connect(pc.url(), key);
            } catch (IOException error) {
                Log.i(TAG, "Not connected: " + error.getMessage());
            }
            if (token == null) {
                main.post(() -> setupStatus.setText("This code was used before or is wrong. Take the one that SkyDeck shows now."));
                return;
            }
            if (!pc.id().equals(saved.getString("id", null))) {
                store.clear(); // Another PC has another logbook.
                saved.edit().clear().apply();
            }
            Pc.token = token;
            saved.edit().putString("token", token).putString("id", pc.id()).apply();
            Pc.Found connected = Pc.ask(pc.url(), 4000, pc.id());
            main.post(() -> {
                if (connected == null || !connected.connected()) {
                    setupStatus.setText("Your PC stopped answering. Try again.");
                    return;
                }
                setup.setVisibility(View.GONE);
                codeField.setText("");
                online = false;
                base = null;
                use(connected);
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

package io.github.picchiiii.skydeck;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Talks to SkyDeck on the PC. Every method blocks, so none may run on the main thread. */
final class Pc {
    static final int PORT = 8420;

    /** An answer of the PC. */
    record Answer(int code, String type, byte[] body) {
        String text() {
            return new String(body, StandardCharsets.UTF_8);
        }
    }

    /** A SkyDeck that answered. {@code awayUrl} is null while watching from away is off. */
    record Found(String url, String id, String version, boolean connected, String awayUrl) {}

    /** Address and code from the PC's screen. Either may be null. */
    record Invitation(String url, String key) {}

    static final String COOKIE = "skydeck_device";
    /** Shows the PC that this phone scanned the code. Sent to the known PC only. */
    static volatile String token;

    private Pc() {}

    private static HttpURLConnection open(String url, int connectMs, int readMs) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(connectMs);
        connection.setReadTimeout(readMs);
        // Another device at this address must not lead elsewhere.
        connection.setInstanceFollowRedirects(false);
        connection.setUseCaches(false);
        return connection;
    }

    /** Fetch something from the known PC. */
    static Answer get(String url, int connectMs, int readMs) throws IOException {
        return get(url, connectMs, readMs, token);
    }

    private static Answer get(String url, int connectMs, int readMs, String cookie) throws IOException {
        HttpURLConnection connection = open(url, connectMs, readMs);
        if (cookie != null) connection.setRequestProperty("Cookie", COOKIE + "=" + cookie);
        try {
            int code = connection.getResponseCode();
            InputStream in = code < 400 ? connection.getInputStream() : connection.getErrorStream();
            String type = connection.getContentType();
            return new Answer(code, type == null ? "application/octet-stream" : type, in == null ? new byte[0] : Store.readAll(in));
        } finally {
            connection.disconnect();
        }
    }

    /**
     * Return the SkyDeck at an address, or null if there is none.
     *
     * @param known Id of the PC that may see this phone's token, or null.
     */
    static Found ask(String url, int timeoutMs, String known) {
        try {
            Found found = read(url, timeoutMs, null);
            boolean trusted = found != null && found.id().equals(known) && token != null;
            return trusted ? read(url, timeoutMs, token) : found;
        } catch (IOException | JSONException error) {
            return null;
        }
    }

    private static Found read(String url, int timeoutMs, String cookie) throws IOException, JSONException {
        Answer answer = get(url + "/api/pair", timeoutMs, 4000, cookie);
        if (answer.code() != 200) return null;
        JSONObject json = new JSONObject(answer.text());
        String id = json.getString("id");
        if (!id.matches("[0-9a-f]{32}")) return null;
        return new Found(url, id, json.getString("version"), json.getBoolean("connected"), json.isNull("away_url") ? null : json.getString("away_url"));
    }

    /** Use a code. Returns the token for this phone, or null if the PC refuses the code. */
    static String connect(String url, String key) throws IOException {
        HttpURLConnection connection = open(url + "/api/pair", 4000, 8000);
        try {
            connection.setRequestMethod("POST");
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("User-Agent", "SkyDeck app (Android)");
            try (OutputStream out = connection.getOutputStream()) {
                out.write(("{\"key\": \"" + key + "\"}").getBytes(StandardCharsets.UTF_8));
            }
            if (connection.getResponseCode() != 200) return null;
            String cookie = connection.getHeaderField("Set-Cookie");
            Matcher found = Pattern.compile("^" + COOKIE + "=([A-Za-z0-9_-]+)").matcher(cookie == null ? "" : cookie);
            return found.find() ? found.group(1) : null;
        } finally {
            connection.disconnect();
        }
    }

    /** Read what the QR code holds, {@code http://address:port/pair.html#KEY}, or null for another code. */
    static Invitation invitation(String text) {
        Matcher parts = Pattern.compile("^http://([^/?#]+)/pair\\.html#([A-Za-z0-9-]{8,9})$").matcher(text.trim());
        if (!parts.matches()) return null;
        String url = address(parts.group(1));
        return url == null || !isPrivate(url) ? null : new Invitation(url, parts.group(2));
    }

    /** Whether an address is at home or in a Tailscale network. A link must not lead the app anywhere else. */
    static boolean isPrivate(String url) {
        return url.matches("http://(10\\.\\d+|192\\.168|172\\.(1[6-9]|2\\d|3[01])|100\\.(6[4-9]|[7-9]\\d|1[01]\\d|12[0-7]))(\\.\\d+){2}:\\d+");
    }

    /** Look at every address of the home network. {@code id} is the PC to find, or null for any. */
    static Found search(Inet4Address own, String id) {
        byte[] base = own.getAddress();
        AtomicReference<Found> result = new AtomicReference<>();
        ExecutorService workers = Executors.newFixedThreadPool(48);
        List<Integer> hosts = new ArrayList<>();
        for (int host = 1; host < 255; host++) if (host != (base[3] & 255)) hosts.add(host);
        for (int host : hosts) {
            workers.execute(() -> {
                if (result.get() != null) return;
                String address = (base[0] & 255) + "." + (base[1] & 255) + "." + (base[2] & 255) + "." + host;
                try (Socket socket = new Socket()) {
                    socket.connect(new InetSocketAddress(address, PORT), 600);
                } catch (IOException error) {
                    return;
                }
                Found found = ask("http://" + address + ":" + PORT, 1500, id);
                if (found != null && (id == null || id.equals(found.id()))) result.compareAndSet(null, found);
            });
        }
        workers.shutdown();
        try {
            workers.awaitTermination(15, TimeUnit.SECONDS);
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
        }
        return result.get();
    }

    /** Turn typed text into an address such as {@code http://192.168.1.20:8420}, or null. */
    static String address(String typed) {
        String text = typed.trim().replaceFirst("(?i)^http://", "").replaceFirst("/.*$", "");
        if (!text.matches("[A-Za-z0-9.-]+(:\\d{1,5})?")) return null;
        return "http://" + (text.contains(":") ? text : text + ":" + PORT);
    }
}

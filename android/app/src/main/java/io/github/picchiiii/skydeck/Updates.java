package io.github.picchiiii.skydeck;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;
import java.util.function.BooleanSupplier;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * New versions of the app from the website. {@code website/publish.py} writes the file with each release;
 * SkyDeck on the PC reads the same one. Every method that uses the network blocks.
 */
final class Updates {
    static final String URL = BuildConfig.UPDATE_URL; // A local file in debug builds
    static final long MAX_BYTES = 100_000_000L;
    static final int MAX_NOTES = 2000;
    private static final int MAX_JSON = 64 * 1024;
    private static final int TIMEOUT_MS = 20_000;

    /** The newest app on the website. */
    record Release(String version, int code, String notes, String url, long size, String sha256) {}

    /** Told how many bytes have arrived. Called on the thread that downloads. */
    interface Progress {
        void received(long bytes);
    }

    /** The user stopped the download. */
    static final class Cancelled extends IOException {
        Cancelled() {
            super("Cancelled");
        }
    }

    /** The file did not match what the website published. */
    static final class Damaged extends IOException {
        Damaged() {
            super("The download was damaged");
        }
    }

    private Updates() {}

    /** Read the Android part of update.json. Null if anything is missing, or the file is on another site. */
    static Release parse(String json, String source) {
        try {
            JSONObject root = new JSONObject(json);
            JSONObject app = root.getJSONObject("android");
            Object code = app.get("versionCode"), size = app.get("size");
            if (!(code instanceof Integer number) || !(size instanceof Number bytes)) return null;
            String url = app.getString("url"), sha256 = app.getString("sha256").toLowerCase(Locale.ROOT);
            String version = app.optString("versionName", root.optString("version", ""));
            String notes = root.optString("notes", "").trim();
            if (number <= 0 || bytes.longValue() <= 0 || bytes.longValue() > MAX_BYTES) return null;
            if (!sha256.matches("[0-9a-f]{64}") || !sameSite(url, source) || version.isBlank()) return null;
            if (notes.length() > MAX_NOTES) notes = notes.substring(0, MAX_NOTES);
            return new Release(version, number, notes, url, bytes.longValue(), sha256);
        } catch (JSONException error) {
            return null;
        }
    }

    /** Whether a file lies on the site of the update file, so nobody else can offer one. */
    static boolean sameSite(String url, String source) {
        try {
            URI file = new URI(url), origin = new URI(source);
            return file.getScheme() != null && file.getHost() != null && file.getUserInfo() == null
                    && (file.getScheme().equals("https") || file.getScheme().equals("http"))
                    && file.getScheme().equals(origin.getScheme())
                    && file.getHost().equalsIgnoreCase(origin.getHost())
                    && file.getPort() == origin.getPort();
        } catch (URISyntaxException error) {
            return false;
        }
    }

    /** Whether the release is newer than the installed version code. */
    static boolean isNewer(Release release, int installed) {
        return release != null && release.code() > installed;
    }

    static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder();
        for (byte b : bytes) text.append(String.format("%02x", b));
        return text.toString();
    }

    private static MessageDigest sha256() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException(error); // Every Android has SHA-256.
        }
    }

    /** The SHA-256 of a file in lower-case hexadecimal. */
    static String sha256(File file) throws IOException {
        MessageDigest digest = sha256();
        try (InputStream in = new FileInputStream(file)) {
            byte[] buffer = new byte[65536];
            for (int n; (n = in.read(buffer)) > 0; ) digest.update(buffer, 0, n);
        }
        return hex(digest.digest());
    }

    /** Whether a file is exactly the published one. */
    static boolean matches(File file, Release release) throws IOException {
        return file.length() == release.size() && sha256(file).equals(release.sha256());
    }

    private static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(TIMEOUT_MS);
        connection.setReadTimeout(TIMEOUT_MS);
        connection.setInstanceFollowRedirects(false); // Only the website itself.
        connection.setUseCaches(false);
        connection.setRequestProperty("Cache-Control", "no-cache");
        connection.setRequestProperty("User-Agent", "SkyDeck");
        if (connection.getResponseCode() != 200) {
            connection.disconnect();
            throw new IOException("Status " + connection.getResponseCode());
        }
        return connection;
    }

    /** Fetch and read update.json. */
    static Release check(String source) throws IOException {
        HttpURLConnection connection = open(source);
        try (InputStream in = connection.getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            for (int n; (n = in.read(buffer)) > 0; ) {
                out.write(buffer, 0, n);
                if (out.size() > MAX_JSON) throw new IOException("Too large");
            }
            return parse(out.toString(StandardCharsets.UTF_8), source);
        } finally {
            connection.disconnect();
        }
    }

    /** Download the release and check it. Nothing is left behind if it does not match. */
    static void download(Release release, File target) throws IOException {
        download(release, target, bytes -> {}, () -> false);
    }

    /**
     * Download the release and check it, telling the progress. Nothing is left behind if it does not
     * match or is cancelled.
     */
    static void download(Release release, File target, Progress progress, BooleanSupplier cancelled) throws IOException {
        HttpURLConnection connection = open(release.url());
        try (InputStream in = connection.getInputStream(); OutputStream out = new FileOutputStream(target)) {
            byte[] buffer = new byte[65536];
            long received = 0;
            for (int n; (n = in.read(buffer)) > 0; ) {
                if (cancelled.getAsBoolean()) throw new Cancelled();
                received += n;
                if (received > release.size()) throw new Damaged();
                out.write(buffer, 0, n);
                progress.received(received);
            }
        } catch (IOException error) {
            target.delete();
            throw error;
        } finally {
            connection.disconnect();
        }
        if (!matches(target, release)) {
            target.delete();
            throw new Damaged();
        }
    }
}

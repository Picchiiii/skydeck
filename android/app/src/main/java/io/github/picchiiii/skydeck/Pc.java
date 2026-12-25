package io.github.picchiiii.skydeck;

import java.io.IOException;
import java.io.InputStream;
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
    record Found(String url, String id, String version, String awayUrl) {}

    private Pc() {}

    static Answer get(String url, int connectMs, int readMs) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(connectMs);
        connection.setReadTimeout(readMs);
        // Another device at this address must not lead elsewhere.
        connection.setInstanceFollowRedirects(false);
        connection.setUseCaches(false);
        try {
            int code = connection.getResponseCode();
            InputStream in = code < 400 ? connection.getInputStream() : connection.getErrorStream();
            String type = connection.getContentType();
            return new Answer(code, type == null ? "application/octet-stream" : type, in == null ? new byte[0] : Store.readAll(in));
        } finally {
            connection.disconnect();
        }
    }

    /** Return the SkyDeck at an address, or null if there is none. */
    static Found ask(String url, int timeoutMs) {
        try {
            Answer answer = get(url + "/api/connect", timeoutMs, 4000);
            if (answer.code() != 200) return null;
            JSONObject json = new JSONObject(answer.text());
            String id = json.getString("id");
            if (!id.matches("[0-9a-f]{32}")) return null;
            JSONObject away = json.getJSONObject("away");
            return new Found(url, id, json.getString("version"), away.isNull("url") ? null : away.getString("url"));
        } catch (IOException | JSONException error) {
            return null;
        }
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
                Found found = ask("http://" + address + ":" + PORT, 1500);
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

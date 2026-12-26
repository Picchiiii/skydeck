package io.github.picchiiii.skydeck;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import org.junit.Test;

/** Update file, versions and checksums of the app. Runs on the PC: gradlew test. */
public class UpdatesTest {
    private static final String SITE = "https://skydeck-copilot.vercel.app/update.json";
    private static final byte[] APK = "PK pretend this is SkyDeck".getBytes(StandardCharsets.UTF_8);

    private static String sha(byte[] bytes) throws Exception {
        return Updates.hex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private static String json(String url, Object code, Object size, String sha256) {
        return "{\"version\": \"1.7.0\", \"notes\": \"New things.\", \"windows\": {},"
                + " \"android\": {\"versionName\": \"1.7.0\", \"versionCode\": " + code + ", \"url\": \"" + url
                + "\", \"size\": " + size + ", \"sha256\": \"" + sha256 + "\"}}";
    }

    private static String good() throws Exception {
        return json("https://skydeck-copilot.vercel.app/SkyDeck.apk", 10700, APK.length, sha(APK));
    }

    @Test
    public void readsTheUpdateFile() throws Exception {
        Updates.Release release = Updates.parse(good(), SITE);
        assertNotNull(release);
        assertEquals("1.7.0", release.version());
        assertEquals(10700, release.code());
        assertEquals("New things.", release.notes());
        assertEquals(APK.length, release.size());
    }

    @Test
    public void ignoresWrongFiles() throws Exception {
        String hash = sha(APK);
        assertNull(Updates.parse("not json", SITE));
        assertNull(Updates.parse("{}", SITE));
        assertNull(Updates.parse("{\"android\": []}", SITE));
        assertNull(Updates.parse(json("https://example.org/SkyDeck.apk", 10700, 5, hash), SITE));
        assertNull(Updates.parse(json("http://skydeck-copilot.vercel.app/SkyDeck.apk", 10700, 5, hash), SITE));
        assertNull(Updates.parse(json("https://a:b@skydeck-copilot.vercel.app/SkyDeck.apk", 10700, 5, hash), SITE));
        assertNull(Updates.parse(json("https://skydeck-copilot.vercel.app/SkyDeck.apk", "\"10700\"", 5, hash), SITE));
        assertNull(Updates.parse(json("https://skydeck-copilot.vercel.app/SkyDeck.apk", 10700, 0, hash), SITE));
        assertNull(Updates.parse(json("https://skydeck-copilot.vercel.app/SkyDeck.apk", 10700, 5, "abc"), SITE));
        assertNull(Updates.parse(json("https://skydeck-copilot.vercel.app/SkyDeck.apk", -1, 5, hash), SITE));
    }

    @Test
    public void onlyAHigherVersionCodeIsNewer() throws Exception {
        Updates.Release release = Updates.parse(good(), SITE);
        assertTrue(Updates.isNewer(release, 10600));
        assertFalse(Updates.isNewer(release, 10700));
        assertFalse(Updates.isNewer(release, 10701));
        assertFalse(Updates.isNewer(null, 10600));
    }

    @Test
    public void checksTheChecksum() throws Exception {
        File file = File.createTempFile("skydeck", ".apk");
        try {
            Files.write(file.toPath(), APK);
            Updates.Release release = Updates.parse(good(), SITE);
            assertEquals(sha(APK), Updates.sha256(file));
            assertTrue(Updates.matches(file, release));
            Files.write(file.toPath(), "PK something else".getBytes(StandardCharsets.UTF_8));
            assertFalse(Updates.matches(file, release));
        } finally {
            file.delete();
        }
    }

    /** A tiny web server that answers every request with the same file. */
    private static ServerSocket serve(byte[] body) throws IOException {
        ServerSocket server = new ServerSocket(0, 5, InetAddress.getLoopbackAddress());
        Thread thread = new Thread(() -> {
            while (!server.isClosed()) {
                try (Socket client = server.accept(); OutputStream out = client.getOutputStream()) {
                    client.getInputStream().read(new byte[8192]);
                    String head = "HTTP/1.1 200 OK\r\nContent-Length: " + body.length + "\r\nConnection: close\r\n\r\n";
                    out.write(head.getBytes(StandardCharsets.US_ASCII));
                    out.write(body);
                } catch (IOException closed) {
                    return;
                }
            }
        });
        thread.setDaemon(true);
        thread.start();
        return server;
    }

    @Test
    public void keepsAGoodDownloadAndDeletesADamagedOne() throws Exception {
        ServerSocket server = serve(APK);
        File target = File.createTempFile("skydeck", ".apk");
        try {
            String base = "http://127.0.0.1:" + server.getLocalPort();
            Updates.Release release = Updates.parse(json(base + "/SkyDeck.apk", 10700, APK.length, sha(APK)), base + "/update.json");
            Updates.download(release, target);
            assertTrue(Updates.matches(target, release));

            String wrong = sha("something else".getBytes(StandardCharsets.UTF_8));
            Updates.Release bad = Updates.parse(json(base + "/SkyDeck.apk", 10700, APK.length, wrong), base + "/update.json");
            assertThrows(Updates.Damaged.class, () -> Updates.download(bad, target));
            assertFalse(target.exists());
        } finally {
            server.close();
            target.delete();
        }
    }

    @Test
    public void tellsTheProgressAndStopsWhenCancelled() throws Exception {
        ServerSocket server = serve(APK);
        File target = File.createTempFile("skydeck", ".apk");
        try {
            String base = "http://127.0.0.1:" + server.getLocalPort();
            Updates.Release release = Updates.parse(json(base + "/SkyDeck.apk", 10700, APK.length, sha(APK)), base + "/update.json");
            long[] last = {0};
            Updates.download(release, target, bytes -> last[0] = bytes, () -> false);
            assertEquals(APK.length, last[0]);
            assertThrows(Updates.Cancelled.class, () -> Updates.download(release, target, bytes -> {}, () -> true));
            assertFalse(target.exists());
        } finally {
            server.close();
            target.delete();
        }
    }
}

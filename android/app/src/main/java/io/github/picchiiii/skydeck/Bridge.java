package io.github.picchiiii.skydeck;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;
import android.speech.tts.TextToSpeech;
import android.util.Base64;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.widget.Toast;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Locale;

/** What the page may ask of the app; used by native.js. Called on a thread of the web view. */
final class Bridge {
    private final MainActivity activity;
    private final TextToSpeech voice;
    private volatile boolean voiceReady;

    Bridge(MainActivity activity) {
        this.activity = activity;
        voice = new TextToSpeech(activity, status -> voiceReady = status == TextToSpeech.SUCCESS);
    }

    void close() {
        voice.shutdown();
    }

    @JavascriptInterface
    public void speak(String text, float rate) {
        if (!voiceReady || text.isBlank()) return;
        voice.setLanguage(Locale.US);
        voice.setSpeechRate(rate);
        voice.speak(text, TextToSpeech.QUEUE_ADD, null, "skydeck");
    }

    @JavascriptInterface
    public boolean isSpeaking() {
        return voiceReady && voice.isSpeaking();
    }

    @JavascriptInterface
    public void stopSpeaking() {
        if (voiceReady) voice.stop();
    }

    @JavascriptInterface
    public void keepAwake(boolean on) {
        activity.runOnUiThread(() -> {
            if (on) activity.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else activity.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
    }

    @JavascriptInterface
    public void changePc() {
        activity.runOnUiThread(activity::showSetup);
    }

    @JavascriptInterface
    public boolean updatesAuto() {
        return activity.updatesAuto();
    }

    @JavascriptInterface
    public void setUpdatesAuto(boolean on) {
        activity.setUpdatesAuto(on);
    }

    @JavascriptInterface
    public void checkForUpdates() {
        activity.runOnUiThread(() -> activity.checkForUpdate(true));
    }

    @JavascriptInterface
    public String appVersion() {
        return BuildConfig.VERSION_NAME;
    }

    @JavascriptInterface
    public void keepPicture(String name, String data, boolean share) {
        try {
            Uri uri = save(name, "image/png", Base64.decode(data, Base64.DEFAULT), true);
            if (!share) return;
            Intent send = new Intent(Intent.ACTION_SEND).setType("image/png").putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            activity.startActivity(Intent.createChooser(send, null));
        } catch (IOException | IllegalArgumentException error) {
            toast("Could not save the picture");
        }
    }

    /** Save a file where the phone's gallery or file manager shows it. */
    Uri save(String name, String type, byte[] body, boolean picture) throws IOException {
        ContentResolver files = activity.getContentResolver();
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, name.replaceAll("[^A-Za-z0-9._-]", "_"));
        values.put(MediaStore.MediaColumns.MIME_TYPE, type);
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, (picture ? Environment.DIRECTORY_PICTURES : Environment.DIRECTORY_DOWNLOADS) + "/SkyDeck");
        Uri uri = files.insert(picture ? MediaStore.Images.Media.EXTERNAL_CONTENT_URI : MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (uri == null) throw new IOException("No storage");
        try (OutputStream out = files.openOutputStream(uri)) {
            if (out == null) throw new IOException("No storage");
            out.write(body);
        }
        toast(picture ? "Saved to Pictures, SkyDeck" : "Saved to Downloads, SkyDeck");
        return uri;
    }

    void toast(String text) {
        activity.runOnUiThread(() -> Toast.makeText(activity, text, Toast.LENGTH_LONG).show());
    }
}

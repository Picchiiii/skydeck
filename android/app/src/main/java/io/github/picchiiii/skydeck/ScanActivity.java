package io.github.picchiiii.skydeck;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.hardware.Camera;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.widget.FrameLayout;
import android.widget.TextView;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.DecodeHintType;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.IOException;
import java.util.List;
import java.util.Map;

/**
 * Reads the code on the PC's screen. Pictures stay in memory and are never stored.
 *
 * <p>Uses the old camera interface: it is a tenth of the code of its successor, still works on
 * every phone, and reading a code needs nothing more.
 */
@SuppressWarnings("deprecation")
public final class ScanActivity extends Activity implements SurfaceHolder.Callback, Camera.PreviewCallback {
    static final String TEXT = "text";
    private static final int WIDEST = 1920;

    private final QRCodeReader reader = new QRCodeReader();
    private SurfaceView surface;
    private FrameLayout root;
    private TextView hint;
    private Camera camera;
    private Camera.Size size;
    private boolean ready;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        surface = new SurfaceView(this);
        surface.getHolder().addCallback(this);
        root.addView(surface, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        hint = new TextView(this);
        hint.setText("Point the camera at the code on your PC");
        hint.setTextColor(Color.WHITE);
        hint.setTextSize(18);
        hint.setGravity(Gravity.CENTER);
        hint.setBackgroundColor(0xB30B1728);
        int space = Math.round(24 * getResources().getDisplayMetrics().density);
        hint.setPadding(space, space, space, space * 2);
        root.addView(hint, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
        setContentView(root);
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.CAMERA}, 1);
        }
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) start();
        else hint.setText("SkyDeck may not use the camera. Go back and type the code, or allow the camera in the settings of your phone.");
    }

    @Override
    protected void onResume() {
        super.onResume();
        start();
    }

    @Override
    protected void onPause() {
        stop();
        super.onPause();
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        ready = true;
        start();
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {}

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        ready = false;
        stop();
    }

    private void start() {
        if (!ready || camera != null || checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) return;
        try {
            int id = backCamera();
            camera = Camera.open(id);
            Camera.Parameters settings = camera.getParameters();
            size = best(settings.getSupportedPreviewSizes());
            settings.setPreviewSize(size.width, size.height);
            if (settings.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) {
                settings.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            }
            camera.setParameters(settings);
            int turn = turn(id);
            camera.setDisplayOrientation(turn);
            fill(turn % 180 != 0);
            camera.setPreviewDisplay(surface.getHolder());
            camera.startPreview();
            camera.setOneShotPreviewCallback(this);
        } catch (IOException | RuntimeException error) { // The old interface throws plain RuntimeExceptions.
            Log.w("SkyDeck", "Camera", error);
            stop();
            hint.setText("The camera does not start. Go back and type the code instead.");
        }
    }

    private void stop() {
        if (camera == null) return;
        camera.setOneShotPreviewCallback(null);
        camera.release();
        camera = null;
    }

    private static int backCamera() {
        Camera.CameraInfo info = new Camera.CameraInfo();
        for (int i = 0; i < Camera.getNumberOfCameras(); i++) {
            Camera.getCameraInfo(i, info);
            if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) return i;
        }
        return 0;
    }

    private static Camera.Size best(List<Camera.Size> sizes) {
        Camera.Size best = null;
        for (Camera.Size s : sizes) {
            if (s.width <= WIDEST && (best == null || s.width * s.height > best.width * best.height)) best = s;
        }
        return best == null ? sizes.get(0) : best;
    }

    private int turn(int id) {
        Camera.CameraInfo info = new Camera.CameraInfo();
        Camera.getCameraInfo(id, info);
        int screen = switch (getWindowManager().getDefaultDisplay().getRotation()) {
            case Surface.ROTATION_90 -> 90;
            case Surface.ROTATION_180 -> 180;
            case Surface.ROTATION_270 -> 270;
            default -> 0;
        };
        return info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT ? (720 - info.orientation - screen) % 360 : (info.orientation - screen + 360) % 360;
    }

    /** Make the picture cover the screen without stretching it. */
    private void fill(boolean upright) {
        float w = upright ? size.height : size.width, h = upright ? size.width : size.height;
        float scale = Math.max(root.getWidth() / w, root.getHeight() / h);
        surface.setLayoutParams(new FrameLayout.LayoutParams(Math.round(w * scale), Math.round(h * scale), Gravity.CENTER));
    }

    @Override
    public void onPreviewFrame(byte[] data, Camera source) {
        if (camera == null) return;
        String text = read(reader, data, size.width, size.height);
        if (text == null) {
            camera.setOneShotPreviewCallback(this);
            return;
        }
        setResult(RESULT_OK, new Intent().putExtra(TEXT, text));
        finish();
    }

    /** Return the text of a QR code in a picture, or null. Codes may be turned any way. */
    static String read(QRCodeReader reader, byte[] data, int width, int height) {
        PlanarYUVLuminanceSource light = new PlanarYUVLuminanceSource(data, width, height, 0, 0, width, height, false);
        try {
            return reader.decode(new BinaryBitmap(new HybridBinarizer(light)), Map.of(DecodeHintType.TRY_HARDER, true)).getText();
        } catch (ReaderException error) {
            return null; // No code in this picture.
        } finally {
            reader.reset();
        }
    }
}

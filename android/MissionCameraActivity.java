package org.dailymission.camera;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.ImageDecoder;
import android.os.Bundle;
import android.util.Log;
import android.util.Size;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.activity.ComponentActivity;
import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.camera.core.CameraSelector;
import androidx.camera.core.ImageCapture;
import androidx.camera.core.ImageCaptureException;
import androidx.camera.core.Preview;
import androidx.camera.core.resolutionselector.ResolutionSelector;
import androidx.camera.core.resolutionselector.ResolutionStrategy;
import androidx.camera.lifecycle.ProcessCameraProvider;
import androidx.camera.view.PreviewView;
import androidx.core.content.ContextCompat;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;

import org.kivy.android.PythonActivity;
import com.google.common.util.concurrent.ListenableFuture;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MissionCameraActivity extends ComponentActivity {
    private static final String DIRECTORY = "captureDirectory";
    private static final String REGISTRATION = "photoRegistration";
    private static final String TAG = "DailyMissionCamera";
    private static final int MAX_PHOTO_EDGE = 1600;
    private static final int MAX_PHOTO_BYTES = 2 * 1024 * 1024;
    private final ExecutorService photoWorker = Executors.newSingleThreadExecutor();
    private File directory;
    private PreviewView previewView;
    private Button shutter;
    private TextView notice;
    private ImageCapture capture;
    private boolean finished;

    public static String noBackupDirectory() {
        PythonActivity host = PythonActivity.mActivity;
        return host == null ? null : host.getNoBackupFilesDir().getAbsolutePath();
    }

    public static void open(String path, boolean registration) {
        PythonActivity host = PythonActivity.mActivity;
        if (host == null || host.isFinishing()) {
            writeResult(new File(path), "error");
            return;
        }
        host.runOnUiThread(() -> {
            try {
                host.startActivity(new Intent(host, MissionCameraActivity.class)
                        .putExtra(DIRECTORY, path).putExtra(REGISTRATION, registration));
            } catch (RuntimeException error) {
                Log.e(TAG, "Unable to open the in-app camera", error);
                writeResult(new File(path), "error");
            }
        });
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        String path = getIntent().getStringExtra(DIRECTORY);
        try {
            if (path == null) {
                finish();
                return;
            }
            directory = new File(path).getCanonicalFile();
            File cache = getCacheDir().getCanonicalFile();
            if (!directory.isDirectory() || !directory.getPath().startsWith(cache.getPath() + File.separator)) {
                finish();
                return;
            }
        } catch (IOException error) {
            Log.e(TAG, "Invalid capture directory", error);
            finish();
            return;
        }

        createScreen();
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                complete("cancelled");
            }
        });

        ActivityResultLauncher<String> permission = registerForActivityResult(new ActivityResultContracts.RequestPermission(),
                granted -> {
                    if (granted) {
                        startPreview();
                    } else {
                        complete("denied");
                    }
                });
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            startPreview();
        } else if (state == null) {
            permission.launch(Manifest.permission.CAMERA);
        }
    }

    private void createScreen() {
        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setBackgroundColor(Color.rgb(35, 24, 37));
        screen.setGravity(Gravity.CENTER_HORIZONTAL);

        notice = new TextView(this);
        boolean registration = getIntent().getBooleanExtra(REGISTRATION, false);
        notice.setText(registration ? "등록 QR 전체가 보이도록 맞춰 주세요." : "촬영하면 사진이 AI에 전송돼요.");
        notice.setGravity(Gravity.CENTER);
        notice.setTextColor(Color.WHITE);
        notice.setTextSize(16);
        screen.addView(notice, new LinearLayout.LayoutParams(-1, dp(56)));

        previewView = new PreviewView(this);
        previewView.setImplementationMode(PreviewView.ImplementationMode.COMPATIBLE);
        screen.addView(previewView, new LinearLayout.LayoutParams(-1, 0, 1));

        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER);
        Button cancel = new Button(this);
        cancel.setText("취소");
        cancel.setOnClickListener(view -> complete("cancelled"));
        actions.addView(cancel);
        shutter = new Button(this);
        shutter.setText(registration ? "QR 촬영" : "촬영하고 인증");
        shutter.setEnabled(false);
        shutter.setOnClickListener(view -> takePhoto());
        actions.addView(shutter);
        screen.addView(actions, new LinearLayout.LayoutParams(-1, dp(68)));
        ViewCompat.setOnApplyWindowInsetsListener(screen, (view, insets) -> {
            Insets bars = insets.getInsets(WindowInsetsCompat.Type.systemBars());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
        setContentView(screen);
    }

    private int dp(int amount) {
        return Math.round(amount * getResources().getDisplayMetrics().density);
    }

    private void startPreview() {
        ListenableFuture<ProcessCameraProvider> provider = ProcessCameraProvider.getInstance(this);
        provider.addListener(() -> {
            if (finished || isDestroyed()) {
                return;
            }
            try {
                ProcessCameraProvider cameras = provider.get();
                CameraSelector selector = cameras.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)
                        ? CameraSelector.DEFAULT_BACK_CAMERA : CameraSelector.DEFAULT_FRONT_CAMERA;
                if (!cameras.hasCamera(selector)) {
                    complete("unavailable");
                    return;
                }
                Preview preview = new Preview.Builder().build();
                preview.setSurfaceProvider(previewView.getSurfaceProvider());
                capture = new ImageCapture.Builder()
                        .setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
                        .setResolutionSelector(new ResolutionSelector.Builder()
                                .setResolutionStrategy(new ResolutionStrategy(new Size(1920, 1440),
                                        ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER))
                                .build())
                        .build();
                cameras.bindToLifecycle(this, selector, preview, capture);
                previewView.getPreviewStreamState().observe(this, stream -> {
                    if (!finished && stream == PreviewView.StreamState.STREAMING) {
                        shutter.setEnabled(true);
                    }
                });
            } catch (Exception error) {
                Log.e(TAG, "Unable to start camera preview", error);
                complete("error");
            }
        }, ContextCompat.getMainExecutor(this));
    }

    private void takePhoto() {
        if (finished || capture == null || !shutter.isEnabled()) {
            return;
        }
        shutter.setEnabled(false);
        notice.setText("사진을 저장하고 있어요.");
        if (previewView.getDisplay() != null) {
            capture.setTargetRotation(previewView.getDisplay().getRotation());
        }
        File rawPhoto = new File(directory, "capture.jpg");
        File uploadPhoto = new File(directory, "mission.jpg");
        capture.takePicture(new ImageCapture.OutputFileOptions.Builder(rawPhoto).build(),
                ContextCompat.getMainExecutor(this), new ImageCapture.OnImageSavedCallback() {
                    @Override
                    public void onImageSaved(ImageCapture.OutputFileResults output) {
                        if (finished || isDestroyed()) {
                            rawPhoto.delete();
                        } else {
                            photoWorker.execute(() -> {
                                boolean prepared = false;
                                try {
                                    prepareUploadPhoto(rawPhoto, uploadPhoto);
                                    prepared = true;
                                } catch (IOException | RuntimeException error) {
                                    Log.e(TAG, "Unable to prepare mission photo", error);
                                } finally {
                                    rawPhoto.delete();
                                }
                                boolean success = prepared;
                                runOnUiThread(() -> {
                                    if (finished || isDestroyed()) {
                                        uploadPhoto.delete();
                                    } else {
                                        complete(success ? "saved" : "unreadable");
                                    }
                                });
                            });
                        }
                    }

                    @Override
                    public void onError(ImageCaptureException error) {
                        Log.e(TAG, "Unable to save mission photo", error);
                        rawPhoto.delete();
                        if (!finished) {
                            complete("error");
                        }
                    }
                });
    }

    private static void prepareUploadPhoto(File source, File destination) throws IOException {
        // Android's decoder applies the camera's EXIF orientation before re-encoding.
        Bitmap photo = ImageDecoder.decodeBitmap(ImageDecoder.createSource(source), (decoder, info, input) -> {
            Size size = info.getSize();
            int edge = Math.max(size.getWidth(), size.getHeight());
            decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            if (edge > MAX_PHOTO_EDGE) {
                decoder.setTargetSize(
                        Math.max(1, size.getWidth() * MAX_PHOTO_EDGE / edge),
                        Math.max(1, size.getHeight() * MAX_PHOTO_EDGE / edge));
            }
        });
        try {
            for (int quality : new int[]{86, 70, 55}) {
                try (FileOutputStream stream = new FileOutputStream(destination)) {
                    if (!photo.compress(Bitmap.CompressFormat.JPEG, quality, stream)) {
                        throw new IOException("Unable to encode the mission photo");
                    }
                }
                if (destination.length() > 0 && destination.length() <= MAX_PHOTO_BYTES) {
                    return;
                }
            }
            throw new IOException("The encoded mission photo exceeds the upload limit");
        } finally {
            photo.recycle();
        }
    }

    @Override
    protected void onDestroy() {
        photoWorker.shutdown();
        super.onDestroy();
    }

    private void complete(String status) {
        if (finished) {
            return;
        }
        finished = true;
        if (!status.equals("saved")) {
            new File(directory, "mission.jpg").delete();
        }
        writeResult(directory, status);
        finish();
    }

    private static void writeResult(File directory, String status) {
        try {
            java.nio.file.Path pending = new File(directory, "result.tmp").toPath();
            Files.write(pending, status.getBytes(StandardCharsets.US_ASCII));
            Files.move(pending, new File(directory, "result").toPath(),
                    StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException error) {
            Log.e(TAG, "Unable to report capture result", error);
        }
    }
}

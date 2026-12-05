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
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.activity.ComponentActivity;
import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.camera.core.Camera;
import androidx.camera.core.CameraSelector;
import androidx.camera.core.CameraState;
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
    private static final String TAG = "DailyMissionCamera";
    private static final int MAX_PHOTO_EDGE = 1600;
    private static final int MAX_PHOTO_BYTES = 2 * 1024 * 1024;
    private final ExecutorService photoWorker = Executors.newSingleThreadExecutor();
    private File directory;
    private PreviewView previewView;
    private Button shutter;
    private Button switchCamera;
    private TextView notice;
    private ProcessCameraProvider cameras;
    private Camera camera;
    private Preview preview;
    private ImageCapture capture;
    private boolean hasFrontCamera;
    private boolean hasBackCamera;
    private boolean frontCamera;
    private boolean takingPhoto;
    private boolean finished;

    public static String[] bootstrapEnvironment() {
        PythonActivity host = PythonActivity.mActivity;
        if (host == null) {
            return null;
        }
        String root = host.getAppRoot();
        return new String[]{
                "ANDROID_ENTRYPOINT", host.getEntryPoint(root),
                "ANDROID_ARGUMENT", root,
                "ANDROID_APP_PATH", root,
                "ANDROID_PRIVATE", host.getFilesDir().getAbsolutePath(),
                "ANDROID_UNPACK", root,
                "PYTHONHOME", root,
                "PYTHONPATH", root + ":" + root + "/lib",
                "PYTHONOPTIMIZE", "2"
        };
    }

    public static void open(String path) {
        PythonActivity host = PythonActivity.mActivity;
        if (host == null || host.isFinishing()) {
            writeResult(new File(path), "error");
            return;
        }
        host.runOnUiThread(() -> {
            try {
                host.startActivity(new Intent(host, MissionCameraActivity.class)
                        .putExtra(DIRECTORY, path));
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
        notice.setText("촬영한 사진을 인증샷으로 저장해요.");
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
        switchCamera = new Button(this);
        switchCamera.setText("카메라 전환");
        switchCamera.setVisibility(View.GONE);
        switchCamera.setOnClickListener(view -> changeCamera());
        actions.addView(switchCamera);
        shutter = new Button(this);
        shutter.setText("촬영하고 등록");
        shutter.setEnabled(false);
        shutter.setOnClickListener(view -> takePhoto());
        actions.addView(shutter);
        previewView.getPreviewStreamState().observe(this, stream -> updateActions());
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
                cameras = provider.get();
                hasBackCamera = cameras.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA);
                hasFrontCamera = cameras.hasCamera(CameraSelector.DEFAULT_FRONT_CAMERA);
                if (!hasBackCamera && !hasFrontCamera) {
                    complete("unavailable");
                    return;
                }
                switchCamera.setVisibility(hasBackCamera && hasFrontCamera ? View.VISIBLE : View.GONE);
                bindCamera(!hasBackCamera);
            } catch (Exception error) {
                Log.e(TAG, "Unable to start camera preview", error);
                complete("error");
            }
        }, ContextCompat.getMainExecutor(this));
    }

    private void bindCamera(boolean useFrontCamera) {
        shutter.setEnabled(false);
        switchCamera.setEnabled(false);
        unbindCamera();

        Preview nextPreview = new Preview.Builder().build();
        nextPreview.setSurfaceProvider(previewView.getSurfaceProvider());
        ImageCapture nextCapture = new ImageCapture.Builder()
                .setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
                .setResolutionSelector(new ResolutionSelector.Builder()
                        .setResolutionStrategy(new ResolutionStrategy(new Size(1920, 1440),
                                ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER))
                        .build())
                .build();
        CameraSelector selector = useFrontCamera ? CameraSelector.DEFAULT_FRONT_CAMERA : CameraSelector.DEFAULT_BACK_CAMERA;
        camera = cameras.bindToLifecycle(this, selector, nextPreview, nextCapture);
        preview = nextPreview;
        capture = nextCapture;
        frontCamera = useFrontCamera;
        notice.setText(frontCamera ? "전면 카메라" : "후면 카메라");
        switchCamera.setText(frontCamera ? "후면으로" : "전면으로");
        camera.getCameraInfo().getCameraState().observe(this, state -> updateActions());
        updateActions();
    }

    private void unbindCamera() {
        if (camera != null) {
            camera.getCameraInfo().getCameraState().removeObservers(this);
            cameras.unbind(preview, capture);
            camera = null;
            preview = null;
            capture = null;
        }
    }

    private void changeCamera() {
        if (finished || takingPhoto || camera == null || !hasFrontCamera || !hasBackCamera) {
            return;
        }
        boolean previousCamera = frontCamera;
        try {
            bindCamera(!previousCamera);
        } catch (RuntimeException error) {
            Log.w(TAG, "Unable to switch mission camera", error);
            try {
                bindCamera(previousCamera);
                notice.setText("카메라를 전환할 수 없어요.");
            } catch (RuntimeException retryError) {
                Log.e(TAG, "Unable to restart the previous camera", retryError);
                complete("error");
            }
        }
    }

    private void updateActions() {
        boolean canUseCamera = camera != null && !takingPhoto && !finished;
        CameraState state = camera == null ? null : camera.getCameraInfo().getCameraState().getValue();
        shutter.setEnabled(canUseCamera && state != null && state.getType() == CameraState.Type.OPEN
                && previewView.getPreviewStreamState().getValue() == PreviewView.StreamState.STREAMING);
        switchCamera.setEnabled(canUseCamera && hasFrontCamera && hasBackCamera);
    }

    private void takePhoto() {
        if (finished || capture == null || !shutter.isEnabled()) {
            return;
        }
        takingPhoto = true;
        updateActions();
        notice.setText("사진을 저장하고 있어요.");
        if (previewView.getDisplay() != null) {
            capture.setTargetRotation(previewView.getDisplay().getRotation());
        }
        File rawPhoto = new File(directory, "capture.jpg");
        File registeredPhoto = new File(directory, "mission.jpg");
        ImageCapture.Metadata metadata = new ImageCapture.Metadata();
        // Match the front-camera preview; ImageDecoder applies the resulting EXIF transform.
        metadata.setReversedHorizontal(frontCamera);
        ImageCapture.OutputFileOptions options = new ImageCapture.OutputFileOptions.Builder(rawPhoto)
                .setMetadata(metadata)
                .build();
        capture.takePicture(options,
                ContextCompat.getMainExecutor(this), new ImageCapture.OnImageSavedCallback() {
                    @Override
                    public void onImageSaved(ImageCapture.OutputFileResults output) {
                        if (finished || isDestroyed()) {
                            rawPhoto.delete();
                        } else {
                            photoWorker.execute(() -> {
                                boolean prepared = false;
                                try {
                                    prepareRegisteredPhoto(rawPhoto, registeredPhoto);
                                    prepared = true;
                                } catch (IOException | RuntimeException error) {
                                    Log.e(TAG, "Unable to prepare mission photo", error);
                                } finally {
                                    rawPhoto.delete();
                                }
                                boolean success = prepared;
                                runOnUiThread(() -> {
                                    if (finished || isDestroyed()) {
                                        registeredPhoto.delete();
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

    private static void prepareRegisteredPhoto(File source, File destination) throws IOException {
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
            throw new IOException("The encoded mission photo exceeds the size limit");
        } finally {
            photo.recycle();
        }
    }

    @Override
    protected void onDestroy() {
        unbindCamera();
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

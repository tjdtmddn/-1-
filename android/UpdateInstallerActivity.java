package org.dailymission.update;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.util.AtomicFile;
import android.util.Log;

import androidx.core.content.FileProvider;
import org.kivy.android.PythonActivity;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class UpdateInstallerActivity extends Activity {
    private static final String TAG = "DailyMissionUpdate";
    private static final String DIRECTORY = "daily-mission-update";
    private static final String APK = "daily-mission-android.apk";
    private static final String VERSION = "version";
    private static final String WAITING = "waiting_for_permission";
    private static final String PREFERENCES = "in_app_update";
    private static final int INSTALL_PERMISSION = 1;
    private static final long RESTART_WINDOW_MS = 30 * 60 * 1000;
    private boolean waitingForPermission;

    public static void open(String path, String version) {
        PythonActivity host = PythonActivity.mActivity;
        if (host == null || host.isFinishing()) {
            return;
        }
        File directory = new File(host.getCacheDir(), DIRECTORY);
        host.runOnUiThread(() -> {
            try {
                if (!new File(path).getCanonicalFile().equals(directory.getCanonicalFile())) {
                    throw new IOException("Unexpected update cache directory");
                }
                host.startActivity(new Intent(host, UpdateInstallerActivity.class).putExtra(VERSION, version));
            } catch (IOException | RuntimeException error) {
                Log.e(TAG, "Unable to open update installer", error);
                report(directory, "error");
            }
        });
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null && state.getBoolean(WAITING)) {
            waitingForPermission = true;
            return;
        }
        if (getPackageManager().canRequestPackageInstalls()) {
            install();
        } else {
            try {
                waitingForPermission = true;
                startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.fromParts("package", getPackageName(), null)), INSTALL_PERMISSION);
            } catch (RuntimeException error) {
                Log.e(TAG, "Unable to open Android install permissions", error);
                finishWith("permission");
            }
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        state.putBoolean(WAITING, waitingForPermission);
        super.onSaveInstanceState(state);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == INSTALL_PERMISSION) {
            waitingForPermission = false;
            if (getPackageManager().canRequestPackageInstalls()) {
                install();
            } else {
                finishWith("permission");
            }
        }
    }

    private void install() {
        new Thread(this::validateAndOpen, "mission-update-check").start();
    }

    private void validateAndOpen() {
        try {
            File apk = new File(new File(getCacheDir(), DIRECTORY), APK);
            PackageManager manager = getPackageManager();
            String expectedVersion = getIntent().getStringExtra(VERSION);
            PackageInfo installed = manager.getPackageInfo(getPackageName(), PackageManager.GET_SIGNING_CERTIFICATES);
            PackageInfo candidate = manager.getPackageArchiveInfo(apk.getPath(), PackageManager.GET_SIGNING_CERTIFICATES);
            if (candidate == null || !getPackageName().equals(candidate.packageName)
                    || expectedVersion == null || !expectedVersion.equals(candidate.versionName)
                    || candidate.getLongVersionCode() <= installed.getLongVersionCode()
                    || candidate.signingInfo == null || installed.signingInfo == null
                    || !Arrays.equals(candidate.signingInfo.getApkContentsSigners(),
                                      installed.signingInfo.getApkContentsSigners())) {
                runOnUiThread(() -> finishWith("incompatible"));
                return;
            }

            Uri uri = FileProvider.getUriForFile(this, getPackageName() + ".updates", apk);
            Intent intent = new Intent(Intent.ACTION_INSTALL_PACKAGE)
                    .setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            ResolveInfo installer = manager.resolveActivity(intent,
                    PackageManager.MATCH_DEFAULT_ONLY | PackageManager.MATCH_SYSTEM_ONLY);
            if (installer == null || installer.activityInfo == null) {
                runOnUiThread(() -> finishWith("error"));
                return;
            }
            intent.setComponent(new ComponentName(installer.activityInfo.packageName, installer.activityInfo.name));
            runOnUiThread(() -> openSystemInstaller(intent, candidate.getLongVersionCode()));
        } catch (PackageManager.NameNotFoundException | RuntimeException error) {
            Log.e(TAG, "Unable to validate update APK", error);
            runOnUiThread(() -> finishWith("error"));
        }
    }

    private void openSystemInstaller(Intent intent, long versionCode) {
        if (isFinishing() || isDestroyed()) {
            return;
        }
        try {
            getSharedPreferences(PREFERENCES, MODE_PRIVATE).edit()
                    .putLong("target", versionCode)
                    .putLong("requested_at", System.currentTimeMillis()).commit();
            startActivity(intent);
            finishWith("opened");
        } catch (RuntimeException error) {
            getSharedPreferences(PREFERENCES, MODE_PRIVATE).edit().clear().apply();
            Log.e(TAG, "Unable to start Android package installer", error);
            finishWith("error");
        }
    }

    private void finishWith(String status) {
        if (isFinishing() || isDestroyed()) {
            return;
        }
        report(new File(getCacheDir(), DIRECTORY), status);
        finish();
    }

    private static void report(File directory, String status) {
        AtomicFile result = new AtomicFile(new File(directory, "result"));
        FileOutputStream stream = null;
        try {
            stream = result.startWrite();
            stream.write(status.getBytes(StandardCharsets.US_ASCII));
            result.finishWrite(stream);
        } catch (IOException error) {
            result.failWrite(stream);
            Log.e(TAG, "Unable to report update status", error);
        }
    }

    public static final class ApkProvider extends FileProvider {}

    public static final class RestartReceiver extends BroadcastReceiver {
        @Override
        public void onReceive(Context context, Intent event) {
            if (!Intent.ACTION_MY_PACKAGE_REPLACED.equals(event.getAction())) {
                return;
            }
            SharedPreferences preferences = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE);
            long target = preferences.getLong("target", -1);
            long elapsed = System.currentTimeMillis() - preferences.getLong("requested_at", 0);
            preferences.edit().clear().apply();
            if (target < 0) {
                return;
            }
            File directory = new File(context.getCacheDir(), DIRECTORY);
            new File(directory, APK).delete();
            new File(directory, "result").delete();
            try {
                PackageManager manager = context.getPackageManager();
                long installed = manager.getPackageInfo(context.getPackageName(), 0).getLongVersionCode();
                if (installed == target && elapsed >= 0 && elapsed < RESTART_WINDOW_MS) {
                    Intent launch = manager.getLaunchIntentForPackage(context.getPackageName());
                    if (launch != null) {
                        // Devices may require the user to use the installer's Open button.
                        context.startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                    }
                }
            } catch (PackageManager.NameNotFoundException | RuntimeException error) {
                Log.i(TAG, "Automatic reopen was unavailable", error);
            }
        }
    }
}

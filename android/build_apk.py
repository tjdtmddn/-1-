"""Stage shared desktop sources and build an Android APK with Qt for Python."""

import argparse
from configparser import ConfigParser
import os
from runpy import run_path
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZipFile


ANDROID = Path(__file__).resolve().parent
PROJECT = ANDROID.parent
MULTIMEDIA_JAR = "PySide6/jar/Qt6AndroidMultimedia.jar"
MULTIMEDIA_ANDROID_CLASS = b"Lorg/qtproject/qt/android/multimedia/QtAudioDeviceManager;"
TLS_PLUGIN = "libplugins_tls_qopensslbackend_arm64-v8a.so"
TLS_APK_FILES = {f"lib/arm64-v8a/{name}" for name in ("libssl_3.so", "libcrypto_3.so", TLS_PLUGIN)}
CAMERA_PLUGINS = {
    "libplugins_multimedia_androidmediaplugin_arm64-v8a.so",
    "libplugins_multimedia_ffmpegmediaplugin_arm64-v8a.so",
}
CAMERA_APK_FILES = {f"lib/arm64-v8a/{name}" for name in CAMERA_PLUGINS}
APP_FILES = (
    "app.py", "admin_auth.py", "draw.py", "draw_storage.py", "mission_catalog.py",
    "mission_history.py", "missions.py", "Main.qml", "DrawAnimation.qml", "Doodle.qml",
    "MobileNavigation.qml", "app_updates.py", "app_version.py",
    "photo_verifier.py", "PhotoProof.qml", "CameraProof.qml",
    "team_controller.py", "team_missions.py", "monthly_history.py",
)


def stage_app(destination: Path) -> None:
    default_service_url = run_path(str(PROJECT / "photo_service_config.py"))["SERVICE_URL"]
    service_url = os.environ.get("DAILY_MISSION_VERIFY_URL", "").strip() or default_service_url
    if service_url:
        url = urlsplit(service_url)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.path != "/verify" or url.query or url.fragment or url.port == 0):
            raise ValueError("DAILY_MISSION_VERIFY_URL must be a public HTTPS /verify URL without credentials.")
    destination.mkdir(parents=True, exist_ok=False)
    for filename in APP_FILES:
        shutil.copy2(PROJECT / filename, destination / filename)
    shutil.copy2(ANDROID / "main.py", destination / "main.py")
    shutil.copy2(ANDROID / "mission-icon.png", destination / "mission-icon.png")
    if service_url:
        (destination / "photo_service_config.py").write_text(f"SERVICE_URL = {service_url!r}\n", encoding="utf-8")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", type=Path, metavar="DIRECTORY",
                        help="Copy the Android source set into a new directory without building.")
    parser.add_argument("--wheel-pyside", type=Path, help="Qt for Python Android wheel.")
    parser.add_argument("--wheel-shiboken", type=Path, help="Matching Shiboken Android wheel.")
    parser.add_argument("--sdk-path", type=Path, help="Android SDK directory.")
    parser.add_argument("--ndk-path", type=Path, help="Android NDK directory.")
    parser.add_argument("--release", action="store_true", help="Build a release APK for signing.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.prepare_only is not None:
        return args
    if args.output is None:
        filename = "daily-mission-android-unsigned.apk" if args.release else "daily-mission-android.apk"
        args.output = PROJECT / "dist" / filename

    if sys.platform not in {"linux", "darwin"}:
        parser.error("APK builds need a Linux or macOS host. Windows can use --prepare-only.")
    if shutil.which("pyside6-android-deploy") is None:
        parser.error("Install PySide6 in the active build environment first.")
    if shutil.which("patchelf") is None:
        parser.error("Install patchelf to package the Android TLS libraries.")
    for name in ("wheel_pyside", "wheel_shiboken"):
        wheel = getattr(args, name)
        if wheel is None or not wheel.is_file() or not wheel.name.endswith(".whl"):
            parser.error(f"--{name.replace('_', '-')} needs the path to an Android wheel.")
    for name in ("sdk_path", "ndk_path"):
        path = getattr(args, name)
        if path is not None and not path.is_dir():
            parser.error(f"--{name.replace('_', '-')} needs an existing directory.")
    if args.output.suffix.lower() != ".apk" or args.output.exists():
        parser.error("--output must name a new .apk file.")
    return args


def configure_buildozer(spec: Path, pyside_wheel: Path) -> None:
    versions = run_path(str(PROJECT / "app_version.py"))
    config = ConfigParser(interpolation=None)
    if not config.read(spec, encoding="utf-8") or not config.has_section("app"):
        raise RuntimeError("Qt did not create buildozer.spec.")
    app = config["app"]
    app["package.name"] = versions["ANDROID_PACKAGE_NAME"]
    app["package.domain"] = versions["ANDROID_PACKAGE_DOMAIN"]
    app["version"] = versions["APP_VERSION"]
    app["android.numeric_version"] = str(versions["ANDROID_VERSION_CODE"])
    app["android.release_artifact"] = "apk"
    app["icon.filename"] = "mission-icon.png"
    # Qt's Android deploy tool may omit this JAR even when Multimedia is selected.
    # The multimedia native library looks up its Java classes during startup.
    jars = [item.strip() for item in app.get("android.add_jars", "").split(",") if item.strip()]
    if not any(Path(item).name == Path(MULTIMEDIA_JAR).name for item in jars):
        with ZipFile(pyside_wheel) as wheel:
            jar = spec.with_name(Path(MULTIMEDIA_JAR).name)
            jar.write_bytes(wheel.read(MULTIMEDIA_JAR))
        jars.append(jar.name)
        app["android.add_jars"] = ", ".join(jars)
    permissions = [permission.strip() for permission in app.get("android.permissions", "").split(",")]
    permissions = [permission for permission in permissions if permission]
    for name in ("INTERNET", "CAMERA"):
        full_name = "android.permission." + name
        if name not in permissions and full_name not in permissions:
            permissions.append(full_name)
    app["android.permissions"] = ", ".join(permissions)
    hook = spec.parent.parent / "qt_android_hook.py"
    shutil.copy2(ANDROID / hook.name, hook)
    plugins = hook.parent / "qt-android-plugins"
    plugins.mkdir(exist_ok=True)
    with ZipFile(pyside_wheel) as wheel:
        prefix = ("PySide6/Qt/plugins/tls/", "PySide6/Qt/plugins/multimedia/")
        for name in wheel.namelist():
            if name.startswith(prefix) and name.endswith(".so"):
                (plugins / Path(name).name).write_bytes(wheel.read(name))
    missing = (CAMERA_PLUGINS | {TLS_PLUGIN}) - {file.name for file in plugins.iterdir() if file.is_file()}
    if missing:
        raise RuntimeError(f"The Android wheel is missing Qt plugins: {', '.join(sorted(missing))}.")
    app["p4a.hook"] = str(hook)
    with spec.open("w", encoding="utf-8") as file:
        config.write(file)


def main() -> None:
    args = parse_args()
    if args.prepare_only is not None:
        stage_app(args.prepare_only)
        print(args.prepare_only.resolve())
        return

    deploy = shutil.which("pyside6-android-deploy")
    command = [
        deploy, "--name", "DailyMission",
        "--wheel-pyside", str(args.wheel_pyside.resolve()),
        "--wheel-shiboken", str(args.wheel_shiboken.resolve()),
        "--extra-modules", "QuickControls2,Network,Multimedia", "--init", "--keep-deployment-files",
    ]
    for option, path in (("--sdk-path", args.sdk_path), ("--ndk-path", args.ndk_path)):
        if path is not None:
            command.extend((option, str(path.resolve())))

    with TemporaryDirectory(prefix="daily-mission-android-") as temporary:
        source = Path(temporary) / "src"
        stage_app(source)
        subprocess.run(command, cwd=source, check=True)
        configure_buildozer(source / "buildozer.spec", args.wheel_pyside.resolve())
        buildozer = shutil.which("buildozer")
        if buildozer is None:
            raise RuntimeError("Buildozer was not installed in the active environment.")
        mode = "release" if args.release else "debug"
        subprocess.run([buildozer, "android", mode], cwd=source, check=True)
        bundles = sorted(source.glob("*.apk"))
        if len(bundles) != 1:
            raise RuntimeError(f"Expected one {mode} APK from Qt, found {len(bundles)}.")
        with ZipFile(bundles[0]) as bundle:
            if "AndroidManifest.xml" not in bundle.namelist() or bundle.testzip() is not None:
                raise RuntimeError("The APK is incomplete.")
            if not any(MULTIMEDIA_ANDROID_CLASS in bundle.read(name)
                       for name in bundle.namelist() if name.endswith(".dex")):
                raise RuntimeError("The APK is missing the Android multimedia classes.")
            if not TLS_APK_FILES.issubset(bundle.namelist()):
                raise RuntimeError("The APK is missing the Android TLS backend or OpenSSL libraries.")
            if not CAMERA_APK_FILES.issubset(bundle.namelist()):
                raise RuntimeError("The APK is missing the Android camera backends.")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with bundles[0].open("rb") as built, args.output.open("xb") as destination:
            shutil.copyfileobj(built, destination)
        print(args.output.resolve())


if __name__ == "__main__":
    main()

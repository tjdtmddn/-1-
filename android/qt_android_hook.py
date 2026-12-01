"""Expose Qt plugins and OpenSSL in Android's native library directory."""

import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree


def register_native_camera(sources, libraries, ndk):
    camera_library = "libdaily_mission_camera.so"
    compiler = next(Path(ndk).glob("toolchains/llvm/prebuilt/*/bin/aarch64-linux-android28-clang"))
    subprocess.run([str(compiler), "-shared", "-O2", "-Wall", "-Wextra",
                    "-Wl,-z,max-page-size=16384", "-Wl,-soname," + camera_library,
                    str(sources / "mission_camera_bridge.c"), "-o", str(libraries / camera_library)], check=True)

    resources = Path("src/main/res/values/libs.xml")
    tree = ElementTree.parse(resources)
    local_libraries = tree.getroot().find("array[@name='load_local_libs']")
    if local_libraries is None:
        raise RuntimeError("The Android Qt loader has no local library array.")
    entry = f"arm64-v8a;{camera_library}"
    if not any(item.text == entry for item in local_libraries.findall("item")):
        ElementTree.SubElement(local_libraries, "item").text = entry
        tree.write(resources, encoding="utf-8", xml_declaration=True)

    java = Path("src/main/java/org/dailymission/camera")
    java.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sources / "MissionCameraActivity.java", java / "MissionCameraActivity.java")
    gradle = Path("build.gradle")
    with gradle.open("a", encoding="utf-8") as config:
        config.write('\nandroid { defaultConfig { ndk { abiFilters "arm64-v8a" } } }\n')
    android = "http://schemas.android.com/apk/res/android"
    ElementTree.register_namespace("android", android)
    manifest = Path("src/main/AndroidManifest.xml")
    tree = ElementTree.parse(manifest)
    application = tree.getroot().find("application")
    if application is None:
        raise RuntimeError("The Android manifest has no application element.")
    name_key = f"{{{android}}}name"
    activity_name = "org.dailymission.camera.MissionCameraActivity"
    if not any(activity.get(name_key) == activity_name for activity in application.findall("activity")):
        ElementTree.SubElement(application, "activity", {
            name_key: activity_name,
            f"{{{android}}}exported": "false",
            f"{{{android}}}configChanges": "orientation|screenSize|keyboardHidden",
        })
        tree.write(manifest, encoding="utf-8", xml_declaration=True)


def before_apk_assemble(toolchain):
    libraries = Path("libs/arm64-v8a")
    sources = Path(__file__).resolve().parent
    plugins = sources / "qt-android-plugins"
    for name in ("crypto", "ssl"):
        source = libraries / f"lib{name}.so"
        library = libraries / f"lib{name}_3.so"
        if not source.is_file():
            raise RuntimeError(f"The Android build did not produce {source}.")
        shutil.copy2(source, library)
        arguments = ["patchelf", "--page-size", "16384", "--set-soname", library.name]
        if name == "ssl":
            arguments += ["--replace-needed", "libcrypto.so", "libcrypto_3.so"]
        subprocess.run([*arguments, str(library)], check=True)

    for plugin in plugins.glob("*.so"):
        shutil.copy2(plugin, libraries / plugin.name)

    register_native_camera(sources, libraries, toolchain.ctx.ndk_dir)

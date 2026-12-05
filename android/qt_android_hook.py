"""Expose Qt plugins and OpenSSL in Android's native library directory."""

import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree


# Qt's Android loader invokes JNI_OnLoad in resource-array order, independently of ELF dependencies.
QT_JNI_ORDER = ("c++_shared", "Qt6Core", "Qt6Gui", "Qt6Network", "Qt6OpenGL",
                "Qt6Qml", "Qt6Quick", "Qt6QuickControls2")


def configure_qt_library_order(resources, camera_library):
    tree = ElementTree.parse(resources)
    root = tree.getroot()
    qt_libraries = root.find("array[@name='qt_libs']")
    local_libraries = root.find("array[@name='load_local_libs']")
    if qt_libraries is None or local_libraries is None:
        raise RuntimeError("The Android Qt loader is missing library arrays.")

    def module(item):
        return (item.text or "").partition(";")[2].removesuffix("_arm64-v8a")

    order = {name: index for index, name in enumerate(QT_JNI_ORDER)}
    items = qt_libraries.findall("item")
    ordered = sorted(items, key=lambda item: order.get(module(item), len(order)))
    if [module(item) for item in ordered[:2]] != ["c++_shared", "Qt6Core"]:
        raise RuntimeError("The Android Qt loader is missing its C++ runtime or Qt Core.")
    qt_libraries[:] = ordered

    # Python extension modules are imported from the Python bundle. Android's
    # package manager need not extract their non-lib-prefixed copies from lib/.
    for item in local_libraries.findall("item"):
        filename = (item.text or "").partition(";")[2]
        if filename.endswith(".abi3.so") and not filename.startswith("lib"):
            local_libraries.remove(item)

    entry = f"arm64-v8a;{camera_library}"
    if not any(item.text == entry for item in local_libraries.findall("item")):
        ElementTree.SubElement(local_libraries, "item").text = entry
    tree.write(resources, encoding="utf-8", xml_declaration=True)


def register_native_camera(sources, libraries, ndk):
    camera_library = "libdaily_mission_camera.so"
    compiler = next(Path(ndk).glob("toolchains/llvm/prebuilt/*/bin/aarch64-linux-android28-clang"))
    subprocess.run([str(compiler), "-shared", "-O2", "-Wall", "-Wextra",
                    "-Wl,-z,max-page-size=16384", "-Wl,-soname," + camera_library,
                    str(sources / "mission_camera_bridge.c"), "-o", str(libraries / camera_library)], check=True)

    configure_qt_library_order(Path("src/main/res/values/libs.xml"), camera_library)

    java = Path("src/main/java/org/dailymission/camera")
    java.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sources / "MissionCameraActivity.java", java / "MissionCameraActivity.java")
    updater_java = java.parent / "update"
    updater_java.mkdir(exist_ok=True)
    shutil.copy2(sources / "UpdateInstallerActivity.java", updater_java / "UpdateInstallerActivity.java")
    gradle = Path("build.gradle")
    with gradle.open("a", encoding="utf-8") as config:
        config.write('\nandroid { defaultConfig { ndk { abiFilters "arm64-v8a" } } }\n')
    android = "http://schemas.android.com/apk/res/android"
    ElementTree.register_namespace("android", android)
    manifest = Path("src/main/AndroidManifest.xml")
    tree = ElementTree.parse(manifest)
    root = tree.getroot()
    application = root.find("application")
    if application is None:
        raise RuntimeError("The Android manifest has no application element.")
    name_key = f"{{{android}}}name"
    exported = f"{{{android}}}exported"
    activity_name = "org.dailymission.camera.MissionCameraActivity"
    if not any(activity.get(name_key) == activity_name for activity in application.findall("activity")):
        ElementTree.SubElement(application, "activity", {
            name_key: activity_name,
            exported: "false",
            f"{{{android}}}configChanges": "orientation|screenSize|keyboardHidden",
        })
    updater = "org.dailymission.update.UpdateInstallerActivity"
    if not any(activity.get(name_key) == updater for activity in application.findall("activity")):
        ElementTree.SubElement(application, "activity", {
            name_key: updater, exported: "false",
            f"{{{android}}}configChanges": "orientation|screenSize|keyboardHidden",
        })
        receiver = ElementTree.SubElement(application, "receiver", {
            name_key: updater + "$RestartReceiver", exported: "false",
        })
        intent_filter = ElementTree.SubElement(receiver, "intent-filter")
        ElementTree.SubElement(intent_filter, "action", {name_key: "android.intent.action.MY_PACKAGE_REPLACED"})
        provider = ElementTree.SubElement(application, "provider", {
            name_key: updater + "$ApkProvider", exported: "false",
            f"{{{android}}}authorities": "${applicationId}.updates",
            f"{{{android}}}grantUriPermissions": "true",
        })
        ElementTree.SubElement(provider, "meta-data", {
            name_key: "android.support.FILE_PROVIDER_PATHS", f"{{{android}}}resource": "@xml/mission_update_paths",
        })
        queries = root.find("queries")
        if queries is None:
            queries = ElementTree.Element("queries")
            root.insert(list(root).index(application), queries)
        install_query = ElementTree.SubElement(queries, "intent")
        ElementTree.SubElement(install_query, "action", {name_key: "android.intent.action.INSTALL_PACKAGE"})
        ElementTree.SubElement(install_query, "data", {
            f"{{{android}}}scheme": "content",
            f"{{{android}}}mimeType": "application/vnd.android.package-archive",
        })

    xml = Path("src/main/res/xml")
    xml.mkdir(parents=True, exist_ok=True)
    paths = ElementTree.Element("paths")
    ElementTree.SubElement(paths, "cache-path", {"name": "updates", "path": "daily-mission-update/"})
    ElementTree.ElementTree(paths).write(xml / "mission_update_paths.xml", encoding="utf-8", xml_declaration=True)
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

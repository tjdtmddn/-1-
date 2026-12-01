"""Expose Qt plugins and OpenSSL in Android's native library directory."""

import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree


def register_camera_plugin(plugin):
    resources = Path("src/main/res/values/libs.xml")
    tree = ElementTree.parse(resources)
    local_libraries = tree.getroot().find("array[@name='load_local_libs']")
    if local_libraries is None:
        raise RuntimeError("The Android Qt loader has no local library array.")
    entry = f"arm64-v8a;{plugin.name}"
    if not any(item.text == entry for item in local_libraries.findall("item")):
        ElementTree.SubElement(local_libraries, "item").text = entry
        tree.write(resources, encoding="utf-8", xml_declaration=True)


def before_apk_assemble(_toolchain):
    libraries = Path("libs/arm64-v8a")
    plugins = Path(__file__).resolve().parent / "qt-android-plugins"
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

    # Java's loader calls JNI_OnLoad to register the camera's native callbacks.
    # Discovering this plugin later through Qt's C++ loader does not do that.
    camera_plugin = next(plugins.glob("libplugins_multimedia_ffmpegmediaplugin_*.so"))
    register_camera_plugin(camera_plugin)

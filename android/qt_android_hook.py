"""Expose Qt plugins and OpenSSL in Android's native library directory."""

import shutil
import subprocess
from pathlib import Path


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

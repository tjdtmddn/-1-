"""Build a portable Windows app and its GitHub release archive."""

import argparse
import json
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from app_version import APP_VERSION
from windows_updater import EXECUTABLE_NAME, METADATA_NAME


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this build on Windows.")
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=root / "dist" / f"windows-v{APP_VERSION}")
    destination = parser.parse_args().output.resolve()
    if destination.exists():
        raise SystemExit(f"Build directory already exists: {destination}")

    with TemporaryDirectory(prefix="daily-mission-windows-") as temporary:
        work = Path(temporary)
        name = Path(EXECUTABLE_NAME).stem
        command = [
            sys.executable, "-m", "PyInstaller", "--onedir", "--windowed",
            "--name", name, "--icon", str(root / "mission_icon.ico"),
            "--contents-directory", "runtime", "--specpath", str(work),
            "--distpath", str(work / "dist"), "--workpath", str(work / "build"),
            "--hidden-import", "PySide6.QtQuick", "--hidden-import", "PySide6.QtMultimedia",
        ]
        for resource in (*sorted(root.glob("*.qml")), *(root / name for name in
                         ("windows_update.ps1", "jsQR.js", "jsQR.license.txt"))):
            command.extend(("--add-data", f"{resource}:."))
        subprocess.run([*command, str(root / "app.py")], cwd=root, check=True)
        built = work / "dist" / name
        archive = work / "daily-mission-windows-x64.zip"
        with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=5) as release:
            release.writestr(METADATA_NAME, json.dumps({"version": APP_VERSION}))
            for file in sorted(built.rglob("*")):
                if file.is_file():
                    release.write(file, file.relative_to(built).as_posix())
        archive.rename(built / archive.name)
        copytree(built, destination)
    print(destination)


if __name__ == "__main__":
    main()

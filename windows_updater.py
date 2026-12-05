"""Prepare a verified portable Windows release for replacement after shutdown."""

import base64
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import sys
from tempfile import mkdtemp
from zipfile import ZipFile


EXECUTABLE_NAME = "하루 랜덤 미션.exe"
METADATA_NAME = "daily-mission-update.json"
STAGE_PREFIX = ".daily-mission-update-"
READY_VARIABLE = "DAILY_MISSION_UPDATE_STAGE"
MAX_UNPACKED_BYTES = 1024 * 1024 * 1024
MAX_ENTRIES = 15_000
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)),
                  *(f"LPT{n}" for n in range(1, 10))}


def prepare_windows_update(archive: Path, install_dir: Path, version: str) -> Path:
    staging = Path(mkdtemp(prefix=STAGE_PREFIX, dir=install_dir))
    payload = staging / "payload"
    payload.mkdir()
    try:
        with ZipFile(archive) as bundle:
            entries = bundle.infolist()
            if len(entries) > MAX_ENTRIES or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES:
                raise ValueError("Windows update archive exceeds the unpacking limit.")
            names = set()
            for entry in entries:
                parts = tuple(entry.filename.rstrip("/").split("/"))
                if (any(not part or part in {".", ".."} or part.endswith((".", " "))
                        or part.split(".", 1)[0].upper() in RESERVED_NAMES
                        or any(character in '<>:"\\|?*' or ord(character) < 32 for character in part)
                        for part in parts)
                        or parts[0] not in {EXECUTABLE_NAME, METADATA_NAME, "runtime"}
                        or (parts[0] != "runtime" and (len(parts) != 1 or entry.is_dir()))
                        or stat.S_ISLNK(entry.external_attr >> 16)):
                    raise ValueError("Unexpected Windows update path.")
                name = PurePosixPath(*parts).as_posix().casefold()
                if name in names:
                    raise ValueError("Duplicate Windows update path.")
                names.add(name)
                if entry.is_dir():
                    continue
                destination = payload.joinpath(*parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as stream, destination.open("xb") as output:
                    shutil.copyfileobj(stream, output)
        metadata_path = payload / METADATA_NAME
        if metadata_path.stat().st_size > 4096:
            raise ValueError("Windows update metadata is too large.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        executable = payload / EXECUTABLE_NAME
        with executable.open("rb") as program:
            is_executable = program.read(2) == b"MZ"
        if (not isinstance(metadata, dict) or metadata.get("version") != version or not is_executable
                or not (payload / "runtime/Main.qml").is_file()
                or not (payload / "runtime/PySide6/plugins/platforms/qwindows.dll").is_file()):
            raise ValueError("The Windows update does not match this version or lacks its runtime.")
        return staging
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def launch_windows_update(staging: Path, executable: Path):
    from ctypes import windll

    config = {"stage": str(staging), "executable": str(executable), "pid": os.getpid()}
    arguments = base64.b64encode(json.dumps(config).encode("utf-8")).decode("ascii")
    command = (
        "$config = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"
        + arguments + "')) | ConvertFrom-Json\n"
        + Path(__file__).with_name("windows_update.ps1").read_text(encoding="utf-8")
    )
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    runtime = getattr(sys, "_MEIPASS", None)
    environment = os.environ.copy()
    if runtime:
        root = Path(runtime)
        environment["PATH"] = os.pathsep.join(
            entry for entry in environment.get("PATH", "").split(os.pathsep)
            if entry and not Path(entry).is_relative_to(root)
        )
        windll.kernel32.SetDllDirectoryW(None)
    try:
        subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand",
             base64.b64encode(command.encode("utf-16-le")).decode("ascii")],
            cwd=staging.parent, env=environment, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    finally:
        if runtime:
            windll.kernel32.SetDllDirectoryW(str(runtime))


def signal_windows_update_ready():
    stage = os.environ.pop(READY_VARIABLE, "")
    if stage:
        try:
            directory = Path(stage).resolve()
            if directory.parent == Path(sys.executable).resolve().parent and directory.name.startswith(STAGE_PREFIX):
                (directory / "ready").touch(exist_ok=False)
        except OSError:
            pass

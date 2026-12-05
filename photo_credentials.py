"""Store photo credentials per endpoint, using Windows' user-bound DPAPI."""

import base64
import ctypes
from ctypes import wintypes
from hashlib import sha256
import os
from pathlib import Path
import sys

from PySide6.QtCore import QSettings


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data, *, decrypt=False):
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    incoming = _DataBlob(len(data), source)
    outgoing = _DataBlob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    transform = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    transform.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    transform.restype = wintypes.BOOL
    if not transform(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(outgoing.data, outgoing.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(outgoing.data)


class PhotoCredentials:
    def __init__(self, settings, endpoint):
        self.settings = self._android_settings() if sys.platform == "android" else settings
        digest = sha256(endpoint.encode("utf-8")).hexdigest()
        self.prefix = f"photo/registration/{digest}/"

    @staticmethod
    def _android_settings():
        try:
            bridge = ctypes.CDLL("libdaily_mission_camera.so")
            no_backup_dir = bridge.daily_mission_no_backup_dir
            no_backup_dir.argtypes = [ctypes.POINTER(ctypes.c_char), ctypes.c_size_t]
            no_backup_dir.restype = ctypes.c_int
            path = ctypes.create_string_buffer(4096)
            if no_backup_dir(path, len(path)):
                location = Path(os.fsdecode(path.value)) / "photo-enrollment.ini"
                return QSettings(str(location), QSettings.Format.IniFormat)
        except (OSError, AttributeError):
            pass
        return None

    def read(self, name):
        if self.settings is None:
            return ""
        value = self.settings.value(self.prefix + name, "", type=str)
        try:
            if value and sys.platform == "win32":
                return _dpapi(base64.b64decode(value, validate=True), decrypt=True).decode("ascii")
        except (OSError, ValueError):
            return ""
        return value

    def write(self, name, value):
        if self.settings is None:
            raise OSError("Photo credential storage is unavailable.")
        key = self.prefix + name
        if value:
            if sys.platform == "win32":
                value = base64.b64encode(_dpapi(value.encode("ascii"))).decode("ascii")
            self.settings.setValue(key, value)
        else:
            self.settings.remove(key)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            raise OSError("Photo credential storage is unavailable.")

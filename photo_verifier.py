import logging
import os
import sys
from pathlib import Path
from time import monotonic

from PySide6.QtCore import (
    QBuffer, QByteArray, QCameraPermission, QFile, QIODevice, QObject, Property, QStandardPaths, QTemporaryDir,
    QThreadPool, QTimer, Qt, Signal, Slot,
)
from PySide6.QtGui import QGuiApplication, QImage, QImageReader, QPainter


MAX_IMAGE = 2 * 1024 * 1024
MAX_UPLOAD = 20 * 1024 * 1024
LOGGER = logging.getLogger(__name__)


def image_as_jpeg(path: str) -> bytes:
    file = QFile(path)
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise ValueError("Cannot read the photo.")
    try:
        if file.size() > MAX_UPLOAD:
            raise ValueError("The photo exceeds 20 MiB.")
        raw = file.read(MAX_UPLOAD + 1)
    finally:
        file.close()
    if raw.isEmpty() or raw.size() > MAX_UPLOAD:
        raise ValueError("The photo is empty or exceeds 20 MiB.")

    original = QBuffer(raw)
    if not original.open(QIODevice.OpenModeFlag.ReadOnly):
        raise ValueError("The photo buffer could not be opened.")
    try:
        reader = QImageReader(original)
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid() or size.width() * size.height() > 32_000_000:
            raise ValueError("Invalid or excessive image dimensions.")
        if max(size.width(), size.height()) > 1600:
            reader.setScaledSize(size.scaled(1600, 1600, Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
    finally:
        original.close()
    if image.isNull():
        raise ValueError("Invalid image.")
    # Re-encoding a fresh JPEG strips source metadata and normalizes the format.
    normalized = QImage(image.size(), QImage.Format.Format_RGB32)
    normalized.fill(Qt.GlobalColor.white)
    with QPainter(normalized) as painter:
        painter.drawImage(0, 0, image)
    encoded = QByteArray()
    buffer = QBuffer(encoded)
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise ValueError("The JPEG buffer could not be opened.")
    try:
        saved = normalized.save(buffer, "JPEG", 86)
    finally:
        buffer.close()
    if not saved or encoded.size() > MAX_IMAGE:
        raise ValueError("The JPEG could not be prepared.")
    return bytes(encoded)


class PhotoVerifier(QObject):
    changed = Signal()
    finished = Signal(object, bytes)
    cameraReady = Signal()
    cameraDenied = Signal()
    cameraCaptured = Signal(str)
    cameraFailed = Signal(str)
    _prepared = Signal(object, bytes)
    _decoded_invite = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy = False
        self._prepared.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        self._camera_files = QTemporaryDir()
        self._native_camera_timer = QTimer(self, interval=200)
        self._native_camera_timer.timeout.connect(self._check_native_camera)
        self._native_camera_deadline = 0

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Slot()
    def requestCamera(self):
        if sys.platform == "android":
            self._open_native_camera()
            return
        application = QGuiApplication.instance()
        permission = QCameraPermission()
        status = application.checkPermission(permission)
        if status == Qt.PermissionStatus.Granted:
            self.cameraReady.emit()
        elif status == Qt.PermissionStatus.Undetermined:
            application.requestPermission(permission, self, self._camera_permission_received)
        else:
            self.cameraDenied.emit()

    def _camera_permission_received(self, answer):
        if answer.status() == Qt.PermissionStatus.Granted:
            self.cameraReady.emit()
        else:
            self.cameraDenied.emit()

    def _open_native_camera(self):
        if self._native_camera_timer.isActive():
            return
        try:
            from ctypes import CDLL, c_char_p, c_int

            cache_location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
            if not cache_location:
                raise OSError("Android cache directory is unavailable.")
            cache = Path(cache_location)
            cache.mkdir(parents=True, exist_ok=True)
            self._camera_files = QTemporaryDir(str(cache / "mission-camera-XXXXXX"))
            if not self._camera_files.isValid():
                raise OSError("Capture directory is unavailable.")

            bridge = CDLL("libdaily_mission_camera.so")
            open_camera = bridge.daily_mission_open_camera
            open_camera.argtypes = [c_char_p]
            open_camera.restype = c_int
            if open_camera(os.fsencode(self._camera_files.path())) != 1:
                raise OSError("Android camera screen could not be launched.")
        except (OSError, AttributeError, ImportError):
            self.cameraFailed.emit("카메라 화면을 열 수 없어요. 다시 시도해 주세요.")
            return
        self._native_camera_deadline = monotonic() + 300
        self._native_camera_timer.start()

    def _check_native_camera(self):
        result = Path(self._camera_files.filePath("result"))
        try:
            status = result.read_text(encoding="ascii")
        except FileNotFoundError:
            if monotonic() < self._native_camera_deadline:
                return
            status = "error"
        except (OSError, UnicodeError):
            status = "error"
        self._native_camera_timer.stop()
        if status == "saved" and Path(self.capturePath()).is_file():
            self.cameraCaptured.emit(self.capturePath())
        elif status == "denied":
            self.cameraDenied.emit()
        else:
            self.discardCapture(self.capturePath())
            message = {
                "cancelled": "촬영을 취소했어요.",
                "unavailable": "사용할 수 있는 카메라가 없어요.",
                "unreadable": "촬영한 사진을 처리할 수 없어요. 다시 찍어 주세요.",
            }.get(status, "사진을 찍을 수 없어요. 다시 시도해 주세요.")
            self.cameraFailed.emit(message)

    @Slot(result=str)
    def capturePath(self):
        if not self._camera_files.isValid():
            return ""
        return self._camera_files.filePath("mission.jpg")

    @Slot(str)
    def discardCapture(self, path):
        expected = self.capturePath()
        if path and expected and Path(path).resolve() == Path(expected).resolve():
            try:
                Path(expected).unlink(missing_ok=True)
            except OSError:
                pass

    def prepare(self, draw, path, *, captured=True):
        if self._busy:
            return
        self._busy = True
        self.changed.emit()

        def read():
            data = b""
            try:
                if captured and sys.platform == "android":
                    # CameraX already oriented and re-encoded this private file.
                    with open(path, "rb") as photo:
                        data = photo.read(MAX_IMAGE + 1)
                    if len(data) > MAX_IMAGE or not (data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")):
                        raise ValueError("Invalid prepared Android JPEG.")
                else:
                    data = image_as_jpeg(path)
            except (OSError, ValueError, RuntimeError):
                data = b""
                LOGGER.warning("Unable to prepare the mission photo", exc_info=True)
            finally:
                if captured:
                    self.discardCapture(path)
                self._prepared.emit(draw, data)

        QThreadPool.globalInstance().start(read)

    def _finish(self, draw, data):
        self._busy = False
        self.changed.emit()
        self.finished.emit(draw, data)

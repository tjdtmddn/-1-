import base64
import json
import logging
import os
import sys
from pathlib import Path
from time import monotonic

from PySide6.QtCore import (
    QBuffer, QByteArray, QCameraPermission, QFile, QIODevice, QObject, Property, QStandardPaths, QTemporaryDir,
    QThreadPool, QTimer, Qt, QUrl, Signal, Slot,
)
from PySide6.QtGui import QGuiApplication, QImage, QImageReader, QPainter
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from photo_credentials import PhotoCredentials
from photo_qr_reader import read_invite
from photo_registration import INVITE_PREFIX, REGISTER_PATH, fingerprint, new_device_token, valid_device_token

try:
    from photo_service_config import SERVICE_URL
except ModuleNotFoundError:
    SERVICE_URL = ""


MAX_IMAGE = 2 * 1024 * 1024
MAX_UPLOAD = 20 * 1024 * 1024
MAX_RESPONSE = 16384
RENDER_REQUEST_TIMEOUT_MS = 120_000
REQUEST_TIMEOUT_MS = 32_000
LOGGER = logging.getLogger(__name__)


def endpoint_is_allowed(url: QUrl) -> bool:
    return (
        url.isValid() and bool(url.host()) and not url.userInfo()
        and not url.hasQuery() and not url.hasFragment() and url.path() == "/verify"
        and (url.scheme() == "https" or
             (url.scheme() == "http" and url.host() in {"localhost", "127.0.0.1", "::1"}))
    )


def valid_token(token):
    return bool(token) and len(token) <= 512 and token.isascii() and token.isprintable()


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
    finished = Signal(object, str, str)
    cameraReady = Signal()
    cameraDenied = Signal()
    cameraCaptured = Signal(str)
    registrationCameraCaptured = Signal(str)
    cameraFailed = Signal(str)
    _prepared = Signal(object, bytes)
    _decoded_invite = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        managed_url = os.environ.get("DAILY_MISSION_VERIFY_URL", "").strip() or SERVICE_URL
        url = QUrl(managed_url or settings.value("photo/endpoint", "", type=str))
        self._endpoint = url.toString() if endpoint_is_allowed(url) else ""
        token = os.environ.get("DAILY_MISSION_VERIFY_TOKEN", "").strip()
        self._credentials = PhotoCredentials(settings, url.toString(QUrl.ComponentFormattingOption.FullyEncoded))
        managed_token = token if managed_url and self._endpoint and valid_token(token) else ""
        registered_token = self._credentials.read("token")
        self._token = managed_token or (registered_token if valid_device_token(registered_token) else "")
        self._registration_busy = False
        self._registration_message = ""
        self._busy = False
        self._request = None
        self._network = QNetworkAccessManager(self)
        self._deadline = QTimer(self, singleShot=True)
        self._deadline.timeout.connect(self._abort)
        self._prepared.connect(self._send, Qt.ConnectionType.QueuedConnection)
        self._decoded_invite.connect(self._register_invite, Qt.ConnectionType.QueuedConnection)
        self._camera_files = QTemporaryDir()
        self._native_camera_timer = QTimer(self, interval=200)
        self._native_camera_timer.timeout.connect(self._check_native_camera)
        self._native_camera_deadline = 0
        self._native_camera_registration = False

    @Property(bool, notify=changed)
    def available(self):
        return bool(self._endpoint)

    @Property(bool, notify=changed)
    def configured(self):
        return self.available and bool(self._token)

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(bool, notify=changed)
    def registrationBusy(self):
        return self._registration_busy

    @Property(str, notify=changed)
    def registrationMessage(self):
        return self._registration_message

    @Slot(str)
    def registerQrCapture(self, path):
        expected = self.capturePath()
        if path and expected and Path(path).resolve() == Path(expected).resolve():
            self._read_registration_qr(expected, captured=True)

    @Slot(QUrl)
    def registerQrFile(self, url):
        if sys.platform != "android" and url.isLocalFile():
            self._read_registration_qr(url.toLocalFile(), captured=False)

    def _read_registration_qr(self, path, *, captured):
        if self._registration_busy or self.configured or not self.available:
            if captured:
                self.discardCapture(path)
            return
        self._registration_busy = True
        self._registration_message = "QR을 확인하고 있어요."
        self.changed.emit()

        def read():
            invite = ""
            try:
                invite = read_invite(path)
            except (OSError, ValueError, RuntimeError):
                pass
            finally:
                if captured:
                    self.discardCapture(path)
                self._decoded_invite.emit(invite)

        QThreadPool.globalInstance().start(read)

    def _register_invite(self, invite):
        if not invite:
            self._finish_registration("등록 QR을 읽을 수 없어요. QR 전체가 잘 보이게 다시 찍어 주세요.")
            return
        digest = fingerprint(invite)
        saved_digest, _, token = self._credentials.read("pending").partition(":")
        try:
            if saved_digest != digest or not valid_device_token(token):
                token = new_device_token()
                # Retrying the same QR after a lost response must reuse the same credential.
                self._credentials.write("pending", digest + ":" + token)
        except OSError:
            self._finish_registration("이 기기에 등록 정보를 저장할 수 없어요.")
            return

        url = QUrl(self._endpoint)
        url.setPath(REGISTER_PATH)
        request = QNetworkRequest(url)
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(RENDER_REQUEST_TIMEOUT_MS if url.host().endswith(".onrender.com")
                                   else REQUEST_TIMEOUT_MS)
        request.setRawHeader(b"Cache-Control", b"no-store")
        payload = json.dumps({"qr": INVITE_PREFIX + invite, "deviceToken": token}).encode("ascii")
        reply = self._network.post(request, QByteArray(payload))
        reply.setReadBufferSize(MAX_RESPONSE + 1)
        reply.readyRead.connect(lambda: reply.abort() if reply.bytesAvailable() > MAX_RESPONSE else None)
        self._registration_message = "서버에 이 기기를 등록하고 있어요."
        self.changed.emit()
        reply.finished.connect(lambda: self._read_registration_reply(reply, token))

    def _read_registration_reply(self, reply, token):
        try:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status == 204 and reply.error() == QNetworkReply.NetworkError.NoError:
                try:
                    self._credentials.write("token", token)
                except OSError:
                    self._finish_registration("등록 정보를 저장할 수 없어요. 같은 QR로 다시 시도해 주세요.")
                    return
                self._token = token
                try:
                    self._credentials.write("pending", "")
                except OSError:
                    pass
                self._finish_registration("등록했어요. 이제 미션 화면에서 사진 인증을 할 수 있어요.")
            elif status in (401, 409):
                self._finish_registration("사용할 수 없는 QR이에요. 팀 관리자에게 새 QR을 받아 주세요.")
            elif status in (404, 503):
                self._finish_registration("서버의 QR 등록을 사용할 수 없어요. 나중에 다시 시도해 주세요.")
            else:
                self._finish_registration("서버에 연결할 수 없어요. 같은 QR로 다시 시도해 주세요.")
        finally:
            reply.deleteLater()

    def _finish_registration(self, message):
        self._registration_busy = False
        self._registration_message = message
        self.changed.emit()

    @Slot()
    def requestCamera(self):
        self._request_camera(registration=False)

    @Slot()
    def requestRegistrationCamera(self):
        self._request_camera(registration=True)

    def _request_camera(self, *, registration):
        if sys.platform == "android":
            self._open_native_camera(registration=registration)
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

    def _open_native_camera(self, *, registration):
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
            open_camera.argtypes = [c_char_p, c_int]
            open_camera.restype = c_int
            if open_camera(os.fsencode(self._camera_files.path()), registration) != 1:
                raise OSError("Android camera screen could not be launched.")
        except (OSError, AttributeError, ImportError):
            self.cameraFailed.emit("카메라 화면을 열 수 없어요. 다시 시도해 주세요.")
            return
        self._native_camera_registration = registration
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
            signal = self.registrationCameraCaptured if self._native_camera_registration else self.cameraCaptured
            signal.emit(self.capturePath())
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

    def propose(self, draw, path, *, captured=True):
        if self._busy:
            return
        url = QUrl(self._endpoint)
        if not self.configured or not endpoint_is_allowed(url):
            if captured:
                self.discardCapture(path)
            self.finished.emit(draw, "error", "사진 인증 서비스 연결을 확인해 주세요.")
            return

        access_token = self._token
        self._busy = True
        self.changed.emit()

        def prepare():
            data = b""
            try:
                if sys.platform == "android":
                    # The in-app camera has already oriented and re-encoded this private file.
                    with open(path, "rb") as photo:
                        data = photo.read(MAX_IMAGE + 1)
                    if len(data) > MAX_IMAGE or not (data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")):
                        raise ValueError("Invalid prepared Android JPEG.")
                else:
                    data = image_as_jpeg(path)
            except (OSError, ValueError, RuntimeError):
                data = b""
                LOGGER.warning("Unable to prepare the captured mission photo", exc_info=True)
            finally:
                if captured:
                    self.discardCapture(path)
                self._prepared.emit((draw, url, access_token), data)

        QThreadPool.globalInstance().start(prepare)

    def _send(self, job, data):
        draw, url, token = job
        if not data:
            self._finish(draw, "error", "촬영한 사진을 읽을 수 없어요. 다시 찍어 주세요.")
            return
        request = QNetworkRequest(url)
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        if token:
            request.setRawHeader(b"Authorization", ("Bearer " + token).encode("ascii"))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        # Render's free service can take about a minute to wake after inactivity.
        timeout = RENDER_REQUEST_TIMEOUT_MS if url.host().endswith(".onrender.com") else REQUEST_TIMEOUT_MS
        request.setTransferTimeout(timeout)
        payload = json.dumps({"mission": draw.mission.content, "image": base64.b64encode(data).decode()}).encode()
        reply = self._network.post(request, QByteArray(payload))
        self._request = reply
        reply.setReadBufferSize(MAX_RESPONSE + 1)
        reply.readyRead.connect(lambda: reply.abort() if reply.bytesAvailable() > MAX_RESPONSE else None)
        reply.finished.connect(lambda: self._read_reply(draw, reply))
        self._deadline.start(timeout + 3000)

    def _abort(self):
        if self._request is not None:
            self._request.abort()

    def _read_reply(self, draw, reply):
        self._deadline.stop()
        self._request = None
        verdict, reason = "error", "사진 인증에 실패했어요. 연결을 확인하고 다시 시도해 주세요."
        try:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status == 401:
                self._token = ""
                try:
                    self._credentials.write("token", "")
                except OSError:
                    LOGGER.warning("Unable to remove a rejected photo credential")
                reason = "사진 인증 등록이 해제되었어요. 설정에서 새 QR을 등록해 주세요."
                self._registration_message = reason
            elif status == 429:
                reason = "오늘 사용할 수 있는 AI 사진 인증 횟수를 다 썼어요. 나중에 다시 시도해 주세요."
            elif reply.error() == QNetworkReply.NetworkError.NoError and status == 200:
                data = bytes(reply.read(MAX_RESPONSE + 1))
                if len(data) > MAX_RESPONSE:
                    raise ValueError("Response too large.")
                result = json.loads(data)
                if (isinstance(result, dict) and result.get("verdict") in ("completed", "uncertain", "not_completed")
                        and isinstance(result.get("reason"), str)):
                    verdict, reason = result["verdict"], result["reason"][:240]
        except (UnicodeError, ValueError, TypeError):
            pass
        finally:
            reply.deleteLater()
        self._finish(draw, verdict, reason)

    def _finish(self, draw, verdict, reason):
        self._busy = False
        self.changed.emit()
        self.finished.emit(draw, verdict, reason)

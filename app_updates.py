import hashlib
import json
import logging
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication, QIODevice, QObject, Property, QSaveFile, QStandardPaths, QThreadPool,
    QTimer, QUrl, Signal, Slot,
)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app_version import APP_VERSION


REPOSITORY = "tjdtmddn/-1-"
RELEASES_URL = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=30"
APK_NAME = "daily-mission-android.apk"
WINDOWS_ARCHIVE = "daily-mission-windows-x64.zip"
UPDATE_DIRECTORY = "daily-mission-update"
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
DIGEST = re.compile(r"sha256:([0-9a-fA-F]{64})")
MAX_RESPONSE_SIZE = 1024 * 1024
MAX_APK_SIZE = 512 * 1024 * 1024
DOWNLOAD_CHUNK = 256 * 1024
MAX_DOWNLOAD_REDIRECTS = 5
DOWNLOAD_REDIRECT_CODES = {301, 302, 303, 307, 308}
ASSET_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppRelease:
    version: str
    url: str
    size: int
    sha256: str


def allowed_download_url(url: QUrl) -> bool:
    return (url.isValid() and url.scheme() == "https" and url.host() in ASSET_HOSTS
            and url.port(443) == 443 and not url.userInfo() and not url.hasFragment())


def latest_release(releases: list, tag_prefix: str, asset_name: str) -> AppRelease | None:
    best = None
    best_key = (-1, -1, -1, False)
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            continue
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not tag.startswith(("v", tag_prefix)):
            continue
        shared = tag.startswith("v")
        version = tag.removeprefix("v" if shared else tag_prefix)
        match = VERSION.fullmatch(version)
        assets = release.get("assets")
        if match is None or not isinstance(assets, list):
            continue

        key = (*map(int, match.groups()), shared)
        url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{asset_name}"
        if key <= best_key:
            continue
        for asset in assets:
            if (not isinstance(asset, dict) or asset.get("name") != asset_name
                    or asset.get("state") != "uploaded" or asset.get("browser_download_url") != url):
                continue
            size, digest = asset.get("size"), asset.get("digest")
            match_digest = DIGEST.fullmatch(digest) if isinstance(digest, str) else None
            if type(size) is int and 0 < size <= MAX_APK_SIZE and match_digest:
                best = AppRelease(version, url, size, match_digest[1].lower())
                best_key = key
                break
    return best


def open_android_installer(directory, version):
    from ctypes import CDLL, c_char_p, c_int

    bridge = CDLL("libdaily_mission_camera.so")
    launch = bridge.daily_mission_install_update
    launch.argtypes = [c_char_p, c_char_p]
    launch.restype = c_int
    return launch(os.fsencode(directory), version.encode("ascii")) == 1


class AppUpdater(QObject):
    changed = Signal()
    updateAvailable = Signal()
    _windows_prepared = Signal(object)

    def __init__(self, android: bool, parent=None):
        super().__init__(parent)
        self._android = android
        self._enabled = android or (sys.platform == "win32" and getattr(sys, "frozen", False))
        self._asset_name = APK_NAME if android else WINDOWS_ARCHIVE
        self._tag_prefix = "android-v" if android else "windows-v"
        self._state = "idle"
        self._release = None
        self._request = None
        self._ready_release = None
        self._directory = None
        self._progress = 0
        self._download_file = None
        self._network = QNetworkAccessManager(self)
        self._deadline = QTimer(self, singleShot=True, interval=12000)
        self._deadline.timeout.connect(self._abort)
        self._installer_timer = QTimer(self, interval=500)
        self._installer_timer.timeout.connect(self._check_installer)
        self._installer_timeout = QTimer(self, singleShot=True, interval=300_000)
        self._installer_timeout.timeout.connect(lambda: self._installer_result("error"))
        self._windows_prepared.connect(self._restart_windows)

    @Property(bool, constant=True)
    def enabled(self):
        return self._enabled

    @Property(str, constant=True)
    def currentVersion(self):
        return APP_VERSION

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def availableVersion(self):
        return self._release.version if self._release else ""

    @Property(int, notify=changed)
    def progress(self):
        return self._progress

    @Property(bool, notify=changed)
    def busy(self):
        return self._state in {"checking", "downloading", "preparing", "installing"}

    @Property(str, notify=changed)
    def message(self):
        return {
            "checking": "업데이트를 확인하고 있어요.",
            "current": "최신 버전입니다.",
            "available": self.availableVersion + " 버전이 나왔어요.",
            "unpublished": "아직 설치할 수 있는 업데이트가 없어요.",
            "error": "업데이트를 확인하지 못했어요. 연결을 확인한 뒤 다시 시도해 주세요.",
            "downloading": f"업데이트를 다운로드하고 있어요. {self._progress}%",
            "download_error": "업데이트 파일을 받거나 확인하지 못했어요. 다시 시도해 주세요.",
            "preparing": "업데이트 적용을 준비하고 있어요.",
            "installing": ("안드로이드 화면에서 설치를 진행해 주세요." if self._android
                           else "업데이트 적용을 위해 앱을 다시 열어요."),
            "ready": "설치 화면을 다시 열 수 있어요.",
            "permission": "이 앱의 설치를 허용한 뒤 다시 시도해 주세요.",
            "install_error": "설치 화면을 열지 못했어요. 다시 시도해 주세요.",
            "incompatible": "현재 앱에 설치할 수 있는 업데이트 파일이 아니에요.",
        }.get(self._state, "")

    def _set_state(self, state):
        self._state = state
        self.changed.emit()

    @Slot()
    def check(self):
        if not self._enabled or self.busy:
            return
        persisted_release = self._release
        self._set_state("checking")

        request = QNetworkRequest(QUrl(RELEASES_URL))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"DailyMission")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(10000)
        reply = self._network.get(request)
        self._request = reply
        reply.setReadBufferSize(MAX_RESPONSE_SIZE + 1)

        def abort_if_large():
            if reply.bytesAvailable() > MAX_RESPONSE_SIZE:
                reply.abort()

        reply.readyRead.connect(abort_if_large)
        reply.finished.connect(lambda: self._finished(reply, persisted_release))
        self._deadline.start()

    def _abort(self):
        if self._request is not None:
            self._request.abort()

    def _finished(self, reply, persisted_release):
        self._request = None
        self._deadline.stop()
        try:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if reply.error() != QNetworkReply.NetworkError.NoError or status != 200:
                raise ValueError("Release request failed.")
            body = bytes(reply.read(MAX_RESPONSE_SIZE + 1))
            if len(body) > MAX_RESPONSE_SIZE:
                raise ValueError("Release response too large.")
            payload = json.loads(body)
            if not isinstance(payload, list):
                raise ValueError("Unexpected release response.")
            latest = latest_release(payload, self._tag_prefix, self._asset_name)
        except (UnicodeError, ValueError):
            self._set_state("error")
            return
        finally:
            reply.deleteLater()

        local_version = tuple(map(int, APP_VERSION.split(".")))
        is_new = latest is not None and tuple(map(int, latest.version.split("."))) > local_version
        self._release = latest if is_new else None
        self._set_state("available" if is_new else ("current" if latest else "unpublished"))
        if is_new and latest != persisted_release:
            self.updateAvailable.emit()

    @Slot()
    def update(self):
        if not self._enabled or self._release is None or self.busy:
            return
        release = self._release
        if (self._ready_release == release and self._directory is not None
                and (self._directory / self._asset_name).is_file()):
            self._apply_update(release)
            return

        try:
            cache = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
            if not cache:
                raise OSError("Missing app cache.")
            self._directory = Path(cache) / UPDATE_DIRECTORY
            self._directory.mkdir(parents=True, exist_ok=True)
            target = QSaveFile(str(self._directory / self._asset_name))
            if not target.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError("Could not open update cache file.")
        except OSError:
            self._set_state("download_error")
            return

        self._ready_release = None
        self._download_file = target
        self._download_hash = hashlib.sha256()
        self._download_bytes = 0
        self._download_failed = False
        self._progress = 0
        self._set_state("downloading")
        self._deadline.start(600_000)
        self._request_download(QUrl(release.url), release, redirects=0)

    def _request_download(self, url, release, *, redirects):
        request = QNetworkRequest(url)
        request.setRawHeader(b"User-Agent", b"DailyMission")
        request.setRawHeader(b"Accept-Encoding", b"identity")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(30000)
        reply = self._network.get(request)
        self._request = reply
        reply.setReadBufferSize(DOWNLOAD_CHUNK)
        reply.readyRead.connect(lambda: self._read_download(reply, release))
        reply.finished.connect(lambda: self._finish_download(reply, release, redirects))

    def _read_download(self, reply, release):
        if reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 200:
            reply.readAll()
            return
        while reply.bytesAvailable():
            chunk = bytes(reply.read(DOWNLOAD_CHUNK))
            if (not chunk or self._download_bytes + len(chunk) > release.size
                    or self._download_file.write(chunk) != len(chunk)):
                self._download_failed = True
                if reply.isRunning():
                    reply.abort()
                return
            self._download_hash.update(chunk)
            self._download_bytes += len(chunk)
        progress = self._download_bytes * 100 // release.size
        if progress != self._progress:
            self._progress = progress
            self.changed.emit()

    def _finish_download(self, reply, release, redirects):
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        no_error = reply.error() == QNetworkReply.NetworkError.NoError
        if no_error and status in DOWNLOAD_REDIRECT_CODES and redirects < MAX_DOWNLOAD_REDIRECTS:
            location = reply.attribute(QNetworkRequest.Attribute.RedirectionTargetAttribute)
            if isinstance(location, QUrl) and not location.isEmpty():
                destination = reply.url().resolved(location)
                if allowed_download_url(destination):
                    reply.deleteLater()
                    self._request_download(destination, release, redirects=redirects + 1)
                    return

        self._deadline.stop()
        self._request = None
        if no_error and status == 200 and not self._download_failed:
            self._read_download(reply, release)
        target = self._download_file
        self._download_file = None
        success = (not self._download_failed and no_error and status == 200
                   and self._download_bytes == release.size
                   and self._download_hash.hexdigest() == release.sha256
                   and target.commit())
        reply.deleteLater()
        if not success:
            target.cancelWriting()
            self._set_state("download_error")
            return
        self._ready_release = release
        self._apply_update(release)

    def _apply_update(self, release):
        if self._android:
            self._install(release)
            return
        from windows_updater import prepare_windows_update

        archive = self._directory / self._asset_name
        root = Path(sys.executable).resolve().parent
        self._set_state("preparing")

        def prepare():
            staging = None
            try:
                staging = prepare_windows_update(archive, root, release.version)
                archive.unlink(missing_ok=True)
            except Exception:
                LOGGER.exception("Unable to prepare Windows update")
            self._windows_prepared.emit(staging)

        QThreadPool.globalInstance().start(prepare)

    @Slot(object)
    def _restart_windows(self, staging):
        from windows_updater import launch_windows_update

        if staging is None:
            self._set_state("install_error")
            return
        try:
            executable = Path(sys.executable).resolve()
            launch_windows_update(staging, executable)
        except (KeyError, OSError, ValueError):
            LOGGER.exception("Unable to launch Windows update")
            shutil.rmtree(staging, ignore_errors=True)
            self._set_state("install_error")
            return
        self._set_state("installing")
        QCoreApplication.quit()

    def _install(self, release):
        try:
            (self._directory / "result").unlink(missing_ok=True)
            if not open_android_installer(self._directory, release.version):
                raise OSError("Native installer unavailable.")
        except (OSError, AttributeError, ImportError):
            self._set_state("install_error")
            return
        self._set_state("installing")
        self._installer_timer.start()
        self._installer_timeout.start()

    def _check_installer(self):
        try:
            status = (self._directory / "result").read_text(encoding="ascii")
        except FileNotFoundError:
            return
        except (OSError, UnicodeError):
            status = "error"
        self._installer_result(status)

    def _installer_result(self, status):
        self._installer_timer.stop()
        self._installer_timeout.stop()
        if status == "incompatible":
            self._ready_release = None
        self._set_state({"opened": "ready", "permission": "permission",
                         "incompatible": "incompatible"}.get(status, "install_error"))

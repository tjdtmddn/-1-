import json
import re
from dataclasses import dataclass

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app_version import APP_VERSION


REPOSITORY = "tjdtmddn/-1-"
RELEASES_URL = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=30"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"
APK_NAME = "daily-mission-android.apk"
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
MAX_RESPONSE_SIZE = 1024 * 1024


@dataclass(frozen=True)
class AndroidRelease:
    version: str
    url: str


def android_release(releases: list) -> AndroidRelease | None:
    best = None
    best_version = (-1, -1, -1)
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            continue
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not tag.startswith("android-v"):
            continue

        version = tag.removeprefix("android-v")
        match = VERSION.fullmatch(version)
        assets = release.get("assets")
        if match is None or not isinstance(assets, list):
            continue

        number = tuple(map(int, match.groups()))
        url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{APK_NAME}"
        if number > best_version and any(
            isinstance(asset, dict)
            and asset.get("name") == APK_NAME
            and asset.get("state") == "uploaded"
            and asset.get("browser_download_url") == url
            for asset in assets
        ):
            best = AndroidRelease(version, url)
            best_version = number
    return best


class AndroidUpdater(QObject):
    changed = Signal()
    updateAvailable = Signal()
    downloadFailed = Signal()

    def __init__(self, enabled: bool, parent=None):
        super().__init__(parent)
        self._enabled = enabled
        self._state = "idle"
        self._release = None
        self._request = None
        self._network = QNetworkAccessManager(self)
        self._deadline = QTimer(self, singleShot=True, interval=12000)
        self._deadline.timeout.connect(self._abort)

    @Property(str, constant=True)
    def currentVersion(self):
        return APP_VERSION

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def availableVersion(self):
        return self._release.version if self._release else ""

    @Slot()
    def check(self):
        if not self._enabled or self._request is not None:
            return
        persisted_release = self._release
        self._state = "checking"
        self.changed.emit()

        request = QNetworkRequest(QUrl(RELEASES_URL))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"DailyMission-Android")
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
            payload = json.loads(bytes(reply.read(MAX_RESPONSE_SIZE + 1)))
            if not isinstance(payload, list):
                raise ValueError("Unexpected release response.")
            latest = android_release(payload)
        except (UnicodeError, ValueError):
            self._state = "error"
            self.changed.emit()
            return
        finally:
            reply.deleteLater()

        local_version = tuple(map(int, APP_VERSION.split(".")))
        is_new = latest is not None and tuple(map(int, latest.version.split("."))) > local_version
        self._release = latest if is_new else None
        self._state = "available" if is_new else ("current" if latest else "unpublished")
        self.changed.emit()
        if is_new and latest != persisted_release:
            self.updateAvailable.emit()

    @Slot()
    def openDownload(self):
        if self._enabled and self._release is not None:
            if not QDesktopServices.openUrl(QUrl(self._release.url)):
                self.downloadFailed.emit()

    @Slot()
    def openReleases(self):
        if self._enabled and not QDesktopServices.openUrl(QUrl(RELEASES_PAGE)):
            self.downloadFailed.emit()

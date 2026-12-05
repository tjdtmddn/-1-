"""Opt-in history and title synchronization for the approved Daily Mission service."""

import json
import os
import sqlite3

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest

from draw_storage import DEFAULT_DB_PATH, apply_history_sync, prepare_history_sync
from mission_catalog import apply_catalog_sync, prepare_catalog_sync
from sync_protocol import (
    MAX_SYNC_BYTES, MAX_TEAM_RESPONSE, SYNC_PATH, TEAM_PATH, code_fingerprint, encode, parse_catalog, parse_snapshot, parse_title_state,
    valid_code,
)
from title_system import apply_title_sync, prepare_title_sync


SYNC_SERVICE_URL = "https://daily-mission-verify.onrender.com/sync/v1"


def sync_endpoint():
    url = QUrl(os.environ.get("DAILY_MISSION_SYNC_URL", "").strip() or SYNC_SERVICE_URL)
    if (
        url.isValid() and (url.toString() == SYNC_SERVICE_URL or (url.scheme() == "http" and url.host() == "127.0.0.1"))
        and not url.userInfo() and not url.hasQuery() and not url.hasFragment() and url.path() == SYNC_PATH
    ):
        return url
    return QUrl()


class HistorySync(QObject):
    changed = Signal()
    recordsChanged = Signal()

    def __init__(self, parent=None, *, db_path=DEFAULT_DB_PATH):
        super().__init__(parent)
        self._db_path = db_path
        self._url = sync_endpoint()
        self._code = ""
        self._message = ""
        self._reply = None
        self._queued = False
        self._network = QNetworkAccessManager(self)
        self._network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._timer = QTimer(self, interval=60_000)
        self._timer.timeout.connect(self.syncNow)
        self._changes = QTimer(self, singleShot=True, interval=300)
        self._changes.timeout.connect(self.syncNow)

    @Property(bool, constant=True)
    def available(self):
        return not self._url.isEmpty()

    @Property(bool, constant=True)
    def localPreview(self):
        return self._url.host() == "127.0.0.1"

    @Property(bool, notify=changed)
    def connected(self):
        return bool(self._code)

    @Property(bool, notify=changed)
    def busy(self):
        return self._reply is not None

    @Property(str, notify=changed)
    def message(self):
        return self._message

    def _status(self, message):
        self._message = message
        self.changed.emit()

    @Slot(str)
    def connectCode(self, code):
        code = code.strip()
        if not self.available or self.busy or self.connected:
            return
        if not valid_code(code):
            self._status("발급받은 연결 코드를 확인해 주세요.")
            return
        self._exchange(code)

    @Slot()
    def disconnect(self):
        reply = self._reply
        self._reply = None
        self._queued = False
        self._timer.stop()
        self._changes.stop()
        if reply is not None:
            reply.abort()
        self._code = ""
        self._status("동기화 연결을 끊었어요. 기록은 이 기기에 저장돼 있어요.")

    def schedule(self):
        if self.connected:
            if self.busy:
                self._queued = True
            else:
                self._changes.start()

    @Slot()
    def syncNow(self):
        if self.connected and not self.busy:
            self._exchange(self._code)

    def request_team(self, payload):
        if not self.connected:
            return None
        return self._post(TEAM_PATH, self._code, encode(payload), MAX_TEAM_RESPONSE)

    def _post(self, path, code, body, limit):
        url = QUrl(self._url)
        url.setPath(path)
        request = QNetworkRequest(url)
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setRawHeader(b"Authorization", b"Bearer " + code.encode("ascii"))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(10_000 if self.localPreview else 95_000)
        reply = self._network.post(request, body)
        reply.setReadBufferSize(limit + 1)
        reply.readyRead.connect(lambda: reply.abort() if reply.bytesAvailable() > limit else None)
        return reply

    def _exchange(self, code):
        profile = self._url.toString() + "#" + code_fingerprint(code)
        try:
            sent, payload = prepare_history_sync(profile, self._db_path)
            sent_titles, payload["titleState"] = prepare_title_sync(profile, self._db_path)
            sent_catalog, payload["catalog"] = prepare_catalog_sync(profile, self._db_path)
            body = encode(payload)
            if len(body) > MAX_SYNC_BYTES:
                raise ValueError("Sync snapshot exceeds the size limit.")
        except (OSError, sqlite3.Error, ValueError):
            self._status("기기 기록을 준비하지 못했어요. 기록 저장소를 확인해 주세요.")
            return
        reply = self._post(SYNC_PATH, code, body, MAX_SYNC_BYTES)
        self._reply = reply
        reply.finished.connect(lambda: self._finished(reply, code, profile, sent, sent_titles, sent_catalog))
        self._status("미션 기록, 목록과 칭호를 동기화하고 있어요.")

    def _finished(self, reply, code, profile, sent, sent_titles, sent_catalog):
        try:
            if reply is not self._reply:
                return
            self._reply = None
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status == 401:
                self.disconnect()
                self._status("발급받은 연결 코드를 확인해 주세요.")
                return
            if status != 200 or reply.error() != QNetworkReply.NetworkError.NoError:
                self._status("동기화 서버에 연결하지 못했어요. 기기 기록은 보존돼요.")
                return
            updated = titles_updated = False
            try:
                data = bytes(reply.read(MAX_SYNC_BYTES + 1))
                if len(data) > MAX_SYNC_BYTES:
                    raise ValueError("Sync response exceeds the size limit.")
                payload = json.loads(data)
                remote, _ = parse_snapshot(payload)
                remote_titles, _ = parse_title_state(payload)
                remote_catalog, _ = parse_catalog(payload)
                if not sent.keys() <= remote.keys() or remote_titles is None or remote_catalog is None:
                    raise ValueError("The sync response was incomplete.")
                updated, pending, conflicts = apply_history_sync(profile, sent, remote, self._db_path)
                titles_updated, titles_pending = apply_title_sync(profile, sent_titles, remote_titles, self._db_path)
                catalog_updated, catalog_pending, catalog_conflicts = apply_catalog_sync(
                    profile, sent_catalog, remote_catalog, self._db_path
                )
            except (OSError, sqlite3.Error, ValueError, RecursionError):
                if updated or titles_updated:
                    self.recordsChanged.emit()
                self._status("동기화된 기록을 저장하지 못했어요. 다시 시도해 주세요.")
                return
            self._code = code
            if not self._timer.isActive():
                self._timer.start()
            self._status("동기화 완료. 충돌한 기기 데이터는 백업했어요."
                         if conflicts or catalog_conflicts else "미션 기록, 목록과 칭호 동기화 완료.")
            if updated or titles_updated or catalog_updated:
                self.recordsChanged.emit()
            if pending or titles_pending or catalog_pending or self._queued:
                self._queued = False
                self._changes.start()
        finally:
            reply.deleteLater()

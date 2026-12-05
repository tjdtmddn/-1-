"""Opt-in synchronization between devices on a local Wi-Fi network."""

import json
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
import re
import sqlite3
import sys

from PySide6.QtCore import QCoreApplication, QCryptographicHash, QObject, Property, QSettings, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkInterface, QNetworkProxy, QNetworkReply, QNetworkRequest, QSslError

from draw_storage import DEFAULT_DB_PATH, apply_history_sync, prepare_history_sync
from mission_catalog import apply_catalog_sync, prepare_catalog_sync
from sync_protocol import (
    MAX_SYNC_BYTES, MAX_TEAM_RESPONSE, SYNC_PATH, TEAM_PATH, code_fingerprint, encode, parse_catalog, parse_snapshot, parse_title_state,
    valid_code,
)
from title_system import apply_title_sync, prepare_title_sync


PRIVATE_NETWORKS = tuple(IPv4Network(block) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
PEER_NAME = "daily-mission-sync.invalid"
PIN = re.compile(r"[0-9a-f]{64}")
TRUST_ERRORS = {
    QSslError.SslError.SelfSignedCertificate,
    QSslError.SslError.CertificateUntrusted,
    QSslError.SslError.UnableToGetLocalIssuerCertificate,
    QSslError.SslError.UnableToVerifyFirstCertificate,
}


def _private_ipv4(address):
    try:
        candidate = IPv4Address(address)
    except ValueError:
        return False
    return any(candidate in network for network in PRIVATE_NETWORKS)


@dataclass(frozen=True)
class Pairing:
    address: str
    port: int
    pin: str
    code: str

    @classmethod
    def parse(cls, text):
        if len(text) > 180:
            raise ValueError("Pairing is too long.")
        version, address, port, pin, code = text.split(":")
        if (version != "DM1" or not _private_ipv4(address) or not port.isascii() or not port.isdecimal()
                or not 1 <= int(port) <= 65535 or not PIN.fullmatch(pin) or not valid_code(code)):
            raise ValueError("Invalid LAN pairing.")
        return cls(address, int(port), pin, code)

    def __str__(self):
        return f"DM1:{self.address}:{self.port}:{self.pin}:{self.code}"


def _lan_address():
    wifi = QNetworkInterface.InterfaceType.Wifi
    ethernet = QNetworkInterface.InterfaceType.Ethernet
    flags = QNetworkInterface.InterfaceFlag

    def is_wifi(interface):
        return interface.type() == wifi or (
            sys.platform == "android" and interface.name().casefold().startswith(("wlan", "wifi"))
        )

    interfaces = sorted(QNetworkInterface.allInterfaces(), key=lambda interface: not is_wifi(interface))
    for interface in interfaces:
        if not interface.flags() & flags.IsUp or not interface.flags() & flags.IsRunning:
            continue
        if not is_wifi(interface) and interface.type() != ethernet:
            continue
        for entry in interface.addressEntries():
            address = entry.ip().toString()
            if _private_ipv4(address):
                return address
    return ""


class HistorySync(QObject):
    changed = Signal()
    recordsChanged = Signal()

    def __init__(self, parent=None, *, db_path=DEFAULT_DB_PATH, settings=None):
        super().__init__(parent)
        self._db_path = db_path
        self._settings = settings if settings is not None else QSettings("DailyMission", "DailyMission")
        self._pairing = None
        self._host = None
        self._message = ""
        self._reply = None
        self._queued = False
        self._network = QNetworkAccessManager(self)
        self._network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._timer = QTimer(self, interval=60_000)
        self._timer.timeout.connect(self.syncNow)
        self._changes = QTimer(self, singleShot=True, interval=300)
        self._changes.timeout.connect(self.syncNow)
        try:
            self._pairing = Pairing.parse(self._settings.value("lan/syncPeer", "", type=str))
        except ValueError:
            pass
        if self._pairing:
            self._timer.start()
            QTimer.singleShot(0, self.syncNow)
        application = QCoreApplication.instance()
        if application is not None:
            application.aboutToQuit.connect(self._close_host)

    @Property(bool, constant=True)
    def available(self):
        return True

    @Property(str, notify=changed)
    def pairingInfo(self):
        return self._host.pairing if self._host else ""

    @Property(bool, notify=changed)
    def connected(self):
        return self._pairing is not None

    @Property(bool, notify=changed)
    def busy(self):
        return self._reply is not None

    @Property(str, notify=changed)
    def message(self):
        return self._message

    def _status(self, message):
        self._message = message
        self.changed.emit()

    @Slot()
    def startHosting(self):
        if self._host or self.busy:
            return
        address = _lan_address()
        if not address:
            self._status("이 기기를 Wi-Fi 또는 같은 공유기의 유선 네트워크에 연결해 주세요.")
            return
        try:
            from lan_sync_server import LanSyncHost

            self._host = LanSyncHost(address, self._db_path.with_suffix(".lan"))
        except (ImportError, OSError, sqlite3.Error, ValueError):
            self._status("이 기기에서 공유를 열지 못했어요. 앱과 네트워크를 확인해 주세요.")
            return
        self.disconnectPeer()
        self.connectCode(self._host.pairing)

    @Slot()
    def copyPairing(self):
        if self._host:
            QGuiApplication.clipboard().setText(self._host.pairing)
            self._status("연결 정보를 복사했어요.")

    @Slot()
    def copyMemberPairing(self):
        if not self._host:
            return
        try:
            pairing = self._host.create_member_pairing()
        except (OSError, ValueError):
            self._status("새 팀원용 연결 정보를 만들 수 없어요.")
            return
        QGuiApplication.clipboard().setText(pairing)
        self._status("새 팀원용 연결 정보를 복사했어요. 해당 팀원에게만 전달해 주세요.")

    def _close_host(self):
        if self._host:
            self._host.close()
            self._host = None

    @Slot()
    def stopHosting(self):
        self.disconnectPeer()
        self._close_host()
        self._status("이 기기의 공유를 닫았어요.")

    @Slot(str)
    def connectCode(self, code):
        if self.busy:
            return
        try:
            pairing = Pairing.parse(code.strip())
        except ValueError:
            self._status("공유를 연 기기에 표시된 Wi-Fi 연결 정보를 확인해 주세요.")
            return
        self._network.clearConnectionCache()
        self._exchange(pairing)

    @Slot()
    def disconnectPeer(self):
        reply = self._reply
        self._reply = None
        self._queued = False
        self._timer.stop()
        self._changes.stop()
        if reply is not None:
            reply.abort()
        self._pairing = None
        self._network.clearConnectionCache()
        self._settings.remove("lan/syncPeer")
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
            self._exchange(self._pairing)

    def request_team(self, payload):
        if not self.connected:
            return None
        return self._post(TEAM_PATH, self._pairing, encode(payload), MAX_TEAM_RESPONSE)

    def _post(self, path, pairing, body, limit):
        url = QUrl(f"https://{pairing.address}:{pairing.port}{path}")
        request = QNetworkRequest(url)
        request.setPeerVerifyName(PEER_NAME)
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setRawHeader(b"Authorization", b"Bearer " + pairing.code.encode("ascii"))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(10_000)
        reply = self._network.post(request, body)

        def matches_pin():
            certificate = reply.sslConfiguration().peerCertificate()
            return not certificate.isNull() and bytes(
                certificate.digest(QCryptographicHash.Algorithm.Sha256)
            ).hex() == pairing.pin

        def check_trust(errors):
            if matches_pin() and all(error.error() in TRUST_ERRORS for error in errors):
                reply.ignoreSslErrors(errors)

        def check_encrypted():
            if not matches_pin():
                reply.abort()

        reply.sslErrors.connect(check_trust)
        reply.encrypted.connect(check_encrypted)
        reply.setReadBufferSize(limit + 1)
        reply.readyRead.connect(lambda: reply.abort() if reply.bytesAvailable() > limit else None)
        return reply

    def _exchange(self, pairing):
        profile = "lan:" + pairing.pin + "#" + code_fingerprint(pairing.code)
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
        reply = self._post(SYNC_PATH, pairing, body, MAX_SYNC_BYTES)
        self._reply = reply
        reply.finished.connect(lambda: self._finished(reply, pairing, profile, sent, sent_titles, sent_catalog))
        self._status("미션 기록, 목록과 칭호를 동기화하고 있어요.")

    def _finished(self, reply, pairing, profile, sent, sent_titles, sent_catalog):
        try:
            if reply is not self._reply:
                return
            self._reply = None
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status == 401:
                self.disconnectPeer()
                self._status("공유를 연 기기에 표시된 Wi-Fi 연결 정보를 확인해 주세요.")
                return
            if status != 200 or reply.error() != QNetworkReply.NetworkError.NoError:
                self._status("공유를 연 기기의 앱이 실행 중인지, 두 기기가 같은 Wi-Fi에 연결됐는지 확인해 주세요.")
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
            self._pairing = pairing
            if not self._host:
                self._settings.setValue("lan/syncPeer", str(pairing))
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

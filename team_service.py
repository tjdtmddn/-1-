import json
import os

from PySide6.QtCore import QByteArray, QEventLoop, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

try:
    from photo_service_config import TEAM_SERVICE_URL
except ModuleNotFoundError:
    TEAM_SERVICE_URL = ""


class TeamServiceError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class TeamService:
    def __init__(self, base_url=None, timeout=20):
        configured_url = os.environ.get("DAILY_MISSION_TEAM_URL", "").strip()
        self.base_url = (base_url or configured_url or TEAM_SERVICE_URL).rstrip("/")
        self.timeout = timeout
        url = QUrl(self.base_url)
        local_http = url.scheme() == "http" and url.host() in {
            "localhost", "127.0.0.1", "::1",
        }
        self._valid_endpoint = (
            url.isValid()
            and bool(url.host())
            and not url.userInfo()
            and not url.hasQuery()
            and not url.hasFragment()
            and url.path() == "/teams"
            and (url.scheme() == "https" or local_http)
            and url.port(-1) != 0
        )

    def request_team(self, member_id, payload):
        if not self.base_url or not self._valid_endpoint:
            raise TeamServiceError("팀 동기화 서버가 설정되지 않았어요.")
        if not isinstance(payload, dict):
            raise TeamServiceError("팀 요청 정보를 확인해 주세요.")

        url = QUrl(self.base_url)
        timeout = 75 if url.host().endswith(".onrender.com") else self.timeout
        request = QNetworkRequest(url)
        request.setRawHeader(b"Accept", b"application/json")
        request.setRawHeader(b"X-Team-Member", member_id.encode("ascii"))
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        request.setTransferTimeout(timeout * 1000)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request.setHeader(
            QNetworkRequest.KnownHeaders.ContentTypeHeader,
            "application/json; charset=utf-8",
        )

        manager = QNetworkAccessManager()
        reply = manager.post(request, QByteArray(data))
        reply.setReadBufferSize(3 * 1024 * 1024 + 1)
        loop = QEventLoop()
        reply.finished.connect(loop.quit)
        loop.exec()

        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        response_data = bytes(reply.read(3 * 1024 * 1024 + 1))
        network_error = reply.error()
        reply.deleteLater()
        manager.deleteLater()

        try:
            response = json.loads(response_data) if response_data else {}
        except (UnicodeError, ValueError) as error:
            raise TeamServiceError("팀 서버 응답을 읽을 수 없어요.", status) from error
        if not isinstance(response, dict):
            raise TeamServiceError("팀 서버 응답 형식이 올바르지 않아요.", status)
        if network_error != QNetworkReply.NetworkError.NoError or status != 200:
            message = response.get("error")
            if status == 400 and isinstance(message, str):
                raise TeamServiceError(message, status)
            if status == 503:
                message = "팀 서버 저장소가 준비되지 않았어요. 관리자에게 문의해 주세요."
            elif status is not None and status >= 500:
                message = "팀 서버에 연결할 수 없어요. 잠시 후 다시 시도해 주세요."
            elif not isinstance(message, str):
                message = "인터넷 연결을 확인하고 다시 시도해 주세요."
            raise TeamServiceError(message, status)
        return response

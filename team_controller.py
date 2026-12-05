from contextlib import contextmanager
from datetime import date
import json
from uuid import uuid4

from PySide6.QtCore import QObject, Property, QLockFile, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest

from draw_storage import APP_DIRECTORY
from mission_catalog import active_missions
from monthly_history import group_records_by_month
from sync_protocol import MAX_TEAM_RESPONSE
from team_missions import TeamMissionStore


class TeamController(QObject):
    changed = Signal()
    operationCompleted = Signal(str)

    def __init__(self, parent=None, *, sync=None):
        super().__init__(parent)
        self._path = APP_DIRECTORY / "team_mission_data.json"
        self._selected = ""
        self._state = {}
        self._today = date.today()
        self._month = self._today.replace(day=1)
        self._error = ""
        self._sync = sync
        self._online = bool(sync and sync.connected)
        self._reply = None
        self._creation = None
        self._remote_team = ""
        self._remote_month = ""
        if sync is not None:
            sync.changed.connect(self._connection_changed)

    @contextmanager
    def _open(self):
        lock = QLockFile(str(self._path) + ".lock")
        if not lock.tryLock(100):
            raise OSError("Team storage is busy.")
        try:
            yield TeamMissionStore(self._path, (mission.content for mission in active_missions(mission_type="team")))
        finally:
            lock.unlock()

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def error(self):
        return self._error

    @Property(bool, notify=changed)
    def online(self):
        return self._online

    @Property(bool, notify=changed)
    def busy(self):
        return self._reply is not None

    def _connection_changed(self):
        online = self._sync.connected
        if online == self._online:
            return
        self._online = online
        previous = self._reply
        self._reply = None
        if previous is not None:
            previous.abort()
        self._creation = None
        self._remote_team = ""
        self._remote_month = ""
        self._state = {}
        self._error = ""
        self.changed.emit()
        self.refresh()

    def _request(self, action, value="", member_name="", *, month=None):
        if self.busy:
            return False
        selected = value if action == "select" else self._remote_team
        payload = {"action": "list" if action == "select" else action, "teamId": selected,
                   "month": self._remote_month if month is None else month}
        if action in {"create", "join"}:
            payload["value"] = value.strip()
            payload["memberName"] = member_name.strip()
        if action == "create":
            arguments = (payload["value"], payload["memberName"])
            if self._creation is None or self._creation[0] != arguments:
                self._creation = (arguments, uuid4().hex)
            payload["requestId"] = self._creation[1]
        if action == "complete":
            payload["date"] = self._state.get("date", "")
        reply = self._sync.request_team(payload)
        if reply is None:
            return False
        self._reply = reply
        self._error = ""
        reply.finished.connect(lambda: self._team_result(reply, action))
        self.changed.emit()
        return True

    def _team_result(self, reply, action):
        try:
            if reply is not self._reply:
                return
            self._reply = None
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            try:
                raw = bytes(reply.read(MAX_TEAM_RESPONSE + 1))
                payload = json.loads(raw) if raw and len(raw) <= MAX_TEAM_RESPONSE else {}
                if (status == 200 and reply.error() == QNetworkReply.NetworkError.NoError
                        and isinstance(payload, dict) and isinstance(payload.get("teams"), list)):
                    self._state = payload
                    self._remote_team = payload["selected"]
                    self._remote_month = payload["month"]
                    if action == "create":
                        self._creation = None
                    self.operationCompleted.emit(action)
                elif status == 400 and isinstance(payload, dict) and isinstance(payload.get("error"), str):
                    if action == "create":
                        self._creation = None
                    self._error = payload["error"]
                elif status == 401:
                    self._sync.disconnectPeer()
                    self._error = "공용 팀에 다시 연결해 주세요."
                else:
                    self._error = "공용 팀 서버에 연결하지 못했어요. 다시 시도해 주세요."
            except (ValueError, KeyError, RecursionError):
                self._error = "공용 팀 정보를 확인할 수 없어요."
            self.changed.emit()
        finally:
            reply.deleteLater()

    def _run(self, action=None, value="", member_name=""):
        if self._online:
            return self._request(action or "list", value, member_name)
        today = date.today()
        expired = action == "complete" and self._state.get("date") != today.isoformat()
        try:
            with self._open() as store:
                if action == "create":
                    if len(value.strip()) > 40:
                        raise ValueError("팀 이름은 40자 이내로 입력해 주세요.")
                    self._selected = store.create_team(value)
                elif action == "join":
                    self._selected = store.join_team(value)
                elif action == "select":
                    self._selected = value
                elif action == "complete" and not expired:
                    store.complete(self._selected, today)
                self._read(store, today)
        except (ValueError, OSError):
            self._error = {"create": "팀 이름과 저장 공간을 확인해 주세요.",
                           "join": "이 기기에 저장된 초대 코드인지 확인해 주세요.",
                           "complete": "팀 미션을 갱신해 주세요."}.get(action, "팀 기록을 열 수 없어요.")
            self.changed.emit()
            return False
        self._error = "날짜가 바뀌었어요. 오늘의 팀 미션을 확인해 주세요." if expired else ""
        self.changed.emit()
        return True

    def _read(self, store, today):
        if today != self._today and self._month == self._today.replace(day=1):
            self._month = today.replace(day=1)
        self._today = today
        if self._selected not in store.teams:
            self._selected = next(iter(store.teams), "")
        selected = store.teams.get(self._selected, {})
        daily = store.get_daily_mission(self._selected, today) if selected else {}
        history = store.get_team_history(self._selected) if selected else []
        grouped = group_records_by_month({day.isoformat(): record for day, record in history})
        monthly = grouped.get((self._month.year, self._month.month), {})
        self._state = {
            "teams": [{"teamId": team_id, "name": team["name"]} for team_id, team in store.teams.items()],
            "selected": self._selected, "name": selected.get("name", ""), "date": today.isoformat(),
            "inviteCode": selected.get("invite_code", ""), "memberCount": selected.get("member_count", 0),
            "mission": daily.get("mission", ""), "completed": daily.get("completed", False),
            "monthTitle": f"{self._month.year}년 {self._month.month}월",
            "monthly": [{"date": day, **record} for day, record in monthly.items()],
            "completedCount": sum(record["completed"] for record in monthly.values()),
        }

    @Slot()
    def refresh(self):
        self._run()

    @Slot(str, result=bool)
    @Slot(str, str, result=bool)
    def create(self, name, member_name=""):
        return self._run("create", name, member_name)

    @Slot(str, result=bool)
    @Slot(str, str, result=bool)
    def join(self, code, member_name=""):
        return self._run("join", code, member_name)

    @Slot(str)
    def select(self, team_id):
        self._run("select", team_id)

    @Slot()
    def complete(self):
        self._run("complete")

    @Slot()
    def copyInvite(self):
        if self._state.get("inviteCode"):
            QGuiApplication.clipboard().setText(self._state["inviteCode"])

    @Slot(int)
    def changeMonth(self, offset):
        reference = date.fromisoformat(self._remote_month + "-01") if self._online and self._remote_month else self._month
        year, month = divmod(reference.year * 12 + reference.month - 1 + offset, 12)
        if 1 <= year <= 9999:
            if self._online:
                self._request("list", month=f"{year:04d}-{month + 1:02d}")
            else:
                self._month = date(year, month + 1, 1)
                self._run()

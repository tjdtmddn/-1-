from contextlib import contextmanager
from datetime import date
import json
import sqlite3
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from PySide6.QtCore import (
    QObject,
    Property,
    QLockFile,
    QRunnable,
    QSettings,
    QThreadPool,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest

from draw_storage import APP_DIRECTORY
from mission_catalog import active_missions
from monthly_history import group_records_by_month
from sync_protocol import MAX_TEAM_RESPONSE
from team_missions import TeamMissionStore
from team_service import TeamService, TeamServiceError


def _normalized_team_id(team_id):
    try:
        return UUID(team_id).hex
    except (TypeError, ValueError):
        return uuid5(NAMESPACE_URL, "daily-mission-team:" + team_id).hex


def _team_records(store, team_id):
    return [
        {"date": day, **record}
        for day, records in store.records.items()
        if (record := records.get(team_id)) is not None
    ]


def _perform_cloud_action(
    path, missions, member_id, action, value, member_name, selected,
    month, date_text, request_id,
):
    lock = QLockFile(str(path) + ".lock")
    if not lock.tryLock(100):
        raise OSError("Team storage is busy.")
    try:
        store = TeamMissionStore(path, missions)
        service = TeamService()
        selected_for_request = (
            "" if action in ("refresh", "create", "join")
            else value if action == "select"
            else selected
        )
        payload = {
            "action": "list" if action in ("refresh", "select", "state") else action,
            "teamId": selected_for_request,
            "month": month,
            "missions": list(missions),
        }
        if action in ("create", "join"):
            payload.update({"value": value.strip(), "memberName": member_name.strip()})
        if action == "create":
            payload["requestId"] = request_id
        if action == "complete":
            payload["date"] = date_text

        state = service.request_team(member_id, payload)
        if action == "refresh":
            remote_ids = {team["teamId"] for team in state["teams"]}
            migrated = False
            for old_team_id, team in store.teams.items():
                team_id = _normalized_team_id(old_team_id)
                if team_id in remote_ids:
                    continue
                service.request_team(member_id, {
                    "action": "migrate",
                    "teamId": team_id,
                    "month": month,
                    "value": team["name"],
                    "memberName": "이전된 기기 " + member_id[:6],
                    "legacyInvite": team["invite_code"],
                    "missions": list(missions),
                    "records": _team_records(store, old_team_id),
                })
                migrated = True
            desired = _normalized_team_id(selected) if selected in store.teams else selected
            if migrated or (desired and desired in remote_ids and desired != state["selected"]):
                selected = desired if desired in remote_ids or migrated else ""
                payload["teamId"] = selected
                state = service.request_team(member_id, payload)
            selected = state["selected"]
        elif action == "select":
            selected = value
        elif action in ("create", "join"):
            selected = state["selected"]
        elif action == "complete":
            selected = state["selected"]
        else:
            selected = state["selected"]
        return state, selected
    finally:
        lock.unlock()


class _WorkerSignals(QObject):
    finished = Signal(object)


class _CloudTeamWorker(QRunnable):
    def __init__(
        self, path, missions, member_id, action, value, member_name,
        selected, month, date_text, request_id,
    ):
        super().__init__()
        self.signals = _WorkerSignals()
        self.action = action
        self.arguments = (
            path, missions, member_id, action, value, member_name,
            selected, month, date_text, request_id,
        )

    def run(self):
        try:
            state, selected = _perform_cloud_action(*self.arguments)
        except TeamServiceError as failure:
            result = (self.action, False, str(failure), None, "")
        except (OSError, ValueError, KeyError, sqlite3.Error):
            result = (
                self.action,
                False,
                "팀 기록을 처리할 수 없어요. 저장 공간과 팀 설정을 확인해 주세요.",
                None,
                "",
            )
        else:
            result = (self.action, True, "", state, selected)
        self.signals.finished.emit(result)


class TeamController(QObject):
    changed = Signal()
    operationCompleted = Signal(str)

    def __init__(self, parent=None, *, sync=None):
        super().__init__(parent)
        self._path = APP_DIRECTORY / "team_mission_data.json"
        self._settings = QSettings("DailyMission", "DailyMission")
        self._member_id = self._settings.value("team/member-id", "", type=str)
        try:
            valid_member_id = UUID(self._member_id).hex == self._member_id
        except ValueError:
            valid_member_id = False
        if not valid_member_id:
            self._member_id = uuid4().hex
            self._settings.setValue("team/member-id", self._member_id)
        self._cloud_mode = self._settings.value("team/cloud-mode", True, type=bool)
        self._selected = ""
        self._state = {}
        self._today = date.today()
        self._month = self._today.replace(day=1)
        self._error = ""
        self._sync = sync
        self._wifi_online = bool(sync and sync.connected)
        self._reply = None
        self._creation = None
        self._remote_team = ""
        self._remote_month = ""
        self._busy = False
        self._worker = None
        if sync is not None:
            sync.changed.connect(self._connection_changed)

    @contextmanager
    def _open(self):
        lock = QLockFile(str(self._path) + ".lock")
        if not lock.tryLock(100):
            raise OSError("Team storage is busy.")
        try:
            missions = active_missions(mission_type="team")
            yield TeamMissionStore(
                self._path, (mission.content for mission in missions)
            )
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
        return self._cloud_mode or self._wifi_online

    @Property(bool, notify=changed)
    def cloudMode(self):
        return self._cloud_mode

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy or self._reply is not None

    @Slot(bool)
    def setCloudMode(self, enabled):
        enabled = bool(enabled)
        if enabled == self._cloud_mode or self.busy:
            return
        self._cloud_mode = enabled
        self._settings.setValue("team/cloud-mode", enabled)
        self._selected = ""
        self._remote_team = ""
        self._remote_month = ""
        self._state = {}
        self._error = ""
        self._month = date.today().replace(day=1)
        self.changed.emit()
        self.refresh()

    def _connection_changed(self):
        online = bool(self._sync and self._sync.connected)
        if online == self._wifi_online:
            return
        self._wifi_online = online
        if not self._cloud_mode:
            previous = self._reply
            self._reply = None
            if previous is not None:
                previous.abort()
            self._remote_team = ""
            self._remote_month = ""
            self._state = {}
            self._error = ""
            self.refresh()
        else:
            self.changed.emit()

    def _request_wifi(self, action, value="", member_name="", *, month=None):
        if self.busy:
            return False
        selected = value if action == "select" else self._remote_team
        payload = {
            "action": "list" if action == "select" else action,
            "teamId": selected,
            "month": self._remote_month if month is None else month,
        }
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

    def _start_cloud(self, action, value="", member_name="", *, month=None):
        if self.busy:
            return False
        try:
            missions = tuple(
                mission.content
                for mission in active_missions(mission_type="team")
            )
        except sqlite3.Error:
            self._error = "팀 미션 목록을 읽을 수 없어요."
            self.changed.emit()
            return False

        today = date.today()
        if today != self._today:
            if self._month == self._today.replace(day=1):
                self._month = today.replace(day=1)
            self._today = today
        current_month = self._month.strftime("%Y-%m") if month is None else month
        if action == "create":
            arguments = (value.strip(), member_name.strip())
            if self._creation is None or self._creation[0] != arguments:
                self._creation = (arguments, uuid4().hex)
            request_id = self._creation[1]
        else:
            request_id = ""
        date_text = self._state.get("date", today.isoformat())
        worker = _CloudTeamWorker(
            self._path,
            missions,
            self._member_id,
            action or "refresh",
            value,
            member_name,
            self._selected,
            current_month,
            date_text,
            request_id,
        )
        worker.signals.finished.connect(self._cloud_finished)
        self._worker = worker
        self._busy = True
        self._error = ""
        self.changed.emit()
        QThreadPool.globalInstance().start(worker)
        return True

    def _cloud_finished(self, result):
        action, succeeded, error, state, selected = result
        self._busy = False
        self._error = error
        if succeeded:
            self._state = state
            self._selected = selected
            if action == "create":
                self._creation = None
            if action in ("create", "join"):
                self.operationCompleted.emit(action)
        self._worker = None
        self.changed.emit()

    def _run_local(self, action=None, value="", member_name=""):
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
            self._error = {
                "create": "팀 이름과 저장 공간을 확인해 주세요.",
                "join": "이 기기에 저장된 초대 코드인지 확인해 주세요.",
                "complete": "팀 미션을 갱신해 주세요.",
            }.get(action, "팀 기록을 열 수 없어요.")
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
        grouped = group_records_by_month({
            day.isoformat(): record for day, record in history
        })
        monthly = grouped.get((self._month.year, self._month.month), {})
        self._state = {
            "teams": [
                {"teamId": team_id, "name": team["name"]}
                for team_id, team in store.teams.items()
            ],
            "selected": self._selected,
            "name": selected.get("name", ""),
            "date": today.isoformat(),
            "inviteCode": selected.get("invite_code", ""),
            "memberCount": selected.get("member_count", 0),
            "mission": daily.get("mission", ""),
            "completed": daily.get("completed", False),
            "memberStatuses": [],
            "monthTitle": f"{self._month.year}년 {self._month.month}월",
            "monthly": [{"date": day, **record} for day, record in monthly.items()],
            "completedCount": sum(
                record["completed"] for record in monthly.values()
            ),
        }

    def _run(self, action=None, value="", member_name=""):
        if self._cloud_mode:
            return self._start_cloud(action or "refresh", value, member_name)
        if self._wifi_online:
            return self._request_wifi(action or "list", value, member_name)
        return self._run_local(action, value, member_name)

    @Slot()
    def refresh(self):
        self._run()

    @Slot(str, result=bool)
    @Slot(str, str, result=bool)
    def create(self, name, member_name=""):
        name = name.strip()
        if not name or len(name) > 40:
            self._error = "팀 이름을 1~40자로 입력해 주세요."
            self.changed.emit()
            return False
        if self.online and (not member_name.strip() or len(member_name.strip()) > 24):
            self._error = "팀에서 사용할 이름을 1~24자로 입력해 주세요."
            self.changed.emit()
            return False
        return self._run("create", name, member_name)

    @Slot(str, result=bool)
    @Slot(str, str, result=bool)
    def join(self, code, member_name=""):
        code = code.strip()
        if not code or len(code) > 32:
            self._error = "초대 코드를 확인해 주세요."
            self.changed.emit()
            return False
        if self.online and (not member_name.strip() or len(member_name.strip()) > 24):
            self._error = "팀에서 사용할 이름을 1~24자로 입력해 주세요."
            self.changed.emit()
            return False
        return self._run("join", code, member_name)

    @Slot(str)
    def select(self, team_id):
        if self._cloud_mode:
            self._selected = team_id
        self._run("select", team_id)

    @Slot()
    def complete(self):
        if self._state.get("mission") and not self._state.get("completed"):
            self._run("complete")

    @Slot()
    def copyInvite(self):
        if self._state.get("inviteCode"):
            QGuiApplication.clipboard().setText(self._state["inviteCode"])

    @Slot(int)
    def changeMonth(self, offset):
        year, month = divmod(self._month.year * 12 + self._month.month - 1 + offset, 12)
        if 1 <= year <= 9999 and not self.busy:
            self._month = date(year, month + 1, 1)
            if self._cloud_mode:
                self._start_cloud("list", month=f"{year:04d}-{month + 1:02d}")
            elif self._wifi_online:
                self._request_wifi("list", month=f"{year:04d}-{month + 1:02d}")
            else:
                self._run_local()

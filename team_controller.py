from contextlib import contextmanager
from datetime import date
import sqlite3

from PySide6.QtCore import QObject, Property, QLockFile, Signal, Slot
from PySide6.QtGui import QGuiApplication

from draw_storage import APP_DIRECTORY
from mission_catalog import active_missions
from monthly_history import group_records_by_month
from team_missions import TeamMissionStore


class TeamController(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = APP_DIRECTORY / "team_mission_data.json"
        self._selected = ""
        self._state = {}
        self._today = date.today()
        self._month = self._today.replace(day=1)
        self._error = ""

    @contextmanager
    def _open(self):
        lock = QLockFile(str(self._path) + ".lock")
        if not lock.tryLock(100):
            raise OSError("Team storage is busy.")
        try:
            missions = active_missions(mission_type="team")
            yield TeamMissionStore(self._path, (mission.content for mission in missions))
        finally:
            lock.unlock()

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def error(self):
        return self._error

    def _run(self, action=None, value=""):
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
        except (ValueError, OSError, sqlite3.Error):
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
    def create(self, name):
        return self._run("create", name)

    @Slot(str, result=bool)
    def join(self, code):
        return self._run("join", code)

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
        year, month = divmod(self._month.year * 12 + self._month.month - 1 + offset, 12)
        if 1 <= year <= 9999:
            self._month = date(year, month + 1, 1)
            self._run()

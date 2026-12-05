import calendar
import sqlite3
import sys
from datetime import date
from pathlib import Path

from PySide6.QtCore import QObject, Property, QSettings, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from app_updates import AppUpdater
from draw import draw_mission
from draw_storage import (
    DailyDraw,
    list_records,
    load_draw,
    photo_path,
    register_photo,
    replace_draw,
    save_draw,
)
from history_sync import HistorySync
from mission_catalog import active_missions, delete_mission, list_catalog, save_mission
from mission_history import HistoryFormatError
from missions import DIFFICULTIES, MISSION_TYPE_LABELS, MISSION_TYPES, Mission
from photo_verifier import PhotoVerifier
from admin_auth import get_admin_pin, MAX_PIN_ATTEMPTS
from team_controller import TeamController
from title_system import (
    METRIC_LABELS,
    delete_title,
    earned_titles,
    list_title_definitions,
    load_selected_title,
    save_selected_title,
    save_title,
)


class MissionController(QObject):
    changed = Signal()
    calendar_changed = Signal()
    catalog_changed = Signal()
    title_catalog_changed = Signal()
    admin_changed = Signal()
    animation_mode_changed = Signal()

    ANIMATION_MODES = ("dice", "ball", "scratch")
    titles_changed = Signal()

    def __init__(self):
        super().__init__()
        self._updater = AppUpdater(self.mobile, self)
        self._settings = QSettings("DailyMission", "DailyMission")
        self._photo_verifier = PhotoVerifier(self)
        self._photo_verifier.finished.connect(self._photo_finished)
        self._history_sync = HistorySync(self, settings=self._settings)
        self._team = TeamController(self, sync=self._history_sync)
        self._history_sync.recordsChanged.connect(self.refresh)
        self._photo_status = ""
        stored_mode = self._settings.value("draw/animation", "dice", type=str)
        self._animation_mode = stored_mode if stored_mode in self.ANIMATION_MODES else "dice"
        self._today = date.today()
        self._month = self._today.replace(day=1)
        self._mission_type = "personal"
        self._daily = {}
        self._today_draws = {}
        self._records = []
        self._catalog = []
        self._title_catalog = []
        self._earned_titles = []
        self._selected_title_id = ""
        self._completed_days = set()
        self._error = ""
        self._admin_unlocked = False
        self._pin_attempts = 0
        self.refresh()

    @Property(bool, constant=True)
    def mobile(self):
        return sys.platform == "android"

    @Property(QObject, constant=True)
    def updater(self):
        return self._updater

    @Property(QObject, constant=True)
    def photoVerifier(self):
        return self._photo_verifier

    @Property(QObject, constant=True)
    def team(self):
        return self._team

    @Property(QObject, constant=True)
    def historySync(self):
        return self._history_sync

    @Property(str, notify=changed)
    def photoStatus(self):
        return self._photo_status

    @Property(str, notify=animation_mode_changed)
    def animationMode(self):
        return self._animation_mode

    @Slot(str)
    def setAnimationMode(self, mode):
        if mode in self.ANIMATION_MODES and mode != self._animation_mode:
            self._settings.setValue("draw/animation", mode)
            self._animation_mode = mode
            self.animation_mode_changed.emit()

    @Property(bool, notify=admin_changed)
    def adminUnlocked(self):
        return self._admin_unlocked

    @Property(bool, notify=admin_changed)
    def pinLocked(self):
        return self._pin_attempts >= MAX_PIN_ATTEMPTS

    @Slot(str, result=bool)
    def verifyAdminPin(self, pin):
        if self._pin_attempts >= MAX_PIN_ATTEMPTS:
            return False
        if pin == get_admin_pin():
            self._admin_unlocked = True
            self._pin_attempts = 0
            self.admin_changed.emit()
            return True
        self._pin_attempts += 1
        self.admin_changed.emit()
        return False

    @Slot()
    def lockAdmin(self):
        self._admin_unlocked = False
        self.admin_changed.emit()

    @Property(str, notify=changed)
    def today(self):
        return self._today.strftime("%Y.%m.%d")

    @Property("QStringList", constant=True)
    def difficulties(self):
        return list(DIFFICULTIES)

    @Property("QVariantList", notify=catalog_changed)
    def catalog(self):
        return self._catalog

    @Property("QVariantList", notify=title_catalog_changed)
    def titleCatalog(self):
        return self._title_catalog

    @Property("QVariantList", constant=True)
    def titleMetrics(self):
        return [
            {"key": key, "label": label}
            for key, label in METRIC_LABELS.items()
        ]

    @Property("QStringList", notify=catalog_changed)
    def availableDifficulties(self):
        available = {
            entry["difficulty"] for entry in self._catalog
            if entry["active"] and entry["missionType"] == self._mission_type
        }
        return [difficulty for difficulty in DIFFICULTIES if difficulty in available]

    @Property("QVariantList", constant=True)
    def missionTypes(self):
        return [
            {"key": mission_type, "label": MISSION_TYPE_LABELS[mission_type]}
            for mission_type in MISSION_TYPES
        ]

    @Property(str, notify=changed)
    def missionType(self):
        return self._mission_type

    @Property(str, notify=changed)
    def missionTypeLabel(self):
        return MISSION_TYPE_LABELS[self._mission_type]

    @Slot(str)
    def setMissionType(self, mission_type):
        if mission_type not in MISSION_TYPES:
            self._set_error("미션 종류를 선택해 주세요.")
            return
        if mission_type != self._mission_type:
            self._mission_type = mission_type
            self._photo_status = ""
            self._daily = self._today_draws.get(mission_type, {})
            self.changed.emit()
            self.catalog_changed.emit()
        self._set_error("")

    @Property("QVariantList", notify=titles_changed)
    def titleOptions(self):
        latest = self._earned_titles[-1]["name"] if self._earned_titles else "아직 획득한 칭호 없음"
        return [
            {"id": "", "name": f"자동 선택 · {latest}"},
            *self._earned_titles,
        ]

    @Property(str, notify=titles_changed)
    def selectedTitleId(self):
        unlocked_ids = {title["id"] for title in self._earned_titles}
        return self._selected_title_id if self._selected_title_id in unlocked_ids else ""

    @Property("QVariantMap", notify=titles_changed)
    def currentTitle(self):
        if self.selectedTitleId:
            return next(
                title for title in self._earned_titles
                if title["id"] == self.selectedTitleId
            )
        if self._earned_titles:
            return self._earned_titles[-1]
        return {
            "id": "",
            "name": "아직 획득한 칭호가 없어요",
            "description": "미션을 완료해 첫 칭호를 획득해 보세요.",
            "earnedOn": "",
        }

    @Property("QVariantList", notify=titles_changed)
    def earnedTitles(self):
        return self._earned_titles

    @Slot(str)
    def setSelectedTitle(self, title_id):
        unlocked_ids = {title["id"] for title in self._earned_titles}
        if title_id and title_id not in unlocked_ids:
            self._set_error("획득하지 않은 칭호는 선택할 수 없습니다.")
            return
        try:
            save_selected_title(title_id)
        except sqlite3.Error:
            self._set_error("칭호 설정을 저장할 수 없습니다. 다시 시도해 주세요.")
            return
        self._selected_title_id = title_id
        self.titles_changed.emit()
        self._history_sync.schedule()

    @Slot(str, str, str, bool, str, result=str)
    def saveMission(self, mission_id, content, difficulty, active, mission_type):
        if not self._admin_unlocked:
            return "관리자 PIN 인증이 필요합니다."
        try:
            save_mission(content, difficulty, active, mission_id, mission_type=mission_type)
        except ValueError as error:
            return str(error)
        except sqlite3.Error:
            return "미션을 저장할 수 없습니다. 다시 시도해 주세요."
        self.refresh()
        self._history_sync.schedule()
        return ""

    @Slot(str, result=str)
    def deleteMission(self, mission_id):
        if not self._admin_unlocked:
            return "관리자 PIN 인증이 필요합니다."
        try:
            delete_mission(mission_id)
        except sqlite3.Error:
            return "미션을 삭제할 수 없습니다. 다시 시도해 주세요."
        self.refresh()
        self._history_sync.schedule()
        return ""

    @Slot(str, str, str, int, result=str)
    def saveTitle(self, title_id, name, description, metric, threshold):
        if not self._admin_unlocked:
            return "관리자 PIN 인증이 필요합니다."
        try:
            save_title(title_id, name, description, metric, threshold)
        except ValueError as error:
            return str(error)
        except sqlite3.Error:
            return "칭호를 저장할 수 없습니다. 다시 시도해 주세요."
        self.refresh()
        self._history_sync.schedule()
        return ""

    @Slot(str, result=str)
    def deleteTitle(self, title_id):
        if not self._admin_unlocked:
            return "관리자 PIN 인증이 필요합니다."
        try:
            delete_title(title_id)
        except ValueError as error:
            return str(error)
        except sqlite3.Error:
            return "칭호를 삭제할 수 없습니다. 다시 시도해 주세요."
        self.refresh()
        self._history_sync.schedule()
        return ""

    @Property("QVariantMap", notify=changed)
    def daily(self):
        return self._daily

    @Property("QVariantList", notify=changed)
    def records(self):
        return self._records

    @staticmethod
    def _summarize(records):
        total = len(records)
        completed = sum(record["completed"] for record in records)
        completion_rate = (completed * 100 + total // 2) // total if total else 0
        return {
            "total": total,
            "completed": completed,
            "completionRate": completion_rate,
        }

    @Property("QVariantList", notify=calendar_changed)
    def monthRecords(self):
        prefix = self._month.strftime("%Y-%m")
        return [record for record in self._records if record["date"].startswith(prefix)]

    @Property("QVariantList", notify=calendar_changed)
    def yearRecords(self):
        prefix = f"{self._month.year:04d}-"
        return [record for record in self._records if record["date"].startswith(prefix)]

    @Property("QVariantMap", notify=calendar_changed)
    def monthSummary(self):
        return self._summarize(self.monthRecords)

    @Property("QVariantMap", notify=calendar_changed)
    def yearSummary(self):
        return self._summarize(self.yearRecords)

    @Property("QVariantList", notify=calendar_changed)
    def yearMonths(self):
        records = self.yearRecords
        summaries = []
        for month in range(1, 13):
            prefix = f"{self._month.year:04d}-{month:02d}"
            summary = self._summarize([
                record for record in records if record["date"].startswith(prefix)
            ])
            summaries.append({"month": month, **summary})
        return summaries

    @Property(str, notify=changed)
    def error(self):
        return self._error

    @Property(str, notify=calendar_changed)
    def monthTitle(self):
        return f"{self._month.year}년 {self._month.month}월"

    @Property(str, notify=calendar_changed)
    def yearTitle(self):
        return f"{self._month.year}년"

    @Property("QVariantList", notify=calendar_changed)
    def calendarDays(self):
        days = []
        for week in calendar.Calendar().monthdayscalendar(self._month.year, self._month.month):
            for number in week:
                day = self._month.replace(day=number) if number else None
                days.append({
                    "number": number,
                    "date": day.isoformat() if day else "",
                    "today": day == self._today,
                    "completed": day in self._completed_days,
                })
        return days

    @staticmethod
    def _snapshot(record):
        return {
            "date": record.draw.date.isoformat(),
            "difficulty": record.draw.mission.difficulty,
            "content": record.draw.mission.content,
            "missionId": record.draw.mission.id,
            "missionType": record.draw.mission_type,
            "missionTypeLabel": MISSION_TYPE_LABELS[record.draw.mission_type],
            "completed": record.completed,
        }

    def _set_error(self, message):
        self._error = message
        self.changed.emit()

    @Slot()
    def refresh(self):
        current = date.today()
        if current != self._today:
            self._today = current
            self._month = current.replace(day=1)
            self._mission_type = "personal"
            self._daily = {}
            self._photo_status = ""
            self._today_draws = {}
        try:
            records = list_records()
            catalog = [
                {"missionId": entry.mission.id, "content": entry.mission.content,
                 "difficulty": entry.mission.difficulty, "active": entry.active,
                 "missionType": entry.mission_type,
                 "missionTypeLabel": MISSION_TYPE_LABELS[entry.mission_type]}
                for entry in list_catalog()
            ]
            title_definitions = list_title_definitions()
            title_catalog = [
                {**title, "metricLabel": METRIC_LABELS[title["metric"]]}
                for title in title_definitions
            ]
            earned = earned_titles(records, title_definitions)
            selected_title_id = load_selected_title()
            earned_ids = {title["id"] for title in earned}
            if selected_title_id and selected_title_id not in earned_ids:
                save_selected_title("")
                selected_title_id = ""
        except (sqlite3.Error, OSError, HistoryFormatError):
            self._set_error("미션 저장소를 열 수 없습니다. 다시 시도해 주세요.")
            self.calendar_changed.emit()
            return

        if catalog != self._catalog:
            self._catalog = catalog
            self.catalog_changed.emit()
        if title_catalog != self._title_catalog:
            self._title_catalog = title_catalog
            self.title_catalog_changed.emit()
        self._records = [self._snapshot(record) for record in records]
        self._earned_titles = earned
        self._selected_title_id = selected_title_id
        self.titles_changed.emit()
        today_key = self._today.isoformat()
        self._today_draws = {
            record["missionType"]: record
            for record in self._records
            if record["date"] == today_key
        }
        self._daily = self._today_draws.get(self._mission_type, {})
        self._completed_days = {record.draw.date for record in records if record.completed}
        self._set_error("")
        self.calendar_changed.emit()
        self.catalog_changed.emit()

    @Slot()
    def checkDate(self):
        if self._today != date.today():
            self.refresh()
            if self._team.state:
                self._team.refresh()

    @Slot(str, result=bool)
    def pick(self, difficulty):
        if self._today != date.today():
            self.refresh()
            return False
        if self._daily or difficulty not in DIFFICULTIES:
            return False
        try:
            mission = draw_mission(
                active_missions(mission_type=self._mission_type), difficulty
            )
            save_draw(DailyDraw(self._today, mission, self._mission_type))
        except (sqlite3.Error, OSError, HistoryFormatError):
            self._set_error("오늘의 미션을 저장할 수 없습니다. 다시 시도해 주세요.")
            return False
        except ValueError:
            self.refresh()
            self._set_error("이 난이도에 활성 미션이 없습니다.")
            return False
        self.refresh()
        self._history_sync.schedule()
        return bool(self._daily)

    @Slot(str, result=bool)
    def rerollToday(self, difficulty):
        if not self._admin_unlocked:
            self._set_error("관리자 인증 후 다시 뽑을 수 있어요.")
            return False
        if self._today != date.today():
            self.refresh()
            return False
        current_id = self._daily.get("missionId")
        if not current_id or self._daily.get("completed") or self._photo_verifier.busy:
            return False
        try:
            candidates = [mission for mission in active_missions(mission_type=self._mission_type)
                          if mission.id != current_id]
            mission = draw_mission(candidates, difficulty)
        except (sqlite3.Error, OSError):
            self._set_error("미션 목록을 열 수 없어요.")
            return False
        except ValueError:
            self._set_error("이 난이도에 다시 뽑을 수 있는 활성 미션이 없습니다.")
            return False
        try:
            replace_draw(DailyDraw(self._today, mission, self._mission_type), current_id)
        except (sqlite3.Error, OSError, ValueError):
            self._set_error("오늘의 미션을 바꿀 수 없어요. 기록을 다시 확인해 주세요.")
            return False
        self._photo_status = ""
        self.refresh()
        self._history_sync.schedule()
        return True

    @Slot(str)
    def registerCapture(self, path):
        expected = self._photo_verifier.capturePath()
        if path and expected and Path(path).resolve() == Path(expected).resolve():
            self._register_photo(expected, captured=True)

    @Slot(QUrl)
    def registerImage(self, url):
        if url.isLocalFile():
            self._register_photo(url.toLocalFile(), captured=False)
        elif self.mobile and url.scheme() == "content":
            self._register_photo(url.toString(QUrl.ComponentFormattingOption.FullyEncoded), captured=False)

    def _register_photo(self, path, *, captured):
        verifier = self._photo_verifier
        if verifier.busy:
            return
        try:
            if self._today == date.today() and not self._daily.get("completed"):
                draw = load_draw(self._today, mission_type=self._mission_type)
                if draw is not None and draw.mission.id == self._daily.get("missionId"):
                    self._photo_status = ""
                    verifier.prepare(draw, path, captured=captured)
                    return
            self._photo_status = "인증할 수 있는 오늘의 미션이 없어요."
        except (sqlite3.Error, OSError, HistoryFormatError):
            self._photo_status = "미션 기록을 읽을 수 없어요."
        if captured:
            verifier.discardCapture(path)
        self.changed.emit()

    @Slot(str)
    def discardCapture(self, path):
        self._photo_verifier.discardCapture(path)

    def _photo_finished(self, draw, data):
        if not data:
            self._photo_status = "이미지를 읽을 수 없어요. 사진을 다시 선택하거나 촬영해 주세요."
            self.changed.emit()
            return
        try:
            if not register_photo(draw, data):
                self._photo_status = "미션이 변경되었거나 이미 완료됐어요."
            else:
                self._photo_status = "인증샷이 저장됐어요."
                self._history_sync.schedule()
        except (sqlite3.Error, OSError, ValueError, HistoryFormatError):
            self._photo_status = "인증샷을 저장할 수 없어요. 다시 시도해 주세요."
        self.refresh()

    @Slot(str, str, result=QUrl)
    def proofImage(self, day, mission_type):
        for record in self._records:
            if record["completed"] and record["date"] == day and record["missionType"] == mission_type:
                mission = Mission(record["missionId"], record["content"], record["difficulty"])
                path = photo_path(DailyDraw(date.fromisoformat(day), mission, mission_type))
                if path.is_file():
                    return QUrl.fromLocalFile(str(path))
                break
        return QUrl()

    @Slot(int)
    def changeMonth(self, offset):
        year, month = divmod(self._month.year * 12 + self._month.month - 1 + offset, 12)
        if 1 <= year <= 9999:
            self._month = date(year, month + 1, 1)
            self.calendar_changed.emit()

    @Slot(int)
    def changeYear(self, offset):
        year = self._month.year + offset
        if 1 <= year <= 9999:
            self._month = date(year, self._month.month, 1)
            self.calendar_changed.emit()

    @Slot(int)
    def selectMonth(self, month):
        if 1 <= month <= 12:
            self._month = date(self._month.year, month, 1)
            self.calendar_changed.emit()


def create_window(controller):
    engine = QQmlApplicationEngine()
    if controller.parent() is None:
        controller.setParent(engine)
    engine.setInitialProperties({"controller": controller})
    engine.load(Path(__file__).with_name("Main.qml"))
    return engine


def main():
    application = QGuiApplication.instance() or QGuiApplication(sys.argv)
    QQuickStyle.setStyle("Basic")
    controller = MissionController()
    engine = create_window(controller)
    if not engine.rootObjects():
        return 1
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        from windows_updater import signal_windows_update_ready

        signal_windows_update_ready()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())

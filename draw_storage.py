import sqlite3
import sys
from tempfile import NamedTemporaryFile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from mission_history import HistoryFormatError, MissionStore
from missions import MISSION_TYPES, MISSIONS, Mission
from sync_protocol import SyncRecord


def _application_directory() -> Path:
    if sys.platform == "android":
        from PySide6.QtCore import QStandardPaths

        location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        if not location:
            raise RuntimeError("안드로이드 앱 저장 공간을 찾을 수 없습니다.")
        directory = Path(location)
        directory.mkdir(parents=True, exist_ok=True)
        return directory
    return Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


APP_DIRECTORY = _application_directory()
DEFAULT_DB_PATH = APP_DIRECTORY / "daily_missions.sqlite3"
DEFAULT_HISTORY_NAME = "mission_data.json"


@dataclass(frozen=True)
class DailyDraw:
    date: date
    mission: Mission
    mission_type: str = "personal"

    def __post_init__(self):
        if self.mission_type not in MISSION_TYPES:
            raise ValueError("미션 종류를 선택해 주세요.")


@dataclass(frozen=True)
class MissionRecord:
    draw: DailyDraw
    completed: bool


@contextmanager
def open_database(db_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(db_path)) as connection, connection:
        yield connection


def _legacy_records(connection: sqlite3.Connection) -> dict:
    tables = {name for name, in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('daily_draws', 'mission_completions')"
    )}
    if "daily_draws" not in tables:
        return {}

    selection = "SELECT d.draw_date, d.mission_id, d.content, d.difficulty"
    if "mission_completions" in tables:
        rows = connection.execute(
            selection + ", c.draw_date IS NOT NULL FROM daily_draws AS d "
            "LEFT JOIN mission_completions AS c ON c.draw_date = d.draw_date"
        )
    else:
        rows = connection.execute(selection + ", 0 FROM daily_draws AS d")
    return {
        day: {"mission_id": mission_id, "mission": content, "difficulty": difficulty, "completed": bool(completed)}
        for day, mission_id, content, difficulty, completed in rows
    }


@contextmanager
def _open_history(db_path: Path) -> Iterator[tuple[MissionStore, sqlite3.Connection]]:
    db_path = Path(db_path)
    history_path = (db_path.with_name(DEFAULT_HISTORY_NAME) if db_path.name == DEFAULT_DB_PATH.name
                    else db_path.with_suffix(".json"))
    with open_database(db_path) as connection:
        # Serialize JSON read/modify/write across the desktop and CLI processes.
        connection.execute("BEGIN IMMEDIATE")
        store = MissionStore(history_path)
        connection.execute("CREATE TABLE IF NOT EXISTS history_migration (source TEXT PRIMARY KEY)")
        migrated = connection.execute("SELECT 1 FROM history_migration WHERE source = 'sqlite'").fetchone()
        if not migrated:
            store.merge_legacy(_legacy_records(connection))
            connection.execute("INSERT INTO history_migration (source) VALUES ('sqlite')")
        yield store, connection


_BASIC_BY_CONTENT = {mission.content: mission for mission in MISSIONS}


def _draw_from_record(day: date, record: dict) -> DailyDraw:
    basic = _BASIC_BY_CONTENT.get(record["mission"])
    mission_id = record.get("mission_id") or (basic.id if basic else f"history-{day.isoformat()}")
    difficulty = record.get("difficulty") or (basic.difficulty if basic else "")
    mission_type = record.get("mission_type", "personal")
    if mission_type not in MISSION_TYPES:
        raise HistoryFormatError("기록 파일에 올바르지 않은 미션 데이터가 있습니다.")
    return DailyDraw(day, Mission(mission_id, record["mission"], difficulty), mission_type)


def load_draw(
    day: date,
    db_path: Path = DEFAULT_DB_PATH,
    mission_type: str = "personal",
) -> DailyDraw | None:
    with _open_history(db_path) as (store, _):
        record = store.records.get(day.isoformat(), {}).get(mission_type)
        return _draw_from_record(day, record) if record is not None else None


def save_draw(draw: DailyDraw, db_path: Path = DEFAULT_DB_PATH) -> DailyDraw:
    with _open_history(db_path) as (store, _):
        record = store.get_daily_mission(draw.date, {
            "mission": draw.mission.content,
            "completed": False,
            "mission_id": draw.mission.id,
            "difficulty": draw.mission.difficulty,
            "mission_type": draw.mission_type,
        })
        return _draw_from_record(draw.date, record)


def replace_draw(
    draw: DailyDraw,
    expected_mission_id: str,
    db_path: Path = DEFAULT_DB_PATH,
) -> None:
    with _open_history(db_path) as (store, _):
        day_key = draw.date.isoformat()
        current = store.records.get(day_key, {}).get(draw.mission_type)
        if current is None or _draw_from_record(draw.date, current).mission.id != expected_mission_id:
            raise ValueError("오늘의 미션 기록이 변경되었습니다.")
        store.replace_daily_mission(draw.date, {
            "mission": draw.mission.content,
            "completed": False,
            "mission_id": draw.mission.id,
            "difficulty": draw.mission.difficulty,
            "mission_type": draw.mission_type,
        })


def list_records(db_path: Path = DEFAULT_DB_PATH) -> list[MissionRecord]:
    with _open_history(db_path) as (store, _):
        return [
            MissionRecord(_draw_from_record(date.fromisoformat(day), record), record["completed"])
            for day, daily_records in sorted(store.records.items(), reverse=True)
            for record in daily_records.values()
        ]


def mark_completed(draw: DailyDraw, db_path: Path = DEFAULT_DB_PATH) -> bool:
    with _open_history(db_path) as (store, _):
        record = store.records.get(draw.date.isoformat(), {}).get(draw.mission_type)
        if record is None or _draw_from_record(draw.date, record) != draw:
            return False
        store.complete(draw.date, draw.mission_type)
        return True


def photo_path(draw, db_path=DEFAULT_DB_PATH):
    record = SyncRecord(draw.date.isoformat(), draw.mission_type, draw.mission.id,
                        draw.mission.content, draw.mission.difficulty, True)
    directory = Path(db_path).with_suffix(".photos")
    return directory / f"{record.date}-{record.mission_type}-{record.identity}.jpg"


def register_photo(draw, data, db_path=DEFAULT_DB_PATH):
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("Invalid JPEG proof.")
    with _open_history(db_path) as (store, _):
        record = store.records.get(draw.date.isoformat(), {}).get(draw.mission_type)
        if record is None or record["completed"] or _draw_from_record(draw.date, record) != draw:
            return False
        target = photo_path(draw, db_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as image:
            temporary = Path(image.name)
        try:
            temporary.write_bytes(data)
            temporary.replace(target)
            try:
                store.complete(draw.date, draw.mission_type)
            except (OSError, HistoryFormatError):
                target.unlink(missing_ok=True)
                raise
        finally:
            temporary.unlink(missing_ok=True)
        return True


def _sync_record(day, record):
    draw = _draw_from_record(date.fromisoformat(day), record)
    return SyncRecord(day, draw.mission_type, draw.mission.id, draw.mission.content,
                      draw.mission.difficulty, record["completed"])


def _ensure_sync_anchors(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS sync_anchors (
            profile TEXT NOT NULL,
            day TEXT NOT NULL,
            mission_type TEXT NOT NULL,
            identity TEXT NOT NULL,
            PRIMARY KEY (profile, day, mission_type)
        )
    """)


def prepare_history_sync(profile, db_path=DEFAULT_DB_PATH):
    with _open_history(db_path) as (store, connection):
        _ensure_sync_anchors(connection)
        anchors = {(day, kind): identity for day, kind, identity in connection.execute(
            "SELECT day, mission_type, identity FROM sync_anchors WHERE profile = ?", (profile,)
        )}
        rows = {
            (day, kind): _sync_record(day, record)
            for day, daily in store.records.items() for kind, record in daily.items()
        }
    payload = []
    for key, row in rows.items():
        entry = row.as_payload()
        if key in anchors and row.identity != anchors[key]:
            entry["base"] = anchors[key]
        payload.append(entry)
    return rows, {"records": payload}


def apply_history_sync(profile, sent, remote_rows, db_path=DEFAULT_DB_PATH):
    updates, conflicts, anchors = {}, [], []
    pending = False
    with _open_history(db_path) as (store, connection):
        _ensure_sync_anchors(connection)
        for key, remote in remote_rows.items():
            day, kind = key
            raw = store.records.get(day, {}).get(kind)
            current = _sync_record(day, raw) if raw is not None else None
            original = sent.get(key)
            if current != original and current != remote:
                # Preserve local changes made while this request was in flight.
                pending = True
                if original is not None and original.identity == remote.identity and not remote.completed:
                    anchors.append((profile, *key, remote.identity))
                continue
            anchors.append((profile, *key, remote.identity))
            if current == remote:
                continue
            if current is not None and current.identity != remote.identity:
                conflicts.append({"date": day, "record": raw})
            entry = remote.as_payload()
            entry.pop("date")
            updates[key] = entry
        store.apply_sync(updates, conflicts)
        connection.executemany("INSERT OR REPLACE INTO sync_anchors VALUES (?, ?, ?, ?)", anchors)
    return bool(updates), pending, bool(conflicts)

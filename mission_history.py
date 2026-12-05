"""Date-based JSON history adapted from GeonJun-Park's MissionStore."""

import json
from datetime import date
from pathlib import Path

from missions import MISSION_TYPES


class HistoryFormatError(ValueError):
    pass


class MissionStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            with self.path.open("r", encoding="utf-8") as file:
                self.records = json.load(file)
        except FileNotFoundError:
            self.records = {}
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise HistoryFormatError("기록 파일을 읽을 수 없습니다.") from error
        self._validate_records()

    def _validate_records(self):
        if not isinstance(self.records, dict):
            raise HistoryFormatError("기록 파일의 형식이 올바르지 않습니다.")
        normalized_records = {}
        changed = False
        for day, daily_records in self.records.items():
            try:
                valid_day = date.fromisoformat(day).isoformat() == day
            except (TypeError, ValueError):
                valid_day = False
            if not valid_day or not isinstance(daily_records, dict) or not daily_records:
                raise HistoryFormatError("기록 파일에 올바르지 않은 미션 데이터가 있습니다.")

            if "mission" in daily_records:
                mission_type = daily_records.get("mission_type", "personal")
                if mission_type not in MISSION_TYPES:
                    raise HistoryFormatError("기록 파일에 올바르지 않은 미션 데이터가 있습니다.")
                daily_records = {mission_type: daily_records}
                changed = True

            normalized_daily_records = {}
            for mission_type, record in daily_records.items():
                if (
                    mission_type not in MISSION_TYPES
                    or not isinstance(record, dict)
                    or not isinstance(record.get("mission"), str)
                    or not isinstance(record.get("completed"), bool)
                    or any(key in record and not isinstance(record[key], str)
                           for key in ("mission_id", "difficulty", "mission_type"))
                    or record.get("mission_type", mission_type) != mission_type
                ):
                    raise HistoryFormatError("기록 파일에 올바르지 않은 미션 데이터가 있습니다.")
                normalized_record = {**record, "mission_type": mission_type}
                if normalized_record != record:
                    changed = True
                normalized_daily_records[mission_type] = normalized_record
            normalized_records[day] = normalized_daily_records

        if normalized_records != self.records:
            changed = True
        self.records = normalized_records
        if changed:
            self._save()

    def get_daily_mission(self, day: date, new_record: dict) -> dict:
        day_key = day.isoformat()
        mission_type = new_record.get("mission_type", "personal")
        daily_records = self.records.setdefault(day_key, {})
        if mission_type not in daily_records:
            daily_records[mission_type] = new_record
            try:
                self._save()
            except OSError:
                del daily_records[mission_type]
                if not daily_records:
                    del self.records[day_key]
                raise
        return daily_records[mission_type]

    def replace_daily_mission(self, day: date, new_record: dict):
        day_key = day.isoformat()
        mission_type = new_record.get("mission_type", "personal")
        previous_records = {
            key: dict(records) for key, records in self.records.items()
        }
        daily_records = self.records.setdefault(day_key, {})
        daily_records[mission_type] = new_record
        try:
            self._validate_records()
            self._save()
        except (HistoryFormatError, OSError):
            self.records = previous_records
            raise

    def complete(self, day: date, mission_type: str = "personal"):
        record = self.records.get(day.isoformat(), {}).get(mission_type)
        if record is None or record["completed"]:
            return

        record["completed"] = True
        try:
            self._save()
        except OSError:
            record["completed"] = False
            raise

    def merge_legacy(self, records):
        merged = dict(self.records)
        for day, old_record in records.items():
            old_type = old_record.get("mission_type", "personal")
            old = {**old_record, "mission_type": old_type}
            daily_records = dict(merged.get(day, {}))
            current = daily_records.get(old_type)
            if current is None:
                daily_records[old_type] = old
                merged[day] = daily_records
            elif current["mission"] == old["mission"]:
                daily_records[old_type] = {
                    **old, **current,
                    "completed": old["completed"] or current["completed"],
                }
                merged[day] = daily_records

        if merged != self.records:
            original = self.records
            self.records = merged
            try:
                self._save()
            except OSError:
                self.records = original
                raise

    def apply_sync(self, updates, conflicts):
        if not updates:
            return
        if conflicts:
            path = self.path.with_suffix(".sync-conflicts.json")
            try:
                with path.open("r", encoding="utf-8") as file:
                    backup = json.load(file)
            except FileNotFoundError:
                backup = []
            if not isinstance(backup, list):
                raise HistoryFormatError("동기화 충돌 백업을 읽을 수 없습니다.")
            backup.extend(record for record in conflicts if record not in backup)
            self._write(path, backup)
        for (day, mission_type), record in updates.items():
            self.records.setdefault(day, {})[mission_type] = record
        self._save()

    def _save(self):
        self._write(self.path, self.records)

    @staticmethod
    def _write(path, records):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(records, file, ensure_ascii=False, indent=2)
        temporary_path.replace(path)

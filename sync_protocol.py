"""Wire format shared by the app and the mission history service."""

from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
import json
import re

from missions import DIFFICULTIES, MISSION_TYPES


SYNC_PATH = "/sync/v1"
TEAM_PATH = "/sync/v1/team"
MAX_SYNC_BYTES = 12 * 1024 * 1024
MAX_TEAM_RESPONSE = 256 * 1024
MAX_RECORDS = 5_000
CODE = re.compile(r"[A-Za-z0-9_-]{32,86}")
FINGERPRINT = re.compile(r"[0-9a-f]{64}")
MAX_TITLES = 500
MAX_MISSIONS = 1_000
TITLE_FIELDS = ("definitions", "selected")
TITLE_METRICS = {"total", "streak", "hard", "monthly"}


def valid_code(code):
    return isinstance(code, str) and CODE.fullmatch(code) is not None


def code_fingerprint(code):
    return sha256(code.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class SyncRecord:
    date: str
    mission_type: str
    mission_id: str
    mission: str
    difficulty: str
    completed: bool

    @property
    def key(self):
        return self.date, self.mission_type

    @property
    def identity(self):
        return sha256(encode([self.mission_id, self.mission, self.difficulty])).hexdigest()

    def as_payload(self):
        return asdict(self)


def encode(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def title_fingerprint(value):
    return sha256(encode(value)).hexdigest()


def parse_catalog(payload, *, allow_base=False):
    catalog = payload.get("catalog")
    if catalog is None:
        return None, {}
    if not isinstance(catalog, dict):
        raise ValueError("Invalid mission catalog.")
    entries, bases = catalog.get("entries"), catalog.get("base", {})
    if (not isinstance(entries, list) or len(entries) > MAX_MISSIONS
            or not isinstance(bases, dict) or len(bases) > MAX_MISSIONS or (bases and not allow_base)
            or any(not isinstance(key, str) or not 1 <= len(key) <= 160 or not isinstance(value, str)
                   or not FINGERPRINT.fullmatch(value) for key, value in bases.items())):
        raise ValueError("Invalid mission catalog.")
    normalized, names = {}, set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid catalog entry.")
        mission_id, content = entry.get("id"), entry.get("content")
        difficulty, kind, active = entry.get("difficulty"), entry.get("missionType"), entry.get("active")
        if (not isinstance(mission_id, str) or not 1 <= len(mission_id) <= 160 or mission_id in normalized
                or not isinstance(content, str) or not 1 <= len(content) <= 120 or not content.strip()
                or "\0" in content or "\0" in mission_id
                or difficulty not in DIFFICULTIES or kind not in MISSION_TYPES or not isinstance(active, bool)):
            raise ValueError("Invalid catalog entry.")
        name = " ".join(content.split()).casefold()
        if name in names:
            raise ValueError("Duplicate mission content.")
        names.add(name)
        normalized[mission_id] = {"id": mission_id, "content": content, "difficulty": difficulty,
                                  "active": active, "missionType": kind}
    return normalized, bases


def parse_title_state(payload, *, allow_base=False):
    state = payload.get("titleState")
    if state is None:
        return None, {}
    if not isinstance(state, dict):
        raise ValueError("Invalid title state.")
    definitions, selected = state.get("definitions"), state.get("selected")
    bases = state.get("base", {})
    if (not isinstance(definitions, list) or len(definitions) > MAX_TITLES
            or not isinstance(selected, str) or len(selected) > 160
            or not isinstance(bases, dict) or (bases and not allow_base)
            or any(key not in TITLE_FIELDS or not isinstance(value, str) or not FINGERPRINT.fullmatch(value)
                   for key, value in bases.items())):
        raise ValueError("Invalid synced titles.")
    ids, names, normalized = set(), set(), []
    for title in definitions:
        if not isinstance(title, dict):
            raise ValueError("Invalid title definition.")
        title_id, name = title.get("id"), title.get("name")
        description, metric, threshold = title.get("description"), title.get("metric"), title.get("threshold")
        if (not isinstance(title_id, str) or not 1 <= len(title_id) <= 160 or title_id in ids
                or not isinstance(name, str) or not 1 <= len(name) <= 40 or not name.strip()
                or name.casefold() in names or not isinstance(description, str) or len(description) > 120
                or not isinstance(metric, str) or metric not in TITLE_METRICS or type(threshold) is not int
                or not 1 <= threshold <= (31 if metric == "monthly" else 100_000)):
            raise ValueError("Invalid title definition.")
        ids.add(title_id)
        names.add(name.casefold())
        normalized.append({"id": title_id, "name": name, "description": description,
                           "metric": metric, "threshold": threshold})
    if selected and selected not in ids:
        raise ValueError("The selected title is missing from the title catalog.")
    return {"definitions": normalized, "selected": selected}, bases


def parse_snapshot(payload, *, allow_base=False):
    entries = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or len(entries) > MAX_RECORDS:
        raise ValueError("Invalid sync snapshot.")
    records, bases = {}, {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid sync record.")
        day = entry.get("date")
        mission_type = entry.get("mission_type")
        mission_id, mission = entry.get("mission_id"), entry.get("mission")
        difficulty, completed = entry.get("difficulty"), entry.get("completed")
        base = entry.get("base")
        if (
            not isinstance(day, str) or len(day) != 10 or date.fromisoformat(day).isoformat() != day
            or mission_type not in MISSION_TYPES
            or not isinstance(mission_id, str) or not 1 <= len(mission_id) <= 160
            or not isinstance(mission, str) or not 1 <= len(mission) <= 512
            or difficulty not in (*DIFFICULTIES, "")
            or not isinstance(completed, bool)
            or (base is not None and (not allow_base or not isinstance(base, str) or not FINGERPRINT.fullmatch(base)))
        ):
            raise ValueError("Invalid sync record.")
        record = SyncRecord(day, mission_type, mission_id, mission, difficulty, completed)
        if record.key in records:
            raise ValueError("Duplicate sync record.")
        records[record.key] = record
        if base is not None:
            bases[record.key] = base
    # Validate that text is encodable before applying or storing any record.
    encode(payload)
    return records, bases

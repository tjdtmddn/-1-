from contextlib import contextmanager
from dataclasses import dataclass
import json
from uuid import uuid4

from draw_storage import DEFAULT_DB_PATH, open_database
from missions import DIFFICULTIES, MISSION_TYPES, MISSIONS, TEAM_MISSIONS, Mission
from sync_protocol import title_fingerprint


@dataclass(frozen=True)
class CatalogEntry:
    mission: Mission
    active: bool
    mission_type: str = "personal"


def _catalog_exists(connection):
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'mission_catalog'"
    ).fetchone() is not None


@contextmanager
def _open_catalog(db_path, *, write=False):
    with open_database(db_path) as connection:
        if write:
            connection.execute("BEGIN IMMEDIATE")
        if not _catalog_exists(connection):
            # Seed only when this database first gets a catalog, even after all rows are deleted.
            if not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
            if not _catalog_exists(connection):
                connection.execute("""
                    CREATE TABLE mission_catalog (
                        position INTEGER PRIMARY KEY,
                        mission_id TEXT UNIQUE NOT NULL,
                        content TEXT NOT NULL,
                        difficulty TEXT NOT NULL,
                        active INTEGER NOT NULL CHECK (active IN (0, 1)),
                        mission_type TEXT NOT NULL DEFAULT 'personal'
                            CHECK (mission_type IN ('personal', 'team'))
                    )
                """)
                connection.executemany(
                    "INSERT INTO mission_catalog (mission_id, content, difficulty, active) VALUES (?, ?, ?, 1)",
                    ((mission.id, mission.content, mission.difficulty) for mission in MISSIONS),
                )

        columns = {
            column[1] for column in connection.execute("PRAGMA table_info(mission_catalog)")
        }
        if "mission_type" not in columns:
            connection.execute(
                "ALTER TABLE mission_catalog ADD COLUMN mission_type TEXT NOT NULL "
                "DEFAULT 'personal' CHECK (mission_type IN ('personal', 'team'))"
            )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS mission_catalog_sync (
                name TEXT PRIMARY KEY,
                completed INTEGER NOT NULL CHECK (completed IN (0, 1))
            )
        """)
        synced = connection.execute(
            "SELECT completed FROM mission_catalog_sync WHERE name = 'basic-missions-v1'"
        ).fetchone()
        if synced is None:
            next_position = connection.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM mission_catalog"
            ).fetchone()[0]
            for mission in MISSIONS:
                exists = connection.execute(
                    "SELECT 1 FROM mission_catalog WHERE mission_id = ?",
                    (mission.id,),
                ).fetchone()
                if exists is None:
                    connection.execute(
                        "INSERT INTO mission_catalog (position, mission_id, content, difficulty, active) "
                        "VALUES (?, ?, ?, ?, 1)",
                        (next_position, mission.id, mission.content, mission.difficulty),
                    )
                    next_position += 1
            connection.execute(
                "INSERT INTO mission_catalog_sync (name, completed) VALUES ('basic-missions-v1', 1)"
            )

        team_synced = connection.execute(
            "SELECT completed FROM mission_catalog_sync WHERE name = 'team-missions-v1'"
        ).fetchone()
        if team_synced is None:
            next_position = connection.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM mission_catalog"
            ).fetchone()[0]
            for mission in TEAM_MISSIONS:
                exists = connection.execute(
                    "SELECT 1 FROM mission_catalog WHERE mission_id = ?",
                    (mission.id,),
                ).fetchone()
                if exists is None:
                    connection.execute(
                        "INSERT INTO mission_catalog "
                        "(position, mission_id, content, difficulty, active, mission_type) "
                        "VALUES (?, ?, ?, ?, 1, 'team')",
                        (
                            next_position,
                            mission.id,
                            mission.content,
                            mission.difficulty,
                        ),
                    )
                    next_position += 1
            connection.execute(
                "INSERT INTO mission_catalog_sync (name, completed) VALUES ('team-missions-v1', 1)"
            )
        yield connection


def list_catalog(db_path=DEFAULT_DB_PATH):
    with _open_catalog(db_path) as connection:
        rows = connection.execute(
            "SELECT mission_id, content, difficulty, active, mission_type "
            "FROM mission_catalog ORDER BY position"
        ).fetchall()
    return [
        CatalogEntry(Mission(mission_id, content, difficulty), bool(active), mission_type)
        for mission_id, content, difficulty, active, mission_type in rows
    ]


def active_missions(db_path=DEFAULT_DB_PATH, mission_type="personal"):
    if mission_type not in MISSION_TYPES:
        raise ValueError("미션 종류를 선택해 주세요.")
    return [
        entry.mission for entry in list_catalog(db_path)
        if entry.active and entry.mission_type == mission_type
    ]


def save_mission(
    content,
    difficulty,
    active=True,
    mission_id="",
    db_path=DEFAULT_DB_PATH,
    mission_type="personal",
):
    content = " ".join(content.split())
    if not 1 <= len(content) <= 120:
        raise ValueError("미션 내용은 1~120자로 입력해 주세요.")
    if difficulty not in DIFFICULTIES:
        raise ValueError("난이도를 선택해 주세요.")
    if mission_type not in MISSION_TYPES:
        raise ValueError("미션 종류를 선택해 주세요.")

    with _open_catalog(db_path, write=True) as connection:
        normalized_content = content.casefold()
        for row in connection.execute(
            "SELECT mission_id, content FROM mission_catalog"
        ).fetchall():
            existing_id, existing_content = row
            if existing_id != mission_id:
                normalized_existing = " ".join(existing_content.split()).casefold()
                if normalized_existing == normalized_content:
                    raise ValueError("같은 내용의 미션이 이미 있습니다.")

        if mission_id:
            updated = connection.execute(
                "UPDATE mission_catalog SET content = ?, difficulty = ?, active = ?, mission_type = ? "
                "WHERE mission_id = ?",
                (content, difficulty, active, mission_type, mission_id),
            )
            if updated.rowcount == 0:
                raise ValueError("이미 삭제된 미션입니다.")
        else:
            mission_id = f"user-{uuid4().hex}"
            connection.execute(
                "INSERT INTO mission_catalog (content, difficulty, active, mission_id, mission_type) "
                "VALUES (?, ?, ?, ?, ?)",
                (content, difficulty, active, mission_id, mission_type),
            )
    return mission_id


def delete_mission(mission_id, db_path=DEFAULT_DB_PATH):
    with _open_catalog(db_path, write=True) as connection:
        connection.execute("DELETE FROM mission_catalog WHERE mission_id = ?", (mission_id,))


def _catalog_sync_state(connection, profile):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS catalog_sync_anchors (
            profile TEXT NOT NULL,
            mission_id TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            PRIMARY KEY (profile, mission_id)
        )
    """)
    entries = {
        mission_id: {"id": mission_id, "content": content, "difficulty": difficulty,
                     "active": bool(active), "missionType": kind}
        for mission_id, content, difficulty, active, kind in connection.execute(
            "SELECT mission_id, content, difficulty, active, mission_type FROM mission_catalog ORDER BY position"
        )
    }
    anchors = dict(connection.execute(
        "SELECT mission_id, fingerprint FROM catalog_sync_anchors WHERE profile = ?", (profile,)
    ))
    return entries, anchors


def prepare_catalog_sync(profile, db_path=DEFAULT_DB_PATH):
    with _open_catalog(db_path, write=True) as connection:
        entries, anchors = _catalog_sync_state(connection, profile)
    bases = {key: anchor for key, anchor in anchors.items()
             if key not in entries or title_fingerprint(entries[key]) != anchor}
    return entries, {"entries": list(entries.values()), "base": bases}


def apply_catalog_sync(profile, sent, remote, db_path=DEFAULT_DB_PATH):
    with _open_catalog(db_path, write=True) as connection:
        current, anchors = _catalog_sync_state(connection, profile)
        if current != sent and current != remote:
            # A local edit made while the server was replying goes in the next exchange.
            acknowledged = [entry for key, entry in remote.items() if entry == sent.get(key)]
            connection.executemany("INSERT OR REPLACE INTO catalog_sync_anchors VALUES (?, ?, ?)",
                                   ((profile, entry["id"], title_fingerprint(entry)) for entry in acknowledged))
            return False, True, False

        overwritten = [entry for key, entry in current.items() if remote.get(key) != entry
                       and anchors.get(key) != title_fingerprint(entry)]
        if overwritten:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS catalog_sync_conflicts (
                    profile TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    mission TEXT NOT NULL,
                    PRIMARY KEY (profile, fingerprint)
                )
            """)
            connection.executemany("INSERT OR IGNORE INTO catalog_sync_conflicts VALUES (?, ?, ?)",
                                   ((profile, title_fingerprint(entry), json.dumps(entry, ensure_ascii=False))
                                    for entry in overwritten))
        if current != remote:
            connection.execute("DELETE FROM mission_catalog")
            connection.executemany(
                "INSERT INTO mission_catalog (position, mission_id, content, difficulty, active, mission_type) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ((position, row["id"], row["content"], row["difficulty"], int(row["active"]), row["missionType"])
                 for position, row in enumerate(remote.values(), 1)),
            )
        connection.execute("DELETE FROM catalog_sync_anchors WHERE profile = ?", (profile,))
        connection.executemany("INSERT INTO catalog_sync_anchors VALUES (?, ?, ?)",
                               ((profile, key, title_fingerprint(entry)) for key, entry in remote.items()))
    return current != remote, False, bool(overwritten)

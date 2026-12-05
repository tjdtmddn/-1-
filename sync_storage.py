"""Transactional storage for local and hosted mission synchronization."""

from contextlib import closing, contextmanager
from dataclasses import replace
import json
from pathlib import Path
import sqlite3

from missions import MISSIONS, TEAM_MISSIONS
from sync_protocol import MAX_MISSIONS, MAX_RECORDS, TITLE_FIELDS, SyncRecord, title_fingerprint


class SyncStorage:
    def __init__(self, path=None, *, database_url=None):
        self.path = Path(path) if path is not None else None
        self.database_url = database_url
        with self._transaction() as connection:
            connection("""
                CREATE TABLE IF NOT EXISTS sync_history (
                    profile TEXT NOT NULL,
                    day TEXT NOT NULL,
                    mission_type TEXT NOT NULL,
                    mission_id TEXT NOT NULL,
                    mission TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    completed INTEGER NOT NULL,
                    PRIMARY KEY (profile, day, mission_type)
                )
            """)
            connection("""
                CREATE TABLE IF NOT EXISTS sync_title_state (
                    profile TEXT PRIMARY KEY,
                    snapshot TEXT NOT NULL
                )
            """)
            connection("""
                CREATE TABLE IF NOT EXISTS sync_mission_catalog (
                    profile TEXT PRIMARY KEY,
                    entries TEXT NOT NULL,
                    removed TEXT NOT NULL
                )
            """)

    def prepare_photo_registration(self):
        with self._transaction() as execute:
            execute("""
                CREATE TABLE IF NOT EXISTS photo_registration (
                    invite TEXT PRIMARY KEY,
                    device TEXT NOT NULL UNIQUE
                )
            """)

    def register_photo_device(self, invite, device):
        with self._transaction(invite) as execute:
            execute("INSERT INTO photo_registration (invite, device) VALUES (?, ?) ON CONFLICT DO NOTHING",
                    (invite, device))
            row = execute("SELECT device FROM photo_registration WHERE invite = ?", (invite,)).fetchone()
            return row is not None and row[0] == device

    def photo_device_invite(self, device):
        with self._transaction(device) as execute:
            row = execute("SELECT invite FROM photo_registration WHERE device = ?", (device,)).fetchone()
            return row[0] if row else ""

    @contextmanager
    def _transaction(self, profile=None):
        if self.database_url:
            import psycopg

            try:
                with psycopg.connect(self.database_url, connect_timeout=10,
                                     options="-c statement_timeout=10000") as connection:
                    # Lock the profile for the entire history and title exchange.
                    if profile is None:
                        connection.execute("SELECT pg_advisory_xact_lock(21746, 1)")
                    else:
                        connection.execute("SELECT pg_advisory_xact_lock(21746, hashtext(%s))", (profile,))
                    yield lambda query, args=(): connection.execute(query.replace("?", "%s"), args)
            except psycopg.Error as error:
                raise OSError("PostgreSQL history storage is unavailable.") from error
            return
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            yield connection.execute

    def exchange(self, profile, records, bases, titles=None, title_bases=None, catalog=None, catalog_bases=None):
        with self._transaction(profile) as execute:
            stored = {
                (day, kind): SyncRecord(day, kind, mission_id, mission, difficulty, bool(completed))
                for day, kind, mission_id, mission, difficulty, completed in execute(
                    "SELECT day, mission_type, mission_id, mission, difficulty, completed FROM sync_history "
                    "WHERE profile = ? ORDER BY day DESC, mission_type", (profile,)
                )
            }
            if len(stored.keys() | records.keys()) > MAX_RECORDS:
                raise ValueError("Sync history limit reached.")
            for key, candidate in records.items():
                current = stored.get(key)
                if current is None:
                    accepted = candidate
                elif current.identity == candidate.identity:
                    accepted = replace(current, completed=current.completed or candidate.completed)
                elif not current.completed and bases.get(key) == current.identity:
                    accepted = candidate
                else:
                    continue
                if accepted != current:
                    execute(
                        "INSERT INTO sync_history VALUES (?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT (profile, day, mission_type) DO UPDATE SET "
                        "mission_id = excluded.mission_id, mission = excluded.mission, "
                        "difficulty = excluded.difficulty, completed = excluded.completed",
                        (profile, *key, accepted.mission_id, accepted.mission, accepted.difficulty, int(accepted.completed)),
                    )
                    stored[key] = accepted
            result = {"records": [record.as_payload() for record in stored.values()]}
            if titles is not None:
                result["titleState"] = self._exchange_titles(execute, profile, titles, title_bases or {})
            if catalog is not None:
                result["catalog"] = {"entries": list(self._exchange_catalog(
                    execute, profile, catalog, catalog_bases or {}
                ).values())}
            return result

    @staticmethod
    def _exchange_catalog(execute, profile, catalog, bases):
        row = execute("SELECT entries, removed FROM sync_mission_catalog WHERE profile = ?", (profile,)).fetchone()
        original = json.loads(row[0]) if row else {}
        removed = (set(json.loads(row[1])) if row else
                   {mission.id for mission in (*MISSIONS, *TEAM_MISSIONS)} - catalog.keys())
        original_removed = set(removed)
        merged = dict(original)
        for mission_id in bases.keys() - catalog.keys():
            previous = merged.get(mission_id)
            if previous is not None and bases[mission_id] == title_fingerprint(previous):
                merged.pop(mission_id)
                removed.add(mission_id)

        def content_key(entry):
            return " ".join(entry["content"].split()).casefold()

        owners = {content_key(entry): mission_id for mission_id, entry in merged.items()}
        for mission_id, candidate in catalog.items():
            previous = merged.get(mission_id)
            if candidate == previous or mission_id in removed:
                continue
            if previous is not None and bases.get(mission_id) != title_fingerprint(previous):
                continue
            candidate_name = content_key(candidate)
            if owners.get(candidate_name, mission_id) != mission_id:
                continue
            if previous is not None:
                owners.pop(content_key(previous))
            owners[candidate_name] = mission_id
            merged[mission_id] = candidate
        if len(merged) > MAX_MISSIONS:
            raise ValueError("Mission catalog limit reached.")
        if row is None or merged != original or removed != original_removed:
            execute(
                "INSERT INTO sync_mission_catalog (profile, entries, removed) VALUES (?, ?, ?) "
                "ON CONFLICT (profile) DO UPDATE SET entries = excluded.entries, removed = excluded.removed",
                (profile, json.dumps(merged, ensure_ascii=False), json.dumps(sorted(removed))),
            )
        return merged

    @staticmethod
    def _exchange_titles(execute, profile, titles, bases):
        row = execute("SELECT snapshot FROM sync_title_state WHERE profile = ?", (profile,)).fetchone()
        current = json.loads(row[0]) if row else None
        merged = dict(current if current is not None else titles)
        if current is not None:
            for field in TITLE_FIELDS:
                if bases.get(field) == title_fingerprint(current[field]):
                    merged[field] = titles[field]
        if merged["selected"] not in {title["id"] for title in merged["definitions"]}:
            merged["selected"] = ""
        if merged != current:
            execute(
                "INSERT INTO sync_title_state (profile, snapshot) VALUES (?, ?) "
                "ON CONFLICT (profile) DO UPDATE SET snapshot = excluded.snapshot",
                (profile, json.dumps(merged, ensure_ascii=False)),
            )
        return merged

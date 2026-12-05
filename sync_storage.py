"""Transactional storage for local and hosted mission synchronization."""

from contextlib import closing, contextmanager
from dataclasses import replace
import json
from pathlib import Path
import sqlite3

from sync_protocol import MAX_RECORDS, TITLE_FIELDS, SyncRecord, title_fingerprint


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

    def exchange(self, profile, records, bases, titles=None, title_bases=None):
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
            return result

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

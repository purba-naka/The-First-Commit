from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .clock import Clock, SystemClock
from .models import Event, ProviderResult, RunManifest, Source, WorldState

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    body TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkpoints (day INTEGER PRIMARY KEY, log_seq INTEGER NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS journal (decision_id TEXT PRIMARY KEY, source TEXT NOT NULL, result TEXT);
"""


class EventConflict(Exception):
    pass


class RunStore:
    def __init__(self, path: Path | str, clock: Clock | None = None):
        self._clock = clock or SystemClock()
        self.path = None if str(path) == ":memory:" else Path(path)
        self._db = sqlite3.connect(str(path), isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._commit()
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _commit(self) -> None:
        self._db.execute("COMMIT")

    def _get(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _set(self, key: str, value: str) -> None:
        self._db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))

    def initialize(self, manifest: RunManifest, state: WorldState) -> None:
        with self._transaction():
            self._set("manifest", manifest.model_dump_json())
            self._insert_checkpoint(state)

    def manifest(self) -> RunManifest:
        body = self._get("manifest")
        if body is None:
            raise LookupError("run tidak memiliki manifest")
        return RunManifest.model_validate_json(body)

    @property
    def paused(self) -> bool:
        return self._get("paused") == "1"

    @paused.setter
    def paused(self, value: bool) -> None:
        self._set("paused", "1" if value else "0")

    def append(self, events: list[Event], checkpoint: WorldState | None = None) -> None:
        now = self._clock.utcnow().isoformat()
        with self._transaction():
            for event in events:
                self._insert_event(event, now)
            if checkpoint is not None:
                self._insert_checkpoint(checkpoint)

    def _insert_event(self, event: Event, now: str) -> None:
        rows = self._db.execute(
            "SELECT body FROM events WHERE event_id = ? OR seq = ?", (event.event_id, event.seq)
        ).fetchall()
        for (body,) in rows:
            if Event.model_validate_json(body) != event:
                raise EventConflict(f"{event.event_id} sudah tercatat dengan isi berbeda")
        if not rows:
            self._db.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?)",
                (event.seq, event.event_id, event.model_dump_json(), now),
            )

    def _insert_checkpoint(self, state: WorldState) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO checkpoints VALUES (?, ?, ?)", (state.day, state.log_seq, state.model_dump_json())
        )

    def journal_open(self, decision_id: str, source: Source) -> None:
        self._db.execute("INSERT INTO journal VALUES (?, ?, NULL)", (decision_id, source))

    def journal_resolve(self, decision_id: str, result: ProviderResult) -> None:
        self._db.execute(
            "UPDATE journal SET result = ? WHERE decision_id = ? AND result IS NULL",
            (result.model_dump_json(), decision_id),
        )

    def journal_entry(self, decision_id: str) -> tuple[Source, ProviderResult | None] | None:
        row = self._db.execute(
            "SELECT source, result FROM journal WHERE decision_id = ?", (decision_id,)
        ).fetchone()
        if row is None:
            return None
        return row[0], ProviderResult.model_validate_json(row[1]) if row[1] else None

    def events(self, after: int = 0) -> list[Event]:
        rows = self._db.execute("SELECT body FROM events WHERE seq > ? ORDER BY seq", (after,))
        return [Event.model_validate_json(body) for (body,) in rows]

    def checkpoint(self, day: int | None = None) -> WorldState:
        query, args = "SELECT body FROM checkpoints ORDER BY day DESC LIMIT 1", ()
        if day is not None:
            query, args = "SELECT body FROM checkpoints WHERE day = ?", (day,)
        row = self._db.execute(query, args).fetchone()
        if row is None:
            raise LookupError(f"checkpoint hari {day} tidak ada")
        return WorldState.model_validate_json(row[0])

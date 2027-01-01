from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .clock import Clock, SystemClock
from .models import CLOSED_IN_PARENT, CLOSING_OUTCOMES, Event, Letter, ProviderResult, RunManifest, Source, WorldState
from .worlds import decode_manifest, decode_state
from .worlds.natural_types import NaturalManifest, NaturalState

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
CREATE TABLE IF NOT EXISTS inbox (message_id TEXT PRIMARY KEY, day INTEGER NOT NULL, body TEXT NOT NULL);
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
        self._world: str | None = None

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

    def initialize(
        self, manifest: RunManifest, state: WorldState, closed: dict[str, ProviderResult] | None = None
    ) -> None:
        with self._transaction():
            self._set("manifest", manifest.model_dump_json())
            self._insert_checkpoint(state)
            self._insert_closed(closed or {})

    @classmethod
    @contextmanager
    def read_only(cls, path: Path) -> Iterator[RunStore]:
        view = cls.__new__(cls)
        view._clock, view.path, view._world = SystemClock(), path, None
        view._db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, isolation_level=None)
        try:
            yield view
        finally:
            view.close()

    def manifest(self) -> RunManifest | NaturalManifest:
        body = self._get("manifest")
        if body is None:
            raise LookupError("run tidak memiliki manifest")
        return decode_manifest(body)

    @property
    def paused(self) -> bool:
        return self._get("paused") == "1"

    @paused.setter
    def paused(self, value: bool) -> None:
        self._set("paused", "1" if value else "0")

    def append(self, events: list[Event], checkpoint: WorldState | None = None) -> None:
        now, world_id = self._clock.utcnow().isoformat(), self._world_id()
        with self._transaction():
            for event in events:
                if world_id is not None and event.world_id != world_id:
                    raise EventConflict(f"{event.event_id} milik dunia {event.world_id}, bukan {world_id}")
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

    def _world_id(self) -> str | None:
        if self._world is None and self._get("manifest"):
            self._world = self.manifest().world_id
        return self._world

    def _insert_closed(self, closed: dict[str, ProviderResult]) -> None:
        self._db.executemany(
            "INSERT OR IGNORE INTO journal VALUES (?, ?, ?)",
            [(decision_id, r.source, r.model_dump_json()) for decision_id, r in closed.items()],
        )

    def inherit_closed(self, closed: dict[str, ProviderResult]) -> None:
        with self._transaction():
            self._insert_closed(closed)

    def closed_decisions(self) -> dict[str, str]:
        found = {}
        for decision_id, body in self._db.execute("SELECT decision_id, result FROM journal ORDER BY rowid"):
            outcome = ProviderResult.model_validate_json(body).outcome if body else "unknown"
            if outcome in CLOSING_OUTCOMES:
                found[decision_id] = outcome
        return found

    def closed_in_parent(self) -> dict[str, ProviderResult]:
        rows = self._db.execute("SELECT decision_id, result FROM journal WHERE result IS NOT NULL")
        results = {decision_id: ProviderResult.model_validate_json(body) for decision_id, body in rows}
        return {decision_id: r for decision_id, r in results.items() if r.reason == CLOSED_IN_PARENT}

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

    def deliver(self, letter: Letter, day: int) -> bool:
        with self._transaction():
            row = self._db.execute("SELECT body FROM inbox WHERE message_id = ?", (letter.message_id,)).fetchone()
            if row:
                if Letter.model_validate_json(row[0]) != letter:
                    raise EventConflict(f"{letter.message_id} sudah diterima dengan isi berbeda")
                return False
            last = self._db.execute("SELECT body FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            if last and Event.model_validate_json(last[0]).day >= day:
                raise EventConflict(f"hari {day} sudah berjalan, {letter.message_id} tidak bisa disisipkan")
            self._db.execute("INSERT INTO inbox VALUES (?, ?, ?)", (letter.message_id, day, letter.model_dump_json()))
            return True

    def inbox(self) -> list[tuple[int, Letter]]:
        rows = self._db.execute("SELECT day, body FROM inbox ORDER BY day, rowid")
        return [(day, Letter.model_validate_json(body)) for day, body in rows]

    def letters(self, day: int) -> list[Letter]:
        rows = self._db.execute("SELECT body FROM inbox WHERE day = ? ORDER BY rowid", (day,))
        return [Letter.model_validate_json(body) for (body,) in rows]

    def events(self, after: int = 0) -> list[Event]:
        rows = self._db.execute("SELECT body FROM events WHERE seq > ? ORDER BY seq", (after,))
        return [Event.model_validate_json(body) for (body,) in rows]

    def recent(self, days: int) -> list[Event]:
        row = self._db.execute(
            "SELECT log_seq FROM checkpoints WHERE day >= (SELECT MAX(day) FROM checkpoints) - ? ORDER BY day LIMIT 1",
            (days,),
        ).fetchone()
        return self.events(after=row[0] if row else 0)

    def last_day_times(self) -> tuple[str, str] | None:
        """Waktu nyata pembukaan dan penutupan hari terakhir yang selesai."""
        rows = self._db.execute("SELECT log_seq FROM checkpoints ORDER BY day DESC LIMIT 2").fetchall()
        if not rows or not rows[0][0]:
            return None
        first = rows[1][0] + 1 if len(rows) > 1 else rows[0][0]
        opened, closed = (
            self._db.execute("SELECT recorded_at FROM events WHERE seq = ?", (seq,)).fetchone()[0]
            for seq in (first, rows[0][0])
        )
        return opened, closed

    def decisions_with(self, key: str) -> set[bool]:
        rows = self._db.execute(
            "SELECT DISTINCT json_type(body, '$.payload.' || ?) IS NOT NULL FROM events "
            "WHERE json_extract(body, '$.kind') = 'decision_made'",
            (key,),
        )
        return {bool(found) for (found,) in rows}

    def thin_checkpoints(self, keep_days: int, every: int) -> int:
        return self._db.execute(
            "DELETE FROM checkpoints WHERE day % ? != 0 AND day < (SELECT MAX(day) FROM checkpoints) - ? "
            "AND day > (SELECT MIN(day) FROM checkpoints)",
            (every, keep_days),
        ).rowcount

    def opening(self) -> WorldState | NaturalState:
        row = self._db.execute("SELECT body FROM checkpoints ORDER BY day LIMIT 1").fetchone()
        if row is None:
            raise LookupError("run belum punya keadaan awal")
        return decode_state(self.manifest(), row[0])

    def checkpoint(self, day: int | None = None) -> WorldState | NaturalState:
        query, args = "SELECT body FROM checkpoints ORDER BY day DESC LIMIT 1", ()
        if day is not None:
            query, args = "SELECT body FROM checkpoints WHERE day = ?", (day,)
        row = self._db.execute(query, args).fetchone()
        if row is None:
            raise LookupError(f"checkpoint hari {day} tidak ada")
        return decode_state(self.manifest(), row[0])

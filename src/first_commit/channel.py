from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .chronos import Engine
from .models import Letter
from .speech import text_problem
from .store import EventConflict, RunStore

MAX_QUEUE = 4
EXPIRY_DAYS = 28
_SCHEMA = """
CREATE TABLE IF NOT EXISTS letters (
    message_id TEXT PRIMARY KEY,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    period INTEGER NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL,
    delivered_day INTEGER,
    reason TEXT
);
"""


class ChannelClosed(ValueError):
    pass


class Channel:
    def __init__(self, path: Path | str):
        self._db = sqlite3.connect(str(path), isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(_SCHEMA)
        self._seen: dict[str, int] = {}

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def letters(self) -> list[dict]:
        rows = self._db.execute("SELECT * FROM letters ORDER BY sender, sequence").fetchall()
        return [{**dict(r), "letter": Letter.model_validate_json(r["body"])} for r in rows]

    def _mark(self, message_id: str, status: str, day: int | None = None, reason: str | None = None) -> None:
        self._db.execute(
            "UPDATE letters SET status = ?, delivered_day = ?, reason = ? WHERE message_id = ?",
            (status, day, reason, message_id),
        )

    def submit(self, letter: Letter, period: int) -> str:
        with self._transaction():
            known = self._db.execute("SELECT * FROM letters WHERE message_id = ?", (letter.message_id,)).fetchone()
            if known:
                if Letter.model_validate_json(known["body"]) != letter:
                    raise EventConflict(f"{letter.message_id} sudah masuk antrean dengan isi berbeda")
                return known["status"]
            status, reason = "antre", text_problem(letter.text)
            taken = self._db.execute(
                "SELECT 1 FROM letters WHERE sender = ? AND recipient = ? AND period = ? AND status != 'ditolak'",
                (letter.sender, letter.recipient, period),
            ).fetchone()
            if taken:
                reason = "lebih dari satu surat dalam satu periode"
            if reason:
                status = "ditolak"
            self._db.execute(
                "INSERT INTO letters VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)",
                (
                    letter.message_id,
                    letter.sender,
                    letter.recipient,
                    letter.sequence,
                    period,
                    letter.model_dump_json(),
                    status,
                    reason,
                ),
            )
            return status

    def _collect(self, sender: RunStore, recipient: str) -> None:
        manifest = sender.manifest()
        period_days = manifest.config.speech.contact_days
        for event in sender.events(after=self._seen.get(manifest.world_id, 0)):
            self._seen[manifest.world_id] = event.seq
            p = event.payload
            if event.kind != "letter_sent" or p["outcome"] != "ok" or not p["text"]:
                continue
            letter = Letter(
                message_id=p["message_id"],
                sender=manifest.world_id,
                recipient=recipient,
                sequence=p["sequence"],
                sent_day=event.day,
                protocol=p["protocol"],
                text=p["text"],
                origin=event.event_id,
            )
            self.submit(letter, -(-event.day // period_days))

    def _release(self, recipient: RunStore, shared_day: int, period_days: int) -> None:
        manifest, today = recipient.manifest(), recipient.checkpoint().day
        waiting = [r for r in self.letters() if r["recipient"] == manifest.world_id and r["status"] == "antre"]
        for row in waiting:
            letter = row["letter"]
            if today + 1 - letter.sent_day > EXPIRY_DAYS:
                self._mark(letter.message_id, "kedaluwarsa", reason=f"lebih dari {EXPIRY_DAYS} hari")
            elif row["period"] * period_days > shared_day:
                continue
            elif today >= manifest.config.days:
                self._mark(letter.message_id, "kedaluwarsa", reason="dunia tujuan sudah selesai")
            else:
                recipient.deliver(letter, today + 1)
                self._mark(letter.message_id, "terkirim", today + 1)
        waiting = [r for r in self.letters() if r["recipient"] == manifest.world_id and r["status"] == "antre"]
        for row in waiting[:-MAX_QUEUE]:
            self._mark(row["message_id"], "kedaluwarsa", reason=f"antrean penuh, paling banyak {MAX_QUEUE}")

    def exchange(self, a: RunStore, b: RunStore) -> None:
        specs = [store.manifest().config.speech for store in (a, b)]
        if any(spec is None or spec.contact == "tutup" for spec in specs):
            raise ChannelClosed("kanal hanya bisa dibuka bila kedua dunia mengizinkan kontak")
        if specs[0].contact_days != specs[1].contact_days:
            raise ChannelClosed("kedua dunia harus memakai panjang periode yang sama")
        names = [store.manifest().world_id for store in (a, b)]
        if names[0] == names[1]:
            raise ChannelClosed("dunia tidak bisa berkirim surat dengan dirinya sendiri")
        self._collect(a, names[1])
        self._collect(b, names[0])
        shared = min(a.checkpoint().day, b.checkpoint().day)
        self._release(a, shared, specs[0].contact_days)
        self._release(b, shared, specs[0].contact_days)


def run_pair(a: Engine, b: Engine, channel: Channel, until: int | None = None, strides: tuple[int, int] = (7, 7)) -> None:
    ends = [min(e.state.horizon, until or e.state.horizon) for e in (a, b)]
    while any(e.state.day < end for e, end in zip((a, b), ends)):
        for engine, end, stride in zip((a, b), ends, strides):
            if engine.state.day < end:
                engine.run_until(min(end, (engine.state.day // stride + 1) * stride))
        channel.exchange(a.store, b.store)

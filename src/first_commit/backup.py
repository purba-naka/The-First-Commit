from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from .aether import Ledger
from .clock import Clock
from .models import SCHEMA_VERSION, Strict

INDEX = "backup.json"
LEDGER = "private/billing.sqlite"
RUN_FILES = ("world.sqlite", "billing-fixture.sqlite")


class BackupRejected(ValueError):
    pass


class BackupIndex(Strict):
    created_at: str
    schema_version: int
    files: dict[str, str]


def _seal(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_database(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    reader, writer = sqlite3.connect(source), sqlite3.connect(target)
    try:
        reader.backup(writer)
        writer.execute("PRAGMA journal_mode=DELETE")
    finally:
        writer.close()
        reader.close()


def _check_database(path: Path) -> None:
    db = sqlite3.connect(path)
    try:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as error:
        raise BackupRejected(f"{path.name} rusak: {error}") from None
    finally:
        db.close()
    if result != "ok":
        raise BackupRejected(f"{path.name} rusak: {result}")


def create_backup(target: Path, runs_dir: Path, ledger: Path, clock: Clock) -> BackupIndex:
    if target.exists() and any(target.iterdir()):
        raise BackupRejected(f"{target} tidak kosong")
    target.mkdir(parents=True, exist_ok=True)
    names = []
    for run in sorted(p.parent for p in runs_dir.glob("*/world.sqlite")):
        for name in RUN_FILES:
            if (run / name).is_file():
                names.append(f"runs/{run.name}/{name}")
                _copy_database(run / name, target / names[-1])
        if (run / "manifest.json").is_file():
            names.append(f"runs/{run.name}/manifest.json")
            shutil.copyfile(run / "manifest.json", target / names[-1])
    for channel in sorted(runs_dir.glob("*.sqlite")):
        names.append(f"runs/{channel.name}")
        _copy_database(channel, target / names[-1])
    if ledger.is_file():
        names.append(LEDGER)
        _copy_database(ledger, target / LEDGER)
    index = BackupIndex(
        created_at=clock.utcnow().isoformat(),
        schema_version=SCHEMA_VERSION,
        files={name: _seal(target / name) for name in names},
    )
    (target / INDEX).write_text(index.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    return index


def check_backup(source: Path) -> BackupIndex:
    if not (source / INDEX).is_file():
        raise BackupRejected(f"{source} bukan backup")
    index = BackupIndex.model_validate_json((source / INDEX).read_text(encoding="utf-8"))
    if index.schema_version > SCHEMA_VERSION:
        raise BackupRejected(f"backup memakai skema {index.schema_version}, program mengenal {SCHEMA_VERSION}")
    for name, seal in index.files.items():
        path = (source / name).resolve()
        if source.resolve() not in path.parents:
            raise BackupRejected(f"{name} berada di luar folder backup")
        if not path.is_file() or _seal(path) != seal:
            raise BackupRejected(f"{name} hilang atau berubah sejak backup dibuat")
        if path.suffix == ".sqlite":
            _check_database(path)
    return index


def restore_backup(source: Path, runs_dir: Path, ledger: Path, clock: Clock) -> dict[str, Any]:
    index = check_backup(source)
    targets = {name: ledger if name == LEDGER else runs_dir / Path(name).relative_to("runs") for name in index.files}
    if taken := [str(path) for path in targets.values() if path.exists()]:
        raise BackupRejected(f"{taken[0]} sudah ada, pemulihan tidak menimpa data")
    for name, path in targets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, path)
    waiting, problems = [], []
    if LEDGER in targets:
        book = Ledger(ledger, "live", clock)
        try:
            waiting, problems = book.pending(), book.audit()
            book.mark_restored(f"backup {index.created_at}")
        finally:
            book.close()
    runs = sum(name.endswith("world.sqlite") for name in index.files)
    return {"runs": runs, "ledger": LEDGER in targets, "pending": waiting, "problems": problems}


def readiness(ledger: Path, clock: Clock) -> dict[str, Any]:
    if not ledger.is_file():
        return {"ready": True, "reasons": []}
    book = Ledger(ledger, "live", clock)
    try:
        statement = book.statement()
        reasons = [f"audit: {problem}" for problem in book.audit()]
        if waiting := book.pending():
            reasons.append(f"{len(waiting)} biaya belum berstatus jelas, jalankan reconcile")
        reasons += [f"anomali {a['anomaly_id']} terbuka: {a['kind']}" for a in statement["anomalies"] if not a["resolution"]]
        if book.stop_reason:
            reasons.append(f"pengiriman berhenti: {book.stop_reason}")
        return {"ready": not reasons, "reasons": reasons}
    finally:
        book.close()

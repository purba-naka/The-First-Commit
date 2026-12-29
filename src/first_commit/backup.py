from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .aether import Ledger
from .clock import Clock
from .guard import describe, unrecorded
from .models import SCHEMA_VERSION, Strict

INDEX = "backup.json"
LEDGER = "private/billing.sqlite"
RUN_FILES = ("world.sqlite", "billing-fixture.sqlite")
WORK_LOCK = ".kerja.lock"
UNFINISHED = ".sebagian"
WAIT_SECONDS = 600
TRIES = 5


class BackupRejected(ValueError):
    pass


class Busy(RuntimeError):
    pass


@contextmanager
def work_lock(runs_dir: Path, wait_seconds: float) -> Iterator[None]:
    runs_dir.mkdir(parents=True, exist_ok=True)
    lock = sqlite3.connect(runs_dir / WORK_LOCK, timeout=wait_seconds, isolation_level=None)
    try:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            raise Busy(f"{runs_dir} sedang dikerjakan proses lain") from None
        yield
    finally:
        lock.close()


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


def _sources(runs_dir: Path, ledger: Path) -> dict[str, Path]:
    found = {}
    for run in sorted(p.parent for p in runs_dir.glob("*/world.sqlite")):
        for name in (*RUN_FILES, "manifest.json"):
            if (run / name).is_file():
                found[f"runs/{run.name}/{name}"] = run / name
    for channel in sorted(runs_dir.glob("*.sqlite")):
        found[f"runs/{channel.name}"] = channel
    if ledger.is_file():
        found[LEDGER] = ledger
    return found


def _snapshot(stage: Path, runs_dir: Path, ledger: Path) -> list[str] | None:
    """Menyalin semua sumber. None bila ada yang berubah selama disalin, siapa pun penulisnya."""
    sources = _sources(runs_dir, ledger)
    watched = {name: sqlite3.connect(path) for name, path in sources.items() if path.suffix == ".sqlite"}

    def state() -> dict[str, Any]:
        versions = {name: db.execute("PRAGMA data_version").fetchone()[0] for name, db in watched.items()}
        return versions | {name: _seal(path) for name, path in sources.items() if name not in watched}

    try:
        before = state()
        for name, path in sources.items():
            if name in watched:
                _copy_database(path, stage / name)
            else:
                (stage / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, stage / name)
        return list(sources) if state() == before and _sources(runs_dir, ledger) == sources else None
    finally:
        for db in watched.values():
            db.close()


def create_backup(
    target: Path, runs_dir: Path, ledger: Path, clock: Clock, wait_seconds: float = WAIT_SECONDS
) -> BackupIndex:
    if target.exists() and any(target.iterdir()):
        raise BackupRejected(f"{target} tidak kosong")
    stage = target.with_name(target.name + UNFINISHED)
    try:
        with work_lock(runs_dir, wait_seconds):
            for _ in range(TRIES):
                shutil.rmtree(stage, ignore_errors=True)
                stage.mkdir(parents=True)
                if (names := _snapshot(stage, runs_dir, ledger)) is not None:
                    break
                clock.sleep(1)
            else:
                raise BackupRejected("data terus berubah selama disalin, hentikan proses lain lalu ulangi")
        index = BackupIndex(
            created_at=clock.utcnow().isoformat(),
            schema_version=SCHEMA_VERSION,
            files={name: _seal(stage / name) for name in names},
        )
        (stage / INDEX).write_text(index.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
        check_backup(stage)
        if gaps := unrecorded([stage / "runs"], stage / LEDGER):
            raise BackupRejected(f"{describe(gaps)}. Backup tidak dibuat")
        if target.exists():
            target.rmdir()
        stage.rename(target)
        return index
    except Busy as busy:
        raise BackupRejected(f"{busy}, backup tidak dibuat") from None
    finally:
        shutil.rmtree(stage, ignore_errors=True)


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


def unanswered(runs_dir: Path, ledger: Path, runs: list[str]) -> dict[str, int]:
    """Keputusan yang sudah tercatat di ledger tetapi tidak dikenal dunianya."""
    book, found = sqlite3.connect(ledger), {}
    try:
        for name in runs:
            world = sqlite3.connect(runs_dir / name / "world.sqlite")
            try:
                manifest = json.loads(world.execute("SELECT value FROM meta WHERE key = 'manifest'").fetchone()[0])
                known = {row[0] for row in world.execute("SELECT decision_id FROM journal")}
            finally:
                world.close()
            asked = book.execute("SELECT DISTINCT decision_id FROM reservations WHERE run_id = ?", (manifest["run_id"],))
            if lost := {row[0] for row in asked} - known:
                found[name] = len(lost)
    finally:
        book.close()
    return found


def restore_backup(source: Path, runs_dir: Path, ledger: Path, clock: Clock) -> dict[str, Any]:
    index = check_backup(source)
    targets = {name: ledger if name == LEDGER else runs_dir / Path(name).relative_to("runs") for name in index.files}
    if taken := [str(path) for path in targets.values() if path.exists()]:
        raise BackupRejected(f"{taken[0]} sudah ada, pemulihan tidak menimpa data")
    for name, path in targets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, path)
    waiting, problems, partial = [], [], {}
    runs = [Path(name).parent.name for name in index.files if name.endswith("/world.sqlite")]
    if LEDGER in targets:
        partial = unanswered(runs_dir, ledger, runs)
        lost = ", ".join(f"{count} keputusan berbayar {name} tanpa jawaban" for name, count in partial.items())
        book = Ledger(ledger, "live", clock)
        try:
            waiting, problems = book.pending(), book.audit()
            book.mark_restored(f"backup {index.created_at}" + (f" (parsial: {lost})" if lost else ""))
        finally:
            book.close()
    gaps = unrecorded([runs_dir], ledger)
    return {
        "runs": len(runs), "ledger": LEDGER in targets, "pending": waiting, "problems": problems, "partial": partial,
        "gap": describe(gaps) if gaps else None,
    }


def readiness(ledger: Path, clock: Clock, runs_dir: Path | None = None) -> dict[str, Any]:
    gaps = unrecorded({ledger.parent.parent / "runs", runs_dir} - {None}, ledger)
    missing = [describe(gaps)] if gaps else []
    if not ledger.is_file():
        return {"ready": not missing, "reasons": missing}
    try:
        book = Ledger(ledger, "live", clock)
    except sqlite3.DatabaseError:
        return {"ready": False, "reasons": [*missing, "ledger rusak, tidak terbaca"]}
    try:
        statement = book.statement()
        reasons = [f"audit: {problem}" for problem in book.audit()]
        if waiting := book.pending():
            reasons.append(f"{len(waiting)} biaya belum berstatus jelas, jalankan reconcile")
        for a in statement["anomalies"]:
            if not a["resolution"]:
                partial = f", {a['detail']}" if "parsial" in a["detail"] else ""
                reasons.append(f"anomali {a['anomaly_id']} terbuka: {a['kind']}{partial}")
        if book.stop_reason:
            reasons.append(f"pengiriman berhenti: {book.stop_reason}")
        reasons += missing
        return {"ready": not reasons, "reasons": reasons}
    finally:
        book.close()

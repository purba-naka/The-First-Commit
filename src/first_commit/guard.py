"""Jurnal dunia live adalah saksi biaya. Ledger yang tidak memuat isinya hilang, kosong, atau tertinggal."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path


def _rows(path: Path, query: str) -> list[tuple]:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return db.execute(query).fetchall()
    finally:
        db.close()


def _billed(world: Path) -> dict[str, bool]:
    """attempt_id di ledger -> apakah dunia mencatat biaya yang benar-benar dibayar."""
    meta = _rows(world, "SELECT value FROM meta WHERE key = 'manifest'")
    if not meta:
        return {}
    manifest = json.loads(meta[0][0])
    if manifest["config"].get("mode") != "live":
        return {}
    found = {}
    for (result,) in _rows(world, "SELECT result FROM journal WHERE result IS NOT NULL"):
        if attempt := json.loads(result).get("attempt"):
            found[f"{manifest['run_id']}/{attempt['attempt_id']}"] = bool(attempt.get("cost_ae"))
    return found


def unrecorded(runs_dirs: Iterable[Path], ledger: Path) -> dict[str, int]:
    """Nama dunia -> jumlah permintaan yang tercatat di dunia tetapi tidak di ledger."""
    worlds = {p.resolve(): p for runs in runs_dirs for p in runs.glob("*/world.sqlite")}
    billed = {}
    for path in sorted(worlds.values()):
        try:
            if attempts := _billed(path):
                billed[path.parent.name] = attempts
        except (sqlite3.Error, ValueError, KeyError):
            billed[path.parent.name] = None
    if not billed:
        return {}
    try:
        known = dict(_rows(ledger, "SELECT attempt_id, status FROM reservations")) if ledger.is_file() else {}
    except sqlite3.Error:
        known = {}
    gaps = {}
    for name, attempts in billed.items():
        if attempts is None:
            gaps[name] = 0
        elif lost := sum(a not in known or (paid and known[a] == "released") for a, paid in attempts.items()):
            gaps[name] = lost
    return gaps


def describe(gaps: dict[str, int]) -> str:
    found = ", ".join(
        f"{count} permintaan {name} tidak ada di ledger" if count else f"catatan biaya {name} tidak terbaca"
        for name, count in gaps.items()
    )
    return f"ledger hilang atau tertinggal: {found}. Pulihkan ledger yang sesuai, tidak ada kiriman baru"

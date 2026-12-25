from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .chronos import Engine
from .clock import Clock
from .live import LiveAccess, open_live_gateway, open_live_portraits
from .models import CLOSED_IN_PARENT, FixtureResponse, ProviderResult, RunConfig, RunManifest, Scenario, WorldState
from .report import build_report
from .scenario import build_manifest
from .store import RunStore

DB_NAME = "world.sqlite"


def new_run_id(clock: Clock, scenario: Scenario, seed: int) -> str:
    return f"{clock.utcnow():%Y%m%dT%H%M%S%f}Z-{scenario.scenario_id}-s{seed}"


def create_run(
    runs_dir: Path,
    scenario: Scenario,
    config: RunConfig,
    fixtures: list[FixtureResponse],
    clock: Clock,
    access: LiveAccess | None = None,
    run_id: str | None = None,
) -> tuple[Path, Engine]:
    now = clock.utcnow()
    resumable = run_id is not None
    run_id = run_id or new_run_id(clock, scenario, config.seed)
    path = runs_dir / run_id
    manifest = build_manifest(scenario, config, now.isoformat(), run_id, fixtures)
    live = config.mode == "live"
    gateway = open_live_gateway(access, manifest, clock) if live else None
    portraits = open_live_portraits(access, manifest, gateway) if live else None
    path.mkdir(parents=True, exist_ok=resumable)
    (path / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    return path, Engine.create(RunStore(path / DB_NAME, clock), manifest, clock, gateway, portraits)


def inherited(closed: dict[str, str], live: bool) -> dict[str, ProviderResult]:
    source = "api" if live else "fixture"
    return {
        decision_id: ProviderResult(source=source, outcome=outcome, reason=CLOSED_IN_PARENT)
        for decision_id, outcome in closed.items()
    }


def _follow_parent(path: Path, store: RunStore, manifest: RunManifest, clock: Clock) -> None:
    parent = path.parent / manifest.fork.parent_run_id
    if not (parent / DB_NAME).is_file():
        return
    source = open_store(parent, clock)
    try:
        origin = source.manifest()
        if origin.world_id == manifest.parent_id:
            store.inherit_closed(inherited(source.closed_decisions(), origin.config.mode == "live"))
    finally:
        source.close()


def reopen(path: Path, clock: Clock, access: LiveAccess | None = None) -> Engine:
    store = open_store(path, clock)
    manifest = store.manifest()
    if manifest.fork:
        _follow_parent(path, store, manifest, clock)
    live = manifest.config.mode == "live"
    gateway = open_live_gateway(access, manifest, clock) if live else None
    portraits = open_live_portraits(access, manifest, gateway) if live else None
    return Engine(store, clock, provider=gateway, portraits=portraits)


def find_run(runs_dir: Path, name: str) -> Path:
    if name == "latest":
        found = sorted(p.parent for p in runs_dir.glob(f"*/{DB_NAME}"))
        if not found:
            raise FileNotFoundError(f"belum ada run di {runs_dir}")
        return found[-1]
    path = runs_dir / name
    if not (path / DB_NAME).is_file():
        raise FileNotFoundError(f"run {name} tidak ditemukan di {runs_dir}")
    return path


def open_store(path: Path, clock: Clock) -> RunStore:
    return RunStore(path / DB_NAME, clock)


def fork_opening(store: RunStore) -> WorldState | None:
    return store.opening() if store.manifest().fork else None


def export(path: Path, store: RunStore, standing: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    events = store.events()
    lines = "".join(event.model_dump_json() + "\n" for event in events)
    (path / "events.jsonl").write_text(lines, encoding="utf-8", newline="\n")
    (path / "checkpoint.json").write_text(
        store.checkpoint().model_dump_json(indent=2), encoding="utf-8", newline="\n"
    )
    report = build_report(store.manifest(), events, fork_opening(store), standing)
    (path / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return report

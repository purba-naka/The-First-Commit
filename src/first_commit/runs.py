from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .chronos import Engine
from .clock import Clock
from .live import LiveAccess, describe_provider, open_live_gateway, open_live_portraits
from .models import CLOSED_IN_PARENT, FixtureResponse, ProviderResult, RunConfig, RunManifest, Scenario, WorldState
from .report import build_report
from .scenario import build_manifest
from .store import RunStore
from .worlds import NATURAL, require_laboratory
from .worlds.natural import build_natural_manifest
from .worlds.natural_prompt import NATURAL_PROMPT, SAVINGS_PROMPT, SAVINGS_PROMPTS
from .worlds.natural_types import NaturalConfig, NaturalFixture, NaturalOrigin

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


def origin_of(parent: Path) -> NaturalOrigin:
    """Membaca dunia induk tanpa mengubahnya. Hari yang belum ditutup tidak bisa dilanjutkan."""
    with RunStore.read_only(parent) as store:
        manifest, state = store.manifest(), store.checkpoint()
        if manifest.world_kind != NATURAL or not manifest.config.refill:
            raise ValueError(f"{parent} bukan dunia natural dengan tabungan")
        if store.events(after=state.log_seq):
            raise ValueError(f"hari {state.day + 1} di {manifest.run_id} belum ditutup")
        state = state.model_copy(update={"observations": {}, "turns": {}, "order": [], "chosen": {}, "acted": {}, "closed": {}})
        return NaturalOrigin(
            run_id=manifest.run_id, world_id=manifest.world_id, rules_version=manifest.rules_version, day=state.day, state=state
        )


def create_natural_run(
    runs_dir: Path,
    config: NaturalConfig,
    clock: Clock,
    fixture: NaturalFixture | None = None,
    access: LiveAccess | None = None,
    run_id: str | None = None,
    observer: Callable[[RunStore], None] | None = None,
    prompt_version: str = NATURAL_PROMPT,
    origin: NaturalOrigin | None = None,
) -> tuple[Path, Engine]:
    now, live = clock.utcnow(), config.mode == "live"
    if live != (access is not None):
        raise ValueError("natural live butuh akses live, dan mode fixture tidak boleh membawanya")
    model_id = access.settings.model if live else None
    config = config.model_copy(update={"allow_paid_calls": live, "model_id": model_id})
    run_id = run_id or f"{now:%Y%m%dT%H%M%S%f}Z-natural-s{config.seed}"
    path = runs_dir / run_id
    if (path / DB_NAME).exists():
        raise FileExistsError(f"run {run_id} sudah ada")
    if config.refill == "tabungan" and prompt_version not in SAVINGS_PROMPTS:
        prompt_version = SAVINGS_PROMPT
    provider = describe_provider(model_id, prompt_version)
    manifest = build_natural_manifest(config, now.isoformat(), run_id, fixture, provider, origin)
    gateway = open_live_gateway(access, manifest, clock) if live else None
    path.mkdir(parents=True, exist_ok=True)
    (path / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    store = RunStore(path / DB_NAME, clock)
    try:
        return path, Engine.create(store, manifest, clock, gateway, observer=observer)
    except BaseException:
        store.close()
        if gateway:
            gateway.ledger.close()
        raise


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


def reopen(
    path: Path,
    clock: Clock,
    access: LiveAccess | None = None,
    observer: Callable[[RunStore], None] | None = None,
) -> Engine:
    store, gateway = open_store(path, clock), None
    try:
        manifest = store.manifest()
        live = manifest.config.mode == "live"
        if manifest.world_kind == NATURAL:
            gateway = open_live_gateway(access, manifest, clock) if live else None
            return Engine(store, clock, provider=gateway, observer=observer)
        if manifest.fork:
            _follow_parent(path, store, manifest, clock)
        gateway = open_live_gateway(access, manifest, clock) if live else None
        portraits = open_live_portraits(access, manifest, gateway) if live else None
        return Engine(store, clock, provider=gateway, portraits=portraits)
    except BaseException:
        store.close()
        if gateway:
            gateway.ledger.close()
        raise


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


def open_laboratory(path: Path, clock: Clock, action: str) -> RunStore:
    store = open_store(path, clock)
    try:
        require_laboratory(store.manifest(), action)
    except BaseException:
        store.close()
        raise
    return store


def fork_opening(store: RunStore) -> WorldState | None:
    manifest = require_laboratory(store.manifest(), "laporan pasar")
    return store.opening() if manifest.fork else None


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

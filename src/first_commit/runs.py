from __future__ import annotations

from pathlib import Path

from .chronos import Engine
from .clock import Clock
from .models import FixtureResponse, RunConfig, Scenario
from .scenario import build_manifest
from .store import RunStore

DB_NAME = "world.sqlite"


def create_run(
    runs_dir: Path, scenario: Scenario, config: RunConfig, fixtures: list[FixtureResponse], clock: Clock
) -> tuple[Path, Engine]:
    now = clock.utcnow()
    run_id = f"{now:%Y%m%dT%H%M%S%f}Z-{scenario.scenario_id}-s{config.seed}"
    path = runs_dir / run_id
    path.mkdir(parents=True)
    manifest = build_manifest(scenario, config, now.isoformat(), run_id, fixtures)
    (path / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    return path, Engine.create(RunStore(path / DB_NAME, clock), manifest, clock)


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


def export(path: Path, store: RunStore) -> None:
    lines = "".join(event.model_dump_json() + "\n" for event in store.events())
    (path / "events.jsonl").write_text(lines, encoding="utf-8", newline="\n")
    (path / "checkpoint.json").write_text(
        store.checkpoint().model_dump_json(indent=2), encoding="utf-8", newline="\n"
    )

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import TypeAdapter

from .models import PROMPT_VERSION as NO_PROMPT
from .models import RULES_VERSION, FixtureResponse, RunConfig, RunManifest, Scenario
from .prompts import PROMPT_VERSION

_FIXTURES = TypeAdapter(list[FixtureResponse])
_REPO_SCENARIOS = Path(__file__).resolve().parents[2] / "scenarios"


def _resolve(name: str, subdir: str = "") -> Path:
    direct = Path(name)
    if direct.is_file():
        return direct
    for base in (Path.cwd() / "scenarios", _REPO_SCENARIOS):
        candidate = base / subdir / f"{name}.json"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"berkas {name} tidak ditemukan di folder scenarios")


def load_scenario(name: str) -> Scenario:
    return Scenario.model_validate_json(_resolve(name).read_text(encoding="utf-8"))


def load_fixtures(name: str) -> list[FixtureResponse]:
    return _FIXTURES.validate_json(_resolve(name, "fixtures").read_text(encoding="utf-8"))


def build_manifest(
    scenario: Scenario,
    config: RunConfig,
    created_at: str,
    run_id: str = "run",
    fixtures: list[FixtureResponse] | None = None,
) -> RunManifest:
    if config.interventions:
        raise ValueError("intervensi hanya boleh dijalankan di cabang, pakai fork")
    fixtures = fixtures or []
    content = {
        "rules": RULES_VERSION,
        "scenario": scenario.model_dump(mode="json"),
        "config": config.model_dump(mode="json", exclude={"seconds_per_day"}),
        "fixtures": [f.model_dump(mode="json") for f in fixtures],
    }
    live = config.mode == "live"
    prompt = (config.prompt_version or PROMPT_VERSION) if live else NO_PROMPT
    if live:
        content |= {"run_id": run_id, "prompt": prompt}
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return RunManifest(
        run_id=run_id,
        world_id=f"{scenario.scenario_id}-s{config.seed}-{digest[:8]}",
        created_at=created_at,
        prompt_version=prompt,
        config=config,
        scenario=scenario,
        fixtures=fixtures,
        content_sha256=digest,
    )

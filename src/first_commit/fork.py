from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from .chronicle import Archive
from .chronos import Engine
from .clock import Clock
from .live import LiveAccess, open_live_gateway, open_live_portraits
from .migrate import current_manifest, rebuild_state
from .models import PROMPT_VERSION as NO_PROMPT
from .models import RULES_VERSION, Event, ForkOrigin, RunConfig, RunManifest, WorldState
from .reducer import day_schedule
from .runs import DB_NAME, inherited, open_laboratory
from .sanitize import PRIVATE_MEMORIES, sanitize_manifest, state_digest
from .senate import energy_shares
from .shocks import SUN
from .store import RunStore

CHANGEABLE = (
    "days",
    "policy",
    "strategy",
    "senate.mode",
    "senate.quorum_percent",
    "senate.dues_percent",
    "speech.cost",
    "speech.contact",
    "fixture_policy",
    "token_price_percent",
    "interventions",
)
OFFLINE = {
    "mode": "fixture",
    "model_id": None,
    "prompt_version": None,
    "api_agents": [],
    "routes": {},
    "grants": {},
    "portraits": False,
}


class ForkRejected(ValueError):
    pass


@dataclass(frozen=True)
class Origin:
    kind: Literal["fork", "restore"]
    manifest: RunManifest
    state: WorldState
    fork_event_id: str | None
    closed: dict[str, str]
    energy: dict[str, int]
    state_sha256: str

    @property
    def live(self) -> bool:
        return self.manifest.config.mode == "live"


def energy_left(manifest: RunManifest, state: WorldState, events: list[Event]) -> dict[str, int]:
    config = manifest.config
    if config.mode == "live":
        return dict.fromkeys(state.agents, 0)
    if config.tracks_energy:
        folk = {agent_id: agent.energy_ae for agent_id, agent in state.agents.items()}
        sun = {SUN: state.sun_ae} if config.sun else {}
        return folk | sun | {group_id: group.treasury_ae for group_id, group in state.groups.items()}
    if manifest.fork:
        left = dict(manifest.fork.opening_energy)
    else:
        left = energy_shares(config, [h.agent_id for h in manifest.scenario.households])
    advisors = {
        e.payload["decision_id"]: e.payload["advisor_id"]
        for e in events
        if e.kind == "decision_made" and "advisor_id" in e.payload
    }
    for e in events:
        if e.kind == "attempt_recorded" and e.seq <= state.log_seq:
            p = e.payload
            payer = advisors.get(p["decision_id"], p["owner_id"])
            left[payer] = max(0, left[payer] - (p["reserved_ae"] if p["cost_ae"] is None else p["cost_ae"]))
    return left


def origin_of(
    kind: Literal["fork", "restore"],
    manifest: RunManifest,
    state: WorldState,
    events: list[Event],
    closed: dict[str, str],
) -> Origin:
    last = next((e.event_id for e in reversed(events) if e.seq == state.log_seq), None)
    if last is None and manifest.fork:
        last = manifest.fork.fork_event_id
    live = manifest.config.mode == "live"
    seal = state_digest(state, live)
    energy = energy_left(manifest, state, events)
    if live:
        state = state.model_copy(deep=True)
        for agent in state.agents.values():
            agent.energy_ae = 0
    return Origin(kind, sanitize_manifest(manifest), state, last, {**state.closed, **closed}, energy, seal)


def origin_from_run(path: Path, day: int, clock: Clock) -> Origin:
    store = open_laboratory(path, clock, "fork")
    try:
        manifest = current_manifest(store.manifest())
        state = rebuild_state(store, day)
        return origin_of("fork", manifest, state, store.events(), store.closed_decisions())
    finally:
        store.close()


def origin_from_archive(archive: Archive, day: int) -> Origin:
    origin = origin_of("restore", archive.manifest, archive.at(day), archive.events, dict(archive.head.closed))
    state = origin.state.model_copy(deep=True)
    state.memories = {
        agent_id: [m for m in memories if m.kind not in PRIVATE_MEMORIES]
        for agent_id, memories in state.memories.items()
    }
    for agent in [*state.agents.values(), *state.archive.values()]:
        agent.portrait = None
    return replace(origin, state=state)


def change_config(config: RunConfig, changes: dict[str, Any]) -> tuple[RunConfig, dict[str, list[Any]]]:
    body, done = config.model_dump(mode="json"), {}
    for key, value in changes.items():
        if key not in CHANGEABLE:
            raise ForkRejected(f"{key} tidak bisa diubah lewat cabang, pilihannya {', '.join(CHANGEABLE)}")
        section, _, name = key.rpartition(".")
        target = body[section] if section else body
        if target is None:
            raise ForkRejected(f"dunia induk tidak memakai {section}")
        if target[name] != value:
            done[key] = [target[name], value]
            target[name] = value
    try:
        return RunConfig.model_validate_json(json.dumps(body)), done
    except ValidationError as error:
        where = ", ".join(sorted({".".join(map(str, e["loc"])) for e in error.errors()}))
        raise ForkRejected(f"nilai untuk {where} tidak sah") from None


def fork_manifest(origin: Origin, changes: dict[str, Any], run_id: str, created_at: str, live: bool) -> RunManifest:
    parent = origin.manifest
    config, done = change_config(parent.config, changes)
    if live:
        if not origin.live or origin.kind == "restore":
            raise ForkRejected("cabang live hanya bisa dibuat dari run live, bukan dari contoh atau arsip")
        if config.genesis:
            raise ForkRejected("cabang live untuk dunia dengan kelahiran belum tersedia")
        if config.grants:
            done["grants"] = [sorted(config.grants), []]
            config = config.model_copy(update={"grants": {}})
    elif origin.live:
        done["mode"] = ["live", "fixture"]
        config = config.model_copy(update=OFFLINE)
    if config.days <= origin.state.day:
        raise ForkRejected(f"tidak ada hari tersisa setelah hari {origin.state.day}, tambah days")
    names = [i.intervention_id for i in config.interventions]
    if len(set(names)) != len(names):
        raise ForkRejected("setiap intervensi butuh ID sendiri")
    for i in config.interventions:
        if i.from_day <= origin.state.day and i not in parent.config.interventions:
            raise ForkRejected(f"{i.intervention_id} harus mulai setelah hari cabang {origin.state.day}")
    prompt = parent.prompt_version if live else NO_PROMPT
    content = {
        "rules": RULES_VERSION,
        "parent": parent.world_id,
        "kind": origin.kind,
        "event": origin.fork_event_id,
        "state": origin.state_sha256,
        "config": config.model_dump(mode="json", exclude={"seconds_per_day"}),
    }
    if live:
        content |= {"run_id": run_id, "prompt": prompt}
    seal = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return RunManifest(
        run_id=run_id,
        world_id=f"{parent.scenario.scenario_id}-s{config.seed}-{seal[:8]}",
        parent_id=parent.world_id,
        created_at=created_at,
        prompt_version=prompt,
        config=config,
        scenario=parent.scenario,
        fixtures=parent.fixtures,
        content_sha256=seal,
        fork=ForkOrigin(
            kind=origin.kind,
            parent_run_id=parent.run_id,
            fork_event_id=origin.fork_event_id,
            fork_day=origin.state.day,
            fork_seq=origin.state.log_seq,
            parent_state_sha256=origin.state_sha256,
            changes=done,
            opening_energy={} if live else origin.energy,
        ),
    )


def opening_state(origin: Origin, manifest: RunManifest) -> WorldState:
    state, config = origin.state.model_copy(deep=True), manifest.config
    state.world_id = manifest.world_id
    state.horizon = config.days
    kept = {i.intervention_id for i in config.interventions}
    state.shocks = {name: shock for name, shock in state.shocks.items() if name in kept}
    if not state.queue:
        state.queue = day_schedule(state.day + 1)
    if {"senate.quorum_percent", "senate.dues_percent"} & set(manifest.fork.changes):
        for group in state.groups.values():
            group.constitution = group.constitution.model_copy(
                update={
                    "version": group.constitution.version + 1,
                    "quorum_percent": config.senate.quorum_percent,
                    "dues_percent": config.senate.dues_percent,
                }
            )
    return state


def create_fork(
    runs_dir: Path,
    origin: Origin,
    changes: dict[str, Any],
    clock: Clock,
    access: LiveAccess | None = None,
    run_id: str | None = None,
) -> tuple[Path, Engine]:
    now, parent = clock.utcnow(), origin.manifest
    if parent.rules_version != RULES_VERSION:
        raise ForkRejected(f"dunia induk memakai aturan {parent.rules_version}, engine memakai {RULES_VERSION}")
    label = "pulih" if origin.kind == "restore" else "cabang"
    run_id = run_id or (
        f"{now:%Y%m%dT%H%M%S%f}Z-{parent.scenario.scenario_id}-s{parent.config.seed}-{label}-d{origin.state.day:04d}"
    )
    manifest = fork_manifest(origin, changes, run_id, now.isoformat(), access is not None)
    gateway = open_live_gateway(access, manifest, clock) if access else None
    portraits = open_live_portraits(access, manifest, gateway) if access else None
    path = runs_dir / run_id
    path.mkdir(parents=True)
    (path / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8", newline="\n")
    store = RunStore(path / DB_NAME, clock)
    store.initialize(manifest, opening_state(origin, manifest), inherited(origin.closed, origin.live))
    return path, Engine(store, clock, provider=gateway, portraits=portraits)

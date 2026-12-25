from __future__ import annotations

from typing import Any

from ..rng import SplitMix64
from ..worlds.natural_types import CARRY_LIMIT, THINGS, NaturalObservation


def _reply(action: dict[str, Any]) -> dict[str, Any]:
    return {"action": action, "goal_changes": [], "memory_note": None}


def _feasible(obs: NaturalObservation, rng: SplitMix64) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = [
        {"kind": "no_op"},
        {"kind": "observe"},
        {"kind": "rest", "days": 1 + rng.next() % 3},
        {"kind": "move", "direction": 1 if rng.next() % 2 else -1, "steps": 1},
    ]
    if obs.carrying["water"]:
        options.append({"kind": "move", "direction": 1 if rng.next() % 2 else -1, "steps": 2})
    options += [{"kind": "drop", "item": item} for item in THINGS if obs.carrying[item] and obs.stock[item] < obs.capacity[item]]
    if sum(obs.carrying.values()) < CARRY_LIMIT:
        options += [{"kind": "take", "item": item} for item in THINGS if obs.stock[item]]
    if obs.carrying["fiber"]:
        options.append({"kind": "leave_mark", "text": f"contoh tanda {obs.agent_id} hari {obs.day}"})
    if obs.present:
        target = obs.present[rng.next() % len(obs.present)].id
        options.append({"kind": "say", "target_id": target, "text": f"contoh pesan {obs.agent_id} hari {obs.day}"})
    steps = [{"kind": "observe"}, {"kind": "move", "direction": 1, "steps": 1}, {"kind": "no_op"}]
    review = ["message_received"] if rng.next() % 2 else []
    options.append({"kind": "set_plan", "steps": steps[: 1 + rng.next() % 3], "review_on": review})
    return options


def invent(generator: str, obs: NaturalObservation, seed: int) -> dict[str, Any]:
    if generator == "diam":
        return _reply({"kind": "no_op"})
    rng = SplitMix64.from_seed(seed, f"contoh:{obs.agent_id}:{obs.day}")
    options = _feasible(obs, rng)
    return _reply(options[rng.next() % len(options)])

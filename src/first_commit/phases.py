from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .agents import observe
from .cortex import Cortex
from .models import Event, QueueItem, Scenario, WorldState
from .reducer import apply_in_place
from .rng import SplitMix64


class PhaseContext:
    def __init__(self, state: WorldState, scenario: Scenario, item: QueueItem, cortex: Cortex):
        self.state = state
        self.scenario = scenario
        self.cortex = cortex
        self.item = item
        self.events: list[Event] = []

    def emit(self, kind: str, payload: dict[str, Any], cause_id: str | None = None) -> str:
        event = Event(
            event_id=f"{self.item.item_id}-{len(self.events):03d}",
            world_id=self.state.world_id,
            seq=self.state.log_seq + 1,
            day=self.item.day,
            phase=self.item.phase_name,
            kind=kind,
            cause_id=cause_id,
            payload=payload,
        )
        apply_in_place(self.state, event)
        self.events.append(event)
        return event.event_id


def supply(ctx: PhaseContext) -> None:
    rng = SplitMix64.from_hex(ctx.state.rng["market"])
    market_seed = f"{rng.next():016x}"
    ctx.emit("day_opened", {"market_seed": market_seed, "rng": {**ctx.state.rng, "market": rng.hex}})


def observation(ctx: PhaseContext) -> None:
    for obs in [observe(ctx.state, agent_id) for agent_id in sorted(ctx.state.agents)]:
        ctx.emit("observation_frozen", obs.model_dump(mode="json"))


def decision(ctx: PhaseContext) -> None:
    observations = ctx.state.observations
    resolved = {
        agent_id: ctx.cortex.resolve(obs, ctx.state.closed) for agent_id, obs in observations.items() if obs.triggers
    }
    for agent_id in sorted(observations):
        if agent_id in resolved:
            ctx.emit("decision_made", resolved[agent_id])
        else:
            plan = observations[agent_id].plan
            ctx.emit(
                "plan_reused",
                {"agent_id": agent_id, "plan_id": plan.plan_id, "age_days": ctx.item.day - plan.start_day},
                cause_id=ctx.state.agents[agent_id].plan_event_id,
            )


def report(ctx: PhaseContext) -> None:
    ctx.emit("day_closed", {"score": 0})


HANDLERS: dict[str, Callable[[PhaseContext], None]] = {
    "supply": supply,
    "observation": observation,
    "decision": decision,
    "report": report,
}


def process(state: WorldState, scenario: Scenario, cortex: Cortex) -> PhaseContext:
    item = state.queue[0]
    ctx = PhaseContext(state.model_copy(deep=True), scenario, item, cortex)
    handler = HANDLERS.get(item.phase_name)
    if handler:
        handler(ctx)
    ctx.emit("item_done", {"item_id": item.item_id})
    return ctx

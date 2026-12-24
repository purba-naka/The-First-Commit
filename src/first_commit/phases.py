from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .models import Event, QueueItem, Scenario, WorldState
from .reducer import apply_in_place
from .rng import SplitMix64


class PhaseContext:
    def __init__(self, state: WorldState, scenario: Scenario, item: QueueItem):
        self.state = state
        self.scenario = scenario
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


def report(ctx: PhaseContext) -> None:
    ctx.emit("day_closed", {"score": 0})


HANDLERS: dict[str, Callable[[PhaseContext], None]] = {
    "supply": supply,
    "report": report,
}


def process(state: WorldState, scenario: Scenario) -> PhaseContext:
    item = state.queue[0]
    ctx = PhaseContext(state.model_copy(deep=True), scenario, item)
    handler = HANDLERS.get(item.phase_name)
    if handler:
        handler(ctx)
    ctx.emit("item_done", {"item_id": item.item_id})
    return ctx

from __future__ import annotations

from collections.abc import Callable, Iterable

from .models import ITEMS, PHASES, AgentState, Event, QueueItem, RunManifest, WorldState
from .rng import SplitMix64


class ReducerError(Exception):
    pass


class EventGap(ReducerError):
    pass


def day_schedule(day: int) -> list[QueueItem]:
    return [QueueItem(day=day, phase=index) for index in range(len(PHASES))]


def initial_state(manifest: RunManifest) -> WorldState:
    scenario = manifest.scenario
    return WorldState(
        world_id=manifest.world_id,
        horizon=manifest.config.days,
        queue=day_schedule(1),
        rng={"market": SplitMix64.from_seed(manifest.config.seed, "market").hex},
        agents={
            h.agent_id: AgentState(
                agent_id=h.agent_id,
                name=h.name,
                produces=h.produces,
                stock=dict(scenario.initial_stock),
                credits=scenario.initial_credits,
            )
            for h in scenario.households
        },
        capacity=dict(scenario.production),
        last_price={item: None for item in ITEMS},
    )


def _day_opened(s: WorldState, e: Event) -> None:
    s.day = e.day
    s.market_seed = e.payload["market_seed"]
    s.rng = dict(e.payload["rng"])


def _item_done(s: WorldState, e: Event) -> None:
    if not s.queue or s.queue[0].item_id != e.payload["item_id"]:
        raise ReducerError(f"{e.event_id}: {e.payload['item_id']} bukan kepala antrean")
    s.queue.pop(0)


def _day_closed(s: WorldState, e: Event) -> None:
    s.score += e.payload["score"]
    s.announcements = []
    s.observations = {}
    s.settled = {}
    if e.day < s.horizon:
        s.queue = sorted(s.queue + day_schedule(e.day + 1), key=lambda q: q.key)


_HANDLERS: dict[str, Callable[[WorldState, Event], None]] = {
    "day_opened": _day_opened,
    "item_done": _item_done,
    "day_closed": _day_closed,
}


def apply_in_place(state: WorldState, event: Event) -> None:
    if event.world_id != state.world_id:
        raise ReducerError(f"{event.event_id} milik dunia {event.world_id}, bukan {state.world_id}")
    if event.seq <= state.log_seq:
        return
    if event.seq != state.log_seq + 1:
        raise EventGap(f"event urutan {state.log_seq + 1} hilang sebelum {event.event_id}")
    handler = _HANDLERS.get(event.kind)
    if handler is None:
        raise ReducerError(f"{event.event_id}: jenis event {event.kind} tidak dikenal")
    handler(state, event)
    state.log_seq = event.seq


def reduce(state: WorldState, events: Iterable[Event]) -> WorldState:
    new = state.model_copy(deep=True)
    for event in events:
        apply_in_place(new, event)
    return new

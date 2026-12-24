from __future__ import annotations

from collections.abc import Callable, Iterable

from .models import (
    ITEMS,
    PHASES,
    AgentState,
    Announcement,
    Event,
    Observation,
    Plan,
    QueueItem,
    RunManifest,
    WorldState,
)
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


def _supply_changed(s: WorldState, e: Event) -> None:
    s.capacity[e.payload["item"]] = e.payload["per_producer"]
    s.announcements.append(Announcement(**e.payload))
    for agent in s.agents.values():
        if "supply_change" not in agent.triggers:
            agent.triggers.append("supply_change")


def _produced(s: WorldState, e: Event) -> None:
    s.agents[e.payload["agent_id"]].stock[e.payload["item"]] += e.payload["qty"]


def _observation_frozen(s: WorldState, e: Event) -> None:
    agent_id = e.payload["agent_id"]
    s.observations[agent_id] = Observation.model_validate(e.payload)
    s.agents[agent_id].triggers = []


def _decision_made(s: WorldState, e: Event) -> None:
    agent = s.agents[e.payload["actor_id"]]
    plan = Plan.model_validate(e.payload["plan"])
    if agent.plan is None or agent.plan.plan_id != plan.plan_id:
        agent.plan = plan
        agent.plan_event_id = e.event_id
    if e.payload["outcome"] != "budget_denied":
        agent.waiting_since = None
    elif agent.waiting_since is None:
        agent.waiting_since = e.day
    if e.payload["closed"]:
        s.closed[e.payload["decision_id"]] = e.payload["outcome"]


def _attempt_recorded(s: WorldState, e: Event) -> None:
    if e.payload["owner_id"] not in s.agents:
        raise ReducerError(f"{e.event_id}: pemilik attempt {e.payload['owner_id']} tidak dikenal")


def _plan_reused(s: WorldState, e: Event) -> None:
    plan = s.agents[e.payload["agent_id"]].plan
    if plan is None or plan.plan_id != e.payload["plan_id"]:
        raise ReducerError(f"{e.event_id}: rencana {e.payload['plan_id']} tidak aktif")


def _trade_executed(s: WorldState, e: Event) -> None:
    p = e.payload
    seller, buyer = s.agents[p["seller"]], s.agents[p["buyer"]]
    cost = p["qty"] * p["price"]
    if seller is buyer or p["qty"] < 1 or p["price"] < 1:
        raise ReducerError(f"{e.event_id}: transaksi {p['trade_id']} tidak sah")
    if seller.stock[p["item"]] < p["qty"] or buyer.credits < cost:
        raise ReducerError(f"{e.event_id}: stok atau saldo tidak cukup untuk {p['trade_id']}")
    seller.stock[p["item"]] -= p["qty"]
    buyer.stock[p["item"]] += p["qty"]
    buyer.credits -= cost
    seller.credits += cost


def _order_settled(s: WorldState, e: Event) -> None:
    p = e.payload
    s.settled.setdefault(p["agent_id"], []).append({**p, "event_id": e.event_id})
    agent = s.agents[p["agent_id"]]
    if p["side"] == "buy" and p["filled"] < p["requested"] and "trade_failed" not in agent.triggers:
        agent.triggers.append("trade_failed")


def _prices_published(s: WorldState, e: Event) -> None:
    s.last_price = dict(e.payload["last_price"])


def _consumed(s: WorldState, e: Event) -> None:
    agent = s.agents[e.payload["agent_id"]]
    for item, qty in e.payload["consumed"].items():
        agent.stock[item] -= qty
    agent.days_met += e.payload["met"]
    s.met_today[agent.agent_id] = e.payload["met"]


def _stock_discarded(s: WorldState, e: Event) -> None:
    s.agents[e.payload["agent_id"]].stock[e.payload["item"]] -= e.payload["qty"]


def _item_done(s: WorldState, e: Event) -> None:
    if not s.queue or s.queue[0].item_id != e.payload["item_id"]:
        raise ReducerError(f"{e.event_id}: {e.payload['item_id']} bukan kepala antrean")
    s.queue.pop(0)


def _day_closed(s: WorldState, e: Event) -> None:
    s.score += e.payload["score"]
    s.announcements = []
    s.observations = {}
    s.settled = {}
    s.met_today = {}
    if e.day < s.horizon:
        s.queue = sorted(s.queue + day_schedule(e.day + 1), key=lambda q: q.key)


_HANDLERS: dict[str, Callable[[WorldState, Event], None]] = {
    "day_opened": _day_opened,
    "supply_changed": _supply_changed,
    "produced": _produced,
    "observation_frozen": _observation_frozen,
    "decision_made": _decision_made,
    "attempt_recorded": _attempt_recorded,
    "plan_reused": _plan_reused,
    "trade_executed": _trade_executed,
    "order_settled": _order_settled,
    "prices_published": _prices_published,
    "consumed": _consumed,
    "stock_discarded": _stock_discarded,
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

from __future__ import annotations

from collections.abc import Callable, Iterable

from .models import (
    ITEMS,
    PHASES,
    AgentState,
    Announcement,
    Contract,
    Event,
    Observation,
    Plan,
    QueueItem,
    RunManifest,
    Tally,
    WorldState,
)
from .akasha import grant_license, store_memory
from .genesis import apply_archive, apply_birth, apply_portrait, founder_age, founder_traits
from .senate import CIVIC_EVENTS, apply_civic, energy_shares
from .rng import SplitMix64
from .shocks import SHOCK_EVENTS, apply_shock, note_service
from .speech import SPEECH_EVENTS, apply_speech


class ReducerError(Exception):
    pass


class EventGap(ReducerError):
    pass


def missing_event_id(before: Event | None, after: Event | None) -> str:
    if before is None or (before.kind == "item_done" and after is not None):
        return f"{after.event_id.rpartition('-')[0]}-000"
    item, _, index = before.event_id.rpartition("-")
    return f"{item}-{int(index) + 1:03d}"


def check_sequence(events: list[Event], after_seq: int, last_seq: int | None = None) -> None:
    before = None
    for expected, event in enumerate(events, after_seq + 1):
        if event.seq != expected:
            lost = missing_event_id(before, event)
            raise EventGap(f"event {lost} (urutan {expected}) hilang sebelum {event.event_id}")
        before = event
    reached = after_seq + len(events)
    if last_seq is not None and reached < last_seq:
        lost = missing_event_id(before, None) if before else f"urutan {reached + 1}"
        raise EventGap(f"event {lost} (urutan {reached + 1}) hilang di akhir rekaman")


def day_schedule(day: int) -> list[QueueItem]:
    return [QueueItem(day=day, phase=index) for index in range(len(PHASES))]


def initial_state(manifest: RunManifest) -> WorldState:
    scenario, config = manifest.scenario, manifest.config
    state = WorldState(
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
    if config.tracks_energy:
        shares = energy_shares(config, list(state.agents))
        state.sun_ae = config.energy_ae - sum(shares.values()) if config.sun else 0
        for agent_id, agent in state.agents.items():
            agent.energy_ae = shares[agent_id]
            if config.genesis or config.senate:
                agent.traits = founder_traits(config.seed, agent_id)
            if config.genesis:
                agent.born_day = 1 - founder_age(config.seed, agent_id, config.genesis.lifespan_days)
    return state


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
    agent.decisions += e.payload["rule_id"] != "hibernasi"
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
    agent = s.agents[e.payload["owner_id"]]
    spent = e.payload["reserved_ae"] if e.payload["cost_ae"] is None else e.payload["cost_ae"]
    payer = s.agents[e.payload.get("payer_id", agent.agent_id)]
    payer.energy_ae = max(0, payer.energy_ae - spent)
    agent.paid_decisions += not e.payload.get("civic", False)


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


def _contract(s: WorldState, e: Event, *statuses: str) -> Contract:
    contract = s.contracts.get(e.payload["contract_id"])
    if contract is None or contract.status not in statuses:
        raise ReducerError(f"{e.event_id}: kontrak {e.payload['contract_id']} tidak berstatus {'/'.join(statuses)}")
    return contract


def _tender_opened(s: WorldState, e: Event) -> None:
    p = e.payload
    if p["contract_id"] in s.contracts:
        raise ReducerError(f"{e.event_id}: kontrak {p['contract_id']} sudah ada")
    s.contracts[p["contract_id"]] = Contract(
        contract_id=p["contract_id"],
        employer=p["employer"],
        category=p["category"],
        snapshot_hash=p["snapshot_hash"],
        opened_day=e.day,
        deliver_by=p["deliver_by"],
        deadline=p["deadline"],
        min_days_met=p["min_days_met"],
    )


def _bid_placed(s: WorldState, e: Event) -> None:
    _contract(s, e, "open")


def _contract_accepted(s: WorldState, e: Event) -> None:
    contract = _contract(s, e, "open")
    employer, price = s.agents[contract.employer], e.payload["price"]
    if price < 1 or employer.credits < price or e.payload["consultant"] == contract.employer:
        raise ReducerError(f"{e.event_id}: escrow {price} tidak sah")
    employer.credits -= price
    contract.escrow = price
    contract.consultant = e.payload["consultant"]
    contract.status = "accepted"


def _contract_delivered(s: WorldState, e: Event) -> None:
    _contract(s, e, "accepted").status = "delivered"


_VERDICTS = {
    "paid": {"verified": 1, "success": 1, "due": 1, "on_time": 1},
    "refunded": {"verified": 1, "due": 1, "on_time": 1},
    "expired": {"due": 1},
    "breach": {"due": 1, "on_time": 1, "breaches": 1},
    "void": {},
    "no_bid": {},
}


def _contract_settled(s: WorldState, e: Event) -> None:
    p = e.payload
    contract = _contract(s, e, "open", "accepted", "delivered")
    receiver = contract.consultant if p["result"] == "paid" else contract.employer
    if p["amount"] != contract.escrow or p["paid_to"] != receiver:
        raise ReducerError(f"{e.event_id}: pembayaran {p['contract_id']} tidak sesuai kontrak")
    if p["result"] == "paid" and (contract.status != "delivered" or contract.days_met < contract.min_days_met):
        raise ReducerError(f"{e.event_id}: {p['contract_id']} dibayar tanpa bukti")
    s.agents[receiver].credits += contract.escrow
    del s.contracts[p["contract_id"]]
    if p["result"] == "refunded" and "contract_failed" not in s.agents[contract.employer].triggers:
        s.agents[contract.employer].triggers.append("contract_failed")
    gains = _VERDICTS[p["result"]]
    if gains:
        clients = s.trust.setdefault(contract.consultant, {}).setdefault(contract.category, {})
        tally = clients.setdefault(contract.employer, Tally())
        for name, amount in gains.items():
            setattr(tally, name, getattr(tally, name) + amount)


def _memory_written(s: WorldState, e: Event) -> None:
    store_memory(s, e.payload)


def _skill_licensed(s: WorldState, e: Event) -> None:
    try:
        grant_license(s, e.payload, e.day)
    except ValueError as error:
        raise ReducerError(f"{e.event_id}: {error}") from None


def _skill_disabled(s: WorldState, e: Event) -> None:
    if e.payload["skill"] not in s.disabled_skills:
        s.disabled_skills.append(e.payload["skill"])


def _guarded(change: Callable[..., None]) -> Callable[[WorldState, Event], None]:
    def handler(s: WorldState, e: Event) -> None:
        try:
            change(s, e.payload, e.day, e.event_id)
        except (KeyError, ValueError) as error:
            raise ReducerError(f"{e.event_id}: {error}") from None

    return handler


def _civic(s: WorldState, e: Event) -> None:
    try:
        apply_civic(s, e.kind, e.payload, e.day)
    except (KeyError, ValueError) as error:
        raise ReducerError(f"{e.event_id}: {error}") from None


def _by_kind(change: Callable[..., None]) -> Callable[[WorldState, Event], None]:
    def handler(s: WorldState, e: Event) -> None:
        try:
            change(s, e.payload, e.day, e.event_id, e.kind)
        except (KeyError, ValueError) as error:
            raise ReducerError(f"{e.event_id}: {error}") from None

    return handler


def _portrait_written(s: WorldState, e: Event) -> None:
    apply_portrait(s, e.payload, e.day)


def _agent_slept(s: WorldState, e: Event) -> None:
    agent = s.agents[e.payload["agent_id"]]
    agent.status, agent.wake_day, agent.status_since = "dormant", e.payload["wake_day"], e.day


def _agent_woke(s: WorldState, e: Event) -> None:
    agent = s.agents[e.payload["agent_id"]]
    if agent.status != "dormant":
        raise ReducerError(f"{e.event_id}: {agent.agent_id} tidak sedang tidur")
    agent.status, agent.wake_day, agent.status_since = "active", None, e.day


def _status_changed(s: WorldState, e: Event) -> None:
    agent = s.agents[e.payload["agent_id"]]
    agent.status, agent.status_since = e.payload["status"], e.day


def _consumed(s: WorldState, e: Event) -> None:
    agent = s.agents[e.payload["agent_id"]]
    for item, qty in e.payload["consumed"].items():
        agent.stock[item] -= qty
    agent.days_met += e.payload["met"]
    s.met_today[agent.agent_id] = e.payload["met"]
    for contract in s.contracts.values():
        if contract.employer == agent.agent_id and contract.status == "delivered":
            contract.days_met += e.payload["met"]


def _stock_discarded(s: WorldState, e: Event) -> None:
    s.agents[e.payload["agent_id"]].stock[e.payload["item"]] -= e.payload["qty"]


def _item_done(s: WorldState, e: Event) -> None:
    if not s.queue or s.queue[0].item_id != e.payload["item_id"]:
        raise ReducerError(f"{e.event_id}: {e.payload['item_id']} bukan kepala antrean")
    s.queue.pop(0)


def _day_closed(s: WorldState, e: Event) -> None:
    s.score += e.payload["score"]
    note_service(s, e.payload["score"])
    s.announcements = []
    s.observations = {}
    s.settled = {}
    s.met_today = {}
    s.requests = []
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
    "memory_written": _memory_written,
    "skill_licensed": _skill_licensed,
    "skill_disabled": _skill_disabled,
    **dict.fromkeys(CIVIC_EVENTS, _civic),
    **dict.fromkeys(SPEECH_EVENTS, _by_kind(apply_speech)),
    **dict.fromkeys(SHOCK_EVENTS, _by_kind(apply_shock)),
    "agent_born": _guarded(apply_birth),
    "agent_archived": _guarded(apply_archive),
    "agent_slept": _agent_slept,
    "agent_woke": _agent_woke,
    "status_changed": _status_changed,
    "portrait_written": _portrait_written,
    "tender_opened": _tender_opened,
    "bid_placed": _bid_placed,
    "contract_accepted": _contract_accepted,
    "contract_delivered": _contract_delivered,
    "contract_settled": _contract_settled,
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

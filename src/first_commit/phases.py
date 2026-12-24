from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from . import akasha, contracts, genesis, senate, shocks, speech
from .agents import category_of, observe
from .cortex import Cortex
from .market import build_orders, match
from .models import ITEMS, Attempt, Event, Observation, QueueItem, RunConfig, Scenario, WorldState
from .reducer import apply_in_place
from .rng import SplitMix64


class InvariantError(Exception):
    pass


class PhaseContext:
    def __init__(
        self,
        state: WorldState,
        scenario: Scenario,
        item: QueueItem,
        cortex: Cortex,
        config: RunConfig,
        mirror: Callable[[list[Event]], None] | None = None,
    ):
        self.state = state
        self.mirror = mirror
        self.config = config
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
        if self.mirror:
            self.mirror([event])
        return event.event_id


def supply(ctx: PhaseContext) -> None:
    rng = SplitMix64.from_hex(ctx.state.rng["market"])
    market_seed = f"{rng.next():016x}"
    ctx.emit("day_opened", {"market_seed": market_seed, "rng": {**ctx.state.rng, "market": rng.hex}})
    for item in ITEMS:
        now, before = ctx.scenario.capacity(item, ctx.item.day), ctx.state.capacity[item]
        if now != before:
            ctx.emit("supply_changed", {"item": item, "per_producer": now, "previous": before})
    shocks.daily(ctx)
    akasha.note_facts(ctx)
    akasha.offer_licenses(ctx)
    genesis.daily(ctx)
    senate.enact_due(ctx)
    speech.receive_letters(ctx)


def production(ctx: PhaseContext) -> None:
    for agent_id, agent in sorted(ctx.state.agents.items()):
        qty = ctx.state.capacity[agent.produces]
        ctx.emit("produced", {"agent_id": agent_id, "item": agent.produces, "qty": qty})


def observation(ctx: PhaseContext) -> None:
    for obs in [observe(ctx.state, agent_id, ctx.cortex.strategy) for agent_id in sorted(ctx.state.agents)]:
        if ctx.config.memory:
            obs = obs.model_copy(update={"memories": akasha.recall(ctx.state, obs)})
        ctx.emit("observation_frozen", obs.recorded())


def _bound(ctx: PhaseContext, agent_id: str) -> bool:
    plan = ctx.state.agents[agent_id].plan
    return plan is not None and plan.active(ctx.item.day) and contracts.held_by_contract(ctx.state, agent_id)


def _resolve(ctx: PhaseContext, obs: Observation) -> tuple[dict[str, Any], Attempt | None]:
    cortex, status = ctx.cortex, ctx.state.agents[obs.agent_id].status
    if status == "dormant":
        return cortex.apply_rule(obs, cortex.policy(obs).model_copy(update={"valid_days": 7}), "hibernasi"), None
    skilled = akasha.licensed_action(ctx, obs)
    if skilled:
        return ctx.cortex.apply_rule(obs, *skilled), None
    if status == "instinctive" or (status == "conservative" and category_of(obs.triggers) == "routine"):
        return cortex.apply_rule(obs, cortex.policy(obs), cortex.policy_name), None
    advised = contracts.engage(ctx, obs) if contracts.wants_help(ctx, obs) else None
    return advised or ctx.cortex.resolve(obs, ctx.state.closed)


def _asleep(ctx: PhaseContext, agent_id: str) -> bool:
    agent = ctx.state.agents[agent_id]
    return agent.status == "dormant" and agent.plan is not None and agent.plan.active(ctx.item.day)


def decision(ctx: PhaseContext) -> None:
    genesis.write_portraits(ctx)
    senate.civic_round(ctx)
    speech.talk(ctx)
    observations = ctx.state.observations
    agents = ctx.state.agents
    queue = sorted(
        (agent_id for agent_id, obs in observations.items() if obs.triggers and not _bound(ctx, agent_id) and not _asleep(ctx, agent_id)),
        key=lambda agent_id: (agents[agent_id].waiting_since or ctx.item.day, agent_id),
    )
    resolved = {agent_id: _resolve(ctx, observations[agent_id]) for agent_id in queue}
    for agent_id in sorted(observations):
        if agent_id in resolved:
            payload, attempt = resolved[agent_id]
            made = ctx.emit("decision_made", payload)
            if payload["reason"] in ("saldo_agent", "alokasi_agent"):
                genesis.feel_shortage_of_energy(ctx, agent_id)
            if attempt:
                payer = {"payer_id": payload["advisor_id"]} if ctx.config.tracks_energy and "advisor_id" in payload else {}
                ctx.emit(
                    "attempt_recorded",
                    {
                        "owner_id": agent_id,
                        "decision_id": payload["decision_id"],
                        **payer,
                        **attempt.model_dump(mode="json"),
                    },
                    cause_id=made,
                )
        else:
            plan = observations[agent_id].plan
            ctx.emit(
                "plan_reused",
                {"agent_id": agent_id, "plan_id": plan.plan_id, "age_days": ctx.item.day - plan.start_day},
                cause_id=ctx.state.agents[agent_id].plan_event_id,
            )


def trade(ctx: PhaseContext) -> None:
    agents = ctx.state.agents
    orders = build_orders(ctx.state)
    credits = {agent_id: agent.credits for agent_id, agent in agents.items()}
    trades = match(orders, credits, ctx.state.market_seed, ctx.item.day)
    for done in trades:
        ctx.emit("trade_executed", asdict(done), cause_id=agents[done.buyer].plan_event_id)
    for done, heard in speech.fulfil(ctx):
        ctx.emit("trade_executed", asdict(done), cause_id=heard)
    for order in orders:
        ctx.emit("order_settled", asdict(order), cause_id=agents[order.agent_id].plan_event_id)
    latest = {done.item: done.price for done in trades}
    ctx.emit("prices_published", {"last_price": {**ctx.state.last_price, **latest}})


def _explain_shortage(ctx: PhaseContext, agent_id: str, item: str) -> dict[str, Any]:
    plan = ctx.state.agents[agent_id].plan
    order = next((o for o in ctx.state.settled.get(agent_id, []) if o["item"] == item), None)
    return {
        "item": item,
        "reason": order["reason"] or "order_too_small" if order else "no_order",
        "order_event_id": order["event_id"] if order else None,
        "trade_ids": order["trade_ids"] if order else [],
        "plan_id": plan.plan_id,
        "decision_id": plan.decision_id,
        "plan_origin": plan.origin,
    }


def consumption(ctx: PhaseContext) -> None:
    cap = ctx.scenario.storage_cap
    for agent_id, agent in sorted(ctx.state.agents.items()):
        eaten = {item: min(1, agent.stock[item]) for item in ITEMS}
        shortages = [_explain_shortage(ctx, agent_id, item) for item in ITEMS if not eaten[item]]
        cause = next((s["order_event_id"] for s in shortages if s["order_event_id"]), agent.plan_event_id)
        ctx.emit(
            "consumed",
            {"agent_id": agent_id, "consumed": eaten, "met": not shortages, "shortages": shortages},
            cause_id=cause if shortages else None,
        )
        for item in ITEMS:
            if cap is not None and agent.stock[item] > cap:
                ctx.emit("stock_discarded", {"agent_id": agent_id, "item": item, "qty": agent.stock[item] - cap})
    _remember_day(ctx)


def _remember_day(ctx: PhaseContext) -> None:
    akasha.note_experiences(ctx)
    akasha.pass_stories(ctx)


def report(ctx: PhaseContext) -> None:
    contracts.settle_due(ctx)
    met = sorted(agent_id for agent_id, ok in ctx.state.met_today.items() if ok)
    ctx.emit("day_closed", {"score": len(met), "met": met})


HANDLERS: dict[str, Callable[[PhaseContext], None]] = {
    "supply": supply,
    "production": production,
    "observation": observation,
    "decision": decision,
    "trade": trade,
    "consumption": consumption,
    "report": report,
}


def check_invariants(state: WorldState, scenario: Scenario) -> None:
    total = sum(agent.credits for agent in state.agents.values())
    total += sum(contract.escrow for contract in state.contracts.values())
    if total != scenario.initial_credits * len(scenario.households):
        raise InvariantError(f"hari {state.day}: total Credits menjadi {total}")
    for agent in state.agents.values():
        if agent.credits < 0 or min(agent.stock.values()) < 0:
            raise InvariantError(f"hari {state.day}: saldo atau stok {agent.agent_id} negatif")


def process(
    state: WorldState,
    scenario: Scenario,
    cortex: Cortex,
    config: RunConfig,
    mirror: Callable[[list[Event]], None] | None = None,
) -> PhaseContext:
    item = state.queue[0]
    ctx = PhaseContext(state.model_copy(deep=True), scenario, item, cortex, config, mirror)
    handler = HANDLERS.get(item.phase_name)
    if handler:
        handler(ctx)
    ctx.emit("item_done", {"item_id": item.item_id})
    check_invariants(ctx.state, scenario)
    return ctx

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from pydantic import ValidationError

from .models import (
    ACTION,
    BuyOrder,
    Category,
    KeepPlan,
    Observation,
    Plan,
    SellOrder,
    SetPlan,
    Strategy,
    Trigger,
    WorldState,
)

Policy = Callable[[Observation], SetPlan]
CRISIS_TRIGGERS = frozenset({"supply_change", "trade_failed", "contract_failed"})


def category_of(triggers: Iterable[str]) -> Category:
    return "crisis" if CRISIS_TRIGGERS & set(triggers) else "routine"


class InvalidAction(ValueError):
    pass


def split_triggers(plan: Plan | dict | None, triggers: Iterable[str]) -> dict[str, list[str]]:
    chosen = set() if plan is None else set(plan["review_on"] if isinstance(plan, dict) else plan.review_on)
    mine = [t for t in triggers if t in chosen or t == "plan_expired"]
    return {"agent_triggers": mine, "protocol_triggers": [t for t in triggers if t not in mine]}


def pending_triggers(state: WorldState, agent_id: str, strategy: Strategy | None = None) -> list[Trigger]:
    agent = state.agents[agent_id]
    if agent.plan is None:
        return ["no_plan"]
    triggers: list[Trigger] = [
        t for t in agent.triggers if strategy in ("planned", "daily") or t == "contract_failed" or t in agent.plan.review_on
    ]
    if not agent.plan.active(state.day):
        triggers.insert(0, "plan_expired")
    if strategy == "daily":
        triggers.append("daily")
    return triggers


def observe(state: WorldState, agent_id: str, strategy: Strategy | None = None) -> Observation:
    agent = state.agents[agent_id]
    return Observation(
        observation_id=f"{agent_id}-o{state.day:04d}",
        day=state.day,
        agent_id=agent_id,
        produces=agent.produces,
        stock=dict(agent.stock),
        credits=agent.credits,
        last_price=dict(state.last_price),
        announcements=list(state.announcements),
        plan=agent.plan,
        triggers=pending_triggers(state, agent_id, strategy),
        traits=dict(agent.traits),
        portrait=agent.portrait.text if agent.portrait else None,
    )


def other_item(item: str) -> str:
    return "water" if item == "food" else "food"


def baseline(obs: Observation) -> SetPlan:
    return SetPlan(
        sell=SellOrder(item=obs.produces, qty_per_day=2, price=1, keep=1),
        buy=BuyOrder(item=other_item(obs.produces), qty_per_day=1, price=1),
        valid_days=7,
        review_on=["supply_change", "trade_failed"],
    )


def fallback(obs: Observation) -> SetPlan:
    return baseline(obs).model_copy(update={"valid_days": 1, "review_on": []})


HOARD_TARGET = 5
HOARD_MAX_BUY = 3


def hoarder(obs: Observation) -> SetPlan:
    wanted_item = other_item(obs.produces)
    wanted = min(HOARD_MAX_BUY, HOARD_TARGET + 1 - obs.stock[wanted_item])
    return SetPlan(
        sell=SellOrder(item=obs.produces, qty_per_day=2, price=1, keep=1),
        buy=BuyOrder(item=wanted_item, qty_per_day=wanted, price=1) if wanted > 0 else None,
        valid_days=1,
    )


def planner(obs: Observation) -> SetPlan:
    wanted_item = other_item(obs.produces)
    return SetPlan(
        sell=SellOrder(item=obs.produces, qty_per_day=2, price=1, keep=1),
        buy=BuyOrder(item=wanted_item, qty_per_day=2 if obs.stock[wanted_item] < HOARD_TARGET else 1, price=1),
        valid_days=7,
        review_on=["supply_change", "trade_failed"],
    )


def bidder(obs: Observation) -> SetPlan:
    plan = planner(obs)
    return plan.model_copy(update={"buy": plan.buy.model_copy(update={"price": 3})})


def instinct(obs: Observation) -> SetPlan:
    thrift, patience, courage, sharing = (
        obs.traits.get(name, 500) for name in ("hemat", "sabar", "berani", "kerja_sama")
    )
    item = other_item(obs.produces)
    days = 1 + 6 * patience // 1000
    target = 1 + 4 * thrift // 1000
    missing = max(0, target + days - obs.stock[item])
    wanted = min(3, -(-missing // days))
    return SetPlan(
        sell=SellOrder(
            item=obs.produces, qty_per_day=1 + 2 * sharing // 1000, price=1, keep=3 - 2 * sharing // 1000
        ),
        buy=BuyOrder(item=item, qty_per_day=wanted, price=1 + 2 * courage // 1000) if wanted else None,
        valid_days=days,
        review_on=["supply_change", "trade_failed"],
    )


def idle(obs: Observation) -> SetPlan:
    return SetPlan(valid_days=7)


POLICIES: dict[str, Policy] = {"baseline": baseline, "hoarder": hoarder, "planner": planner, "bidder": bidder, "idle": idle, "instinct": instinct}


def parse_action(body: Any, obs: Observation) -> SetPlan | KeepPlan:
    try:
        action = ACTION.validate_json(body) if isinstance(body, str) else ACTION.validate_python(body)
    except ValidationError as error:
        raise InvalidAction(",".join(sorted({e["type"] for e in error.errors()}))) from None
    if isinstance(action, KeepPlan) and not (obs.plan and obs.plan.active(obs.day)):
        raise InvalidAction("tidak_ada_rencana_aktif")
    return action

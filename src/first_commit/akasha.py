from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from .models import (
    RULES_VERSION,
    BuyOrder,
    License,
    Memory,
    Observation,
    Recall,
    Scenario,
    SellOrder,
    SetPlan,
    Skill,
    SkillRule,
    StoryClaims,
    WorldState,
)
from .rng import SplitMix64

if TYPE_CHECKING:
    from .phases import PhaseContext

MEMORIES_PER_AGENT = 20
FACTS_KEPT = 20
MEMORY_LIFE_DAYS = 30
RECALL_TOKENS = 120
RECALL_ITEMS = 4
STORY_GENERATIONS = 8
STORY_CHANGE_PERCENT = 30
ITEM_TEXT = {"food": "pangan", "water": "air"}
OUTCOME_TEXT = {
    "no_offer": "tidak ada penawaran tersisa",
    "price_above_bid": "tawaran terlalu rendah",
    "insufficient_credits": "saldo tidak cukup",
}
TRIGGER_WORDS = {
    "supply_change": "produksi pasokan berubah",
    "trade_failed": "beli gagal penawaran",
    "contract_failed": "kontrak gagal",
    "plan_expired": "beli",
    "no_plan": "beli",
    "daily": "beli",
}


def token_count(text: str) -> int:
    return -(-len(text) // 3)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", text.lower()))


def recall_candidates(state: WorldState, obs: Observation) -> list[Memory]:
    query = _words(" ".join([ITEM_TEXT[i] for i in obs.stock] + [TRIGGER_WORDS[t] for t in obs.triggers]))
    pool = [*state.memories.get(obs.agent_id, []), *state.facts]
    ranked = sorted(
        (
            (len(query & _words(m.text)), m.day, m.memory_id, m)
            for m in pool
            if m.kind in ("pengalaman", "fakta") and m.rules_version == RULES_VERSION and obs.day <= m.expires_day
        ),
        key=lambda entry: (-entry[0], -entry[1], entry[2]),
    )
    return [memory for score, _, _, memory in ranked if score]


def recall(state: WorldState, obs: Observation) -> list[Recall]:
    chosen, spent = [], 0
    for memory in recall_candidates(state, obs):
        size = token_count(memory.text)
        if len(chosen) == RECALL_ITEMS:
            break
        if spent + size <= RECALL_TOKENS:
            chosen.append(Recall(memory_id=memory.memory_id, text=memory.text))
            spent += size
    return chosen


def _remember(ctx: PhaseContext, owner: str | None, kind: str, text: str, sources: list[str], **extra: Any) -> None:
    count = sum(e.kind == "memory_written" for e in ctx.events)
    ctx.emit(
        "memory_written",
        Memory(
            memory_id=f"m{ctx.item.day:04d}-{ctx.item.phase_name[:3]}-{count:03d}",
            owner=owner,
            kind=kind,
            day=ctx.item.day,
            text=text,
            source_event_ids=sources,
            rules_version=RULES_VERSION,
            expires_day=ctx.item.day + MEMORY_LIFE_DAYS,
            **extra,
        ).model_dump(mode="json"),
        cause_id=sources[0] if sources else None,
    )


def note_facts(ctx: PhaseContext) -> None:
    if not ctx.config.memory:
        return
    for event in [e for e in ctx.events if e.kind == "supply_changed"]:
        p = event.payload
        text = (
            f"Hari {event.day}: produksi {ITEM_TEXT[p['item']]} per produsen berubah "
            f"dari {p['previous']} menjadi {p['per_producer']}."
        )
        _remember(ctx, None, "fakta", text, [event.event_id])


def note_experiences(ctx: PhaseContext) -> None:
    if not ctx.config.memory:
        return
    for agent_id in sorted(ctx.state.agents):
        for order in ctx.state.settled.get(agent_id, []):
            if order["side"] != "buy" or order["filled"] >= order["requested"]:
                continue
            text = (
                f"Hari {ctx.item.day}: beli {order['requested']} {ITEM_TEXT[order['item']]} pada harga "
                f"{order['price']}, dapat {order['filled']}, {OUTCOME_TEXT.get(order['reason'], 'tidak terpenuhi')}."
            )
            _remember(ctx, agent_id, "pengalaman", text, [order["event_id"]])


def _value(name: str, obs: Observation, supply: dict[str, int]) -> int | None:
    own = obs.produces
    other = "water" if own == "food" else "food"
    return {
        "stock.own": obs.stock[own],
        "stock.other": obs.stock[other],
        "credits": obs.credits,
        "last_price.own": obs.last_price[own],
        "last_price.other": obs.last_price[other],
        "supply.own": supply[own],
        "supply.other": supply[other],
    }[name]


def _holds(rule: SkillRule, obs: Observation, supply: dict[str, int]) -> bool:
    for test in rule.when:
        value = _value(test.left, obs, supply)
        if value is None:
            return False
        if not {
            "<": value < test.right,
            "<=": value <= test.right,
            ">": value > test.right,
            ">=": value >= test.right,
            "==": value == test.right,
        }[test.op]:
            return False
    return True


def prerequisites_met(skill: Skill, obs: Observation, scenario: Scenario) -> bool:
    needs = skill.prerequisites
    prices = [p for p in obs.last_price.values() if p is not None]
    return (
        needs.rules_version == RULES_VERSION
        and (scenario.storage_cap is None or scenario.storage_cap >= needs.min_storage)
        and all(p <= needs.max_price for p in prices)
    )


def run_skill(skill: Skill, obs: Observation, scenario: Scenario, supply: dict[str, int]) -> SetPlan | None:
    if not prerequisites_met(skill, obs, scenario):
        return None
    rule = next((r for r in skill.rules if _holds(r, obs, supply)), None)
    if rule is None:
        return None
    own = obs.produces
    other = "water" if own == "food" else "food"
    return SetPlan(
        sell=SellOrder(item=own, **rule.sell.model_dump()) if rule.sell else None,
        buy=BuyOrder(item=other, **rule.buy.model_dump()) if rule.buy else None,
        valid_days=rule.valid_days,
        review_on=[],
    )


def licensed_action(ctx: PhaseContext, obs: Observation) -> tuple[SetPlan, str] | None:
    for key, held in sorted(ctx.state.licenses.get(obs.agent_id, {}).items()):
        if key in ctx.state.disabled_skills or obs.day > held.expires_day:
            continue
        action = run_skill(held.skill, obs, ctx.scenario, ctx.state.capacity)
        if action:
            return action, f"skill:{key}"
    return None


def offer_licenses(ctx: PhaseContext) -> None:
    config, day = ctx.config, ctx.item.day
    for key, last_day in sorted(config.skill_shutdown.items()):
        if day == last_day:
            ctx.emit("skill_disabled", {"skill": key, "reason": "dinonaktifkan operator"})
    for skill in config.skills:
        for agent_id in config.skill_users:
            if agent_id not in ctx.state.agents or skill.author not in ctx.state.agents:
                continue
            if skill.key in ctx.state.disabled_skills or skill.key in ctx.state.licenses.get(agent_id, {}):
                continue
            if config.author_leaves_on is not None and day >= config.author_leaves_on:
                continue
            fee = 0 if agent_id == skill.author else skill.fee
            if ctx.state.agents[agent_id].credits < fee:
                continue
            ctx.emit(
                "skill_licensed",
                {
                    "licensee": agent_id,
                    "author": skill.author,
                    "fee": fee,
                    "expires_day": day + skill.license_days - 1,
                    "skill": skill.model_dump(mode="json"),
                },
            )


def story_claims(ctx: PhaseContext) -> tuple[StoryClaims, str] | None:
    for event in ctx.events:
        if event.kind == "consumed" and not event.payload["met"]:
            item = event.payload["shortages"][0]["item"]
            count = sum(not ok for ok in ctx.state.met_today.values())
            claims = StoryClaims(day=event.day, place="Pasar Fajar", item=item, households=max(1, count))
            return claims, event.event_id
    return None


def tell(claims: StoryClaims) -> str:
    return (
        f"Pada hari {claims.day}, {claims.households} rumah di {claims.place} "
        f"kehabisan {ITEM_TEXT[claims.item]}."
    )


def retell(claims: StoryClaims, seed: int, story_id: str, generation: int) -> StoryClaims:
    rng = SplitMix64.from_seed(seed, f"{story_id}:{generation}")

    def changes() -> bool:
        return rng.next() % 100 < STORY_CHANGE_PERCENT

    return StoryClaims(
        day=max(1, claims.day + (rng.next() % 5) - 2) if changes() else claims.day,
        place="Kota Lama" if changes() and changes() else claims.place,
        item=("food" if claims.item == "water" else "water") if changes() and changes() else claims.item,
        households=claims.households + 1 + rng.next() % 3 if changes() else claims.households,
    )


def fidelity(original: StoryClaims, version: StoryClaims) -> tuple[int, list[str]]:
    before, after = original.model_dump(), version.model_dump()
    changed = [name for name in before if before[name] != after[name]]
    return 100 * (len(before) - len(changed)) // len(before), changed


def pass_stories(ctx: PhaseContext) -> None:
    if not ctx.config.storytelling:
        return
    agents = sorted(ctx.state.agents)
    if not ctx.state.stories:
        found = story_claims(ctx)
        if found:
            claims, event_id = found
            witness = next(e.payload["agent_id"] for e in ctx.events if e.event_id == event_id)
            _story(ctx, witness, claims, f"s{ctx.item.day:04d}", 0, event_id)
        return
    for story_id, m in sorted(ctx.state.stories.items()):
        if m.generation < STORY_GENERATIONS and m.day < ctx.item.day:
            place = agents.index(m.owner) if m.owner in agents else -1
            listener = agents[(place + 1) % len(agents)]
            claims = retell(m.claims, ctx.config.seed, story_id, m.generation + 1)
            _story(ctx, listener, claims, story_id, m.generation + 1, m.source_event_ids[0])


def _story(
    ctx: PhaseContext, owner: str, claims: StoryClaims, story_id: str, generation: int, event_id: str
) -> None:
    _remember(
        ctx, owner, "cerita", tell(claims), [event_id], story_id=story_id, generation=generation, claims=claims
    )


def store_memory(state: WorldState, payload: dict[str, Any]) -> None:
    memory = Memory.model_validate(payload)
    if memory.owner is None:
        state.facts = [*state.facts, memory][-FACTS_KEPT:]
    else:
        kept = [*state.memories.get(memory.owner, []), memory]
        state.memories[memory.owner] = kept[-MEMORIES_PER_AGENT:]
    if memory.story_id:
        state.stories[memory.story_id] = memory


def grant_license(state: WorldState, payload: dict[str, Any], day: int) -> None:
    skill, fee = Skill.model_validate(payload["skill"]), payload["fee"]
    buyer, author = state.agents[payload["licensee"]], state.agents[payload["author"]]
    if fee < 0 or buyer.credits < fee:
        raise ValueError(f"royalti {fee} tidak sah untuk {payload['licensee']}")
    buyer.credits -= fee
    author.credits += fee
    held = License(skill=skill, licensed_day=day, expires_day=payload["expires_day"])
    state.licenses.setdefault(payload["licensee"], {})[skill.key] = held

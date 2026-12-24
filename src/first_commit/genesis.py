from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from .models import (
    TRAITS,
    AgentState,
    Birth,
    Gift,
    GenesisSpec,
    Memory,
    Portrait,
    RULES_VERSION,
    WorldState,
)
from .rng import SplitMix64

if TYPE_CHECKING:
    from .phases import PhaseContext

RECOVERY_DAYS = 10
PORTRAIT_EVERY = 30
PORTRAIT_LENGTH = 200
STEP_DOWN = {"active": "conservative", "conservative": "instinctive"}
STEP_UP = {"instinctive": "conservative", "conservative": "active"}
CHILD_NAMES = (
    "Arum Bagas Citra Dimas Elok Fajar Gita Hari Indah Jaya Kirana Lintang Mega Nanda Okta Putri Rangga Satria "
    "Tari Utami Vira Wira Yuda Zahra Ayu Bayu Candra Dewi Endah Galih"
).split()
TRAIT_TEXT = {
    "hemat": "menyimpan cadangan",
    "sabar": "merencanakan jauh ke depan",
    "berani": "berani menawar tinggi",
    "kerja_sama": "berbagi dengan tetangga",
    "ingin_tahu": "mencari cara baru",
}


def founder_traits(seed: int, agent_id: str) -> dict[str, int]:
    rng = SplitMix64.from_seed(seed, f"founder:{agent_id}")
    return {trait: rng.next() % 1001 for trait in TRAITS}


def founder_age(seed: int, agent_id: str, lifespan: int) -> int:
    return SplitMix64.from_seed(seed, f"age:{agent_id}").next() % max(1, lifespan * 6 // 10)


def inherit(
    spec: GenesisSpec, seed: int, child_id: str, parents: list[dict[str, int]]
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    rng = SplitMix64.from_seed(seed, f"traits:{child_id}")
    traits, record = {}, []
    for trait in TRAITS:
        average = sum(p[trait] for p in parents) // len(parents)
        roll, shift, free = rng.next() % 100, rng.next() % (2 * spec.mutation_step + 1), rng.next() % 1001
        mutated = spec.heredity == "mutate" and roll < spec.mutation_percent
        if spec.heredity == "random":
            value = free
        else:
            value = min(1000, max(0, average + shift - spec.mutation_step)) if mutated else average
        traits[trait] = value
        record.append({"trait": trait, "before": average, "after": value, "mutated": mutated})
    return traits, record


def _age(agent: AgentState, day: int) -> int:
    return day - agent.born_day


def _related(a: AgentState, b: AgentState) -> bool:
    return a.agent_id in b.parents or b.agent_id in a.parents or bool(set(a.parents) & set(b.parents))


def _can_give(agent: AgentState, spec: GenesisSpec) -> bool:
    return (
        all(agent.stock[item] >= qty + spec.reserve_stock for item, qty in spec.gift_stock.items())
        and agent.credits >= spec.gift_credits
    )


def _gift(agent: AgentState, spec: GenesisSpec) -> Gift:
    return Gift(
        giver=agent.agent_id,
        stock=dict(spec.gift_stock),
        credits=spec.gift_credits,
        energy_ae=agent.energy_ae * spec.gift_energy_percent // 100,
    )


def _next_child(state: WorldState) -> tuple[str, str]:
    number = len(state.agents) + len(state.archive) + 1
    index = number - 1
    name = CHILD_NAMES[index % len(CHILD_NAMES)]
    round_number = index // len(CHILD_NAMES)
    return f"h{number:02d}", name if not round_number else f"{name} {round_number + 1}"


def _scarcer_trade(state: WorldState, fallback: str) -> str:
    counts = {item: sum(a.produces == item for a in state.agents.values()) for item in ("food", "water")}
    if counts["food"] == counts["water"]:
        return fallback
    return min(counts, key=lambda item: counts[item])


def _emit_birth(ctx: PhaseContext, parents: list[AgentState], ancestor: AgentState | None = None) -> None:
    spec, state = ctx.config.genesis, ctx.state
    child_id, name = _next_child(state)
    models = [ancestor] if ancestor else parents
    traits, record = inherit(spec, ctx.config.seed, child_id, [m.traits for m in models])
    source = next((m.portrait for m in models if m.portrait), None)
    portrait = Portrait(text=source.text, version=1, written_day=ctx.item.day, origin="warisan") if source else None
    ctx.emit(
        "agent_born",
        Birth(
            agent_id=child_id,
            name=name,
            produces=_scarcer_trade(state, parents[0].produces),
            generation=max(m.generation for m in models) + 1,
            parents=[p.agent_id for p in parents] if not ancestor else [ancestor.agent_id],
            traits=traits,
            inheritance=record,
            gifts=[_gift(p, spec) for p in parents],
            portrait=portrait,
            ancestor=ancestor.agent_id if ancestor else None,
        ).model_dump(mode="json"),
    )


def _wake(ctx: PhaseContext) -> None:
    day = ctx.item.day
    for agent_id, agent in sorted(ctx.state.agents.items()):
        if agent.status == "dormant" and agent.wake_day is not None and day >= agent.wake_day:
            ctx.emit("agent_woke", {"agent_id": agent_id})
        elif agent.status in STEP_UP and day - agent.status_since >= RECOVERY_DAYS:
            _change(ctx, agent_id, STEP_UP[agent.status], "masa pemulihan selesai")
    for agent_id, (start, wake_day) in sorted(ctx.config.genesis.naps.items()):
        if day == start and agent_id in ctx.state.agents:
            ctx.emit("agent_slept", {"agent_id": agent_id, "wake_day": wake_day})


def _change(ctx: PhaseContext, agent_id: str, status: str, reason: str) -> None:
    ctx.emit("status_changed", {"agent_id": agent_id, "status": status, "reason": reason})


def feel_shortage_of_energy(ctx: PhaseContext, agent_id: str) -> None:
    agent = ctx.state.agents[agent_id]
    if ctx.config.genesis and agent.status in STEP_DOWN:
        _change(ctx, agent_id, STEP_DOWN[agent.status], "jatah energi habis")


def _split(total: int, count: int) -> list[int]:
    return [total // count + (index < total % count) for index in range(count)]


def _farewell(agent: AgentState) -> str:
    if agent.portrait:
        return agent.portrait.text
    strongest = max(TRAITS, key=lambda trait: (agent.traits.get(trait, 0), trait))
    return f"Pesan {agent.name}: hidupku bertumpu pada {TRAIT_TEXT[strongest]}."


def _archive(ctx: PhaseContext) -> None:
    from .contracts import close_for_departure

    day = ctx.item.day
    for agent_id, agent in sorted(ctx.state.agents.items()):
        if _age(agent, day) < ctx.config.genesis.lifespan_days or len(ctx.state.agents) < 2:
            continue
        close_for_departure(ctx, agent_id)
        agent = ctx.state.agents[agent_id]
        others = [a for a in sorted(ctx.state.agents) if a != agent_id]
        heirs = [a for a in others if agent_id in ctx.state.agents[a].parents] or others
        parts = {
            "food": _split(agent.stock["food"], len(heirs)),
            "water": _split(agent.stock["water"], len(heirs)),
            "credits": _split(agent.credits, len(heirs)),
            "energy_ae": _split(agent.energy_ae, len(heirs)),
        }
        ctx.emit(
            "agent_archived",
            {
                "agent_id": agent_id,
                "reason": f"usia {_age(agent, day)} hari",
                "message": _farewell(agent),
                "shares": [
                    {
                        "receiver": heir,
                        "stock": {"food": parts["food"][i], "water": parts["water"][i]},
                        "credits": parts["credits"][i],
                        "energy_ae": parts["energy_ae"][i],
                    }
                    for i, heir in enumerate(heirs)
                ],
            },
        )


def _births(ctx: PhaseContext) -> None:
    spec, day = ctx.config.genesis, ctx.item.day
    for archived_id, when in sorted(spec.revivals.items()):
        ancestor = ctx.state.archive.get(archived_id)
        folk = [*ctx.state.agents.values(), *ctx.state.archive.values()]
        if ancestor is None or day < when or any(a.ancestor == archived_id for a in folk):
            continue
        if len(ctx.state.agents) < spec.max_population:
            sponsors = [a for _, a in sorted(ctx.state.agents.items()) if _can_give(a, spec)][:2]
            if len(sponsors) == 2:
                _emit_birth(ctx, sponsors, ancestor)
    if len(ctx.state.agents) >= spec.max_population:
        return
    ready = [
        agent
        for _, agent in sorted(ctx.state.agents.items())
        if agent.status in ("active", "conservative")
        and _age(agent, day) >= spec.maturity_days
        and (agent.last_birth_day is None or day - agent.last_birth_day >= spec.birth_gap_days)
        and _can_give(agent, spec)
    ]
    ready = SplitMix64.from_seed(ctx.config.seed, f"pair:{day}").shuffled(ready)
    for index, first in enumerate(ready):
        partner = next((other for other in ready[index + 1 :] if not _related(first, other)), None)
        if partner:
            _emit_birth(ctx, [first, partner])
            return


def daily(ctx: PhaseContext) -> None:
    if ctx.config.genesis:
        _wake(ctx)
        _archive(ctx)
        _births(ctx)


def apply_birth(state: WorldState, payload: dict[str, Any], day: int, event_id: str) -> None:
    birth = Birth.model_validate(payload)
    if birth.agent_id in state.agents or birth.agent_id in state.archive:
        raise ValueError(f"{birth.agent_id} sudah ada")
    if len({gift.giver for gift in birth.gifts}) != len(birth.gifts) or not birth.gifts:
        raise ValueError("kelahiran butuh pemberi yang berbeda")
    for gift in birth.gifts:
        giver = state.agents[gift.giver]
        short = any(giver.stock[item] < qty for item, qty in gift.stock.items())
        if short or giver.credits < gift.credits or giver.energy_ae < gift.energy_ae:
            raise ValueError(f"{gift.giver} tidak mampu membiayai kelahiran")
    child = AgentState(
        agent_id=birth.agent_id,
        name=birth.name,
        produces=birth.produces,
        stock={"food": 0, "water": 0},
        credits=0,
        generation=birth.generation,
        parents=birth.parents,
        born_day=day,
        traits=birth.traits,
        portrait=birth.portrait,
        ancestor=birth.ancestor,
    )
    for gift in birth.gifts:
        giver = state.agents[gift.giver]
        for item, qty in gift.stock.items():
            giver.stock[item] -= qty
            child.stock[item] += qty
        giver.credits -= gift.credits
        child.credits += gift.credits
        giver.energy_ae -= gift.energy_ae
        child.energy_ae += gift.energy_ae
        giver.last_birth_day = day
    state.agents[child.agent_id] = child


def apply_archive(state: WorldState, payload: dict[str, Any], day: int, event_id: str) -> None:
    agent = state.agents[payload["agent_id"]]
    shares = payload["shares"]
    for item in ("food", "water"):
        if sum(s["stock"][item] for s in shares) != agent.stock[item]:
            raise ValueError(f"warisan {item} {agent.agent_id} tidak habis terbagi")
    if sum(s["credits"] for s in shares) != agent.credits or sum(s["energy_ae"] for s in shares) != agent.energy_ae:
        raise ValueError(f"warisan {agent.agent_id} tidak habis terbagi")
    if any(agent.agent_id in (c.employer, c.consultant) for c in state.contracts.values()):
        raise ValueError(f"{agent.agent_id} masih punya kontrak")
    for index, share in enumerate(shares):
        heir = state.agents[share["receiver"]]
        for item, qty in share["stock"].items():
            heir.stock[item] += qty
        heir.credits += share["credits"]
        heir.energy_ae += share["energy_ae"]
        if agent.agent_id in heir.parents:
            for key, held in state.licenses.get(agent.agent_id, {}).items():
                state.licenses.setdefault(heir.agent_id, {}).setdefault(key, held)
            note = Memory(
                memory_id=f"{event_id}-w{index}",
                owner=heir.agent_id,
                kind="wasiat",
                day=day,
                text=payload["message"][:300],
                source_event_ids=[event_id],
                rules_version=RULES_VERSION,
                expires_day=day + 3650,
            )
            state.memories[heir.agent_id] = [*state.memories.get(heir.agent_id, []), note]
    for group in state.groups.values():
        group.members = [m for m in group.members if m != agent.agent_id]
    del state.agents[agent.agent_id]
    state.licenses.pop(agent.agent_id, None)
    state.memories.pop(agent.agent_id, None)
    agent.status = "archived"
    agent.stock = {"food": 0, "water": 0}
    agent.credits = agent.energy_ae = 0
    agent.plan = None
    state.archive[agent.agent_id] = agent


class PortraitRejected(ValueError):
    pass


def parse_portrait(body: Any) -> str | None:
    try:
        data = json.loads(body) if isinstance(body, str) else body
    except ValueError:
        raise PortraitRejected("json_rusak") from None
    if not isinstance(data, dict) or set(data) != {"jati_diri"}:
        raise PortraitRejected("bentuk_salah")
    text = data["jati_diri"]
    if text is None:
        return None
    if not isinstance(text, str) or not text.strip():
        raise PortraitRejected("bukan_teks")
    text = text.strip()
    if len(text) > PORTRAIT_LENGTH:
        raise PortraitRejected("terlalu_panjang")
    if not text.isprintable() or "://" in text:
        raise PortraitRejected("isi_tidak_diizinkan")
    return text


def write_portraits(ctx: PhaseContext) -> None:
    author = ctx.cortex.portraits
    if not ctx.config.portraits or author is None:
        return
    day = ctx.item.day
    for agent_id, agent in sorted(ctx.state.agents.items()):
        asked = agent.portrait_day
        if agent.status not in ("active", "conservative") or (asked is not None and day - asked < PORTRAIT_EVERY):
            continue
        decision_id = f"{agent_id}-j{day:04d}"
        result = author.ask(decision_id, ctx.state.observations[agent_id])
        if result is None:
            continue
        outcome, reason, text = result.outcome, result.reason, None
        if outcome == "ok":
            try:
                text = parse_portrait(result.decision)
            except PortraitRejected as error:
                outcome, reason = "invalid", str(error)
        attempt = result.attempt
        written = ctx.emit(
            "portrait_written",
            {
                "agent_id": agent_id,
                "decision_id": decision_id,
                "source": result.source,
                "outcome": outcome,
                "reason": reason,
                "text": text,
                "cost_ae": attempt.cost_ae or 0 if attempt else 0,
                **({"context": result.context.model_dump(mode="json")} if result.context else {}),
            },
        )
        if attempt:
            ctx.emit(
                "attempt_recorded",
                {"owner_id": agent_id, "decision_id": decision_id, **attempt.model_dump(mode="json")},
                cause_id=written,
            )


def apply_portrait(state: WorldState, payload: dict[str, Any], day: int) -> None:
    agent = state.agents[payload["agent_id"]]
    agent.portrait_day = day
    if payload["outcome"] in ("refused", "filtered", "local_block", "unknown"):
        state.closed[payload["decision_id"]] = payload["outcome"]
    if payload["outcome"] != "ok":
        return
    before, text = agent.portrait, payload["text"]
    if text is None:
        agent.portrait = None
        return
    if before is None:
        origin = "sendiri"
    else:
        origin = "dipertahankan" if before.text == text else "ubahan"
    agent.portrait = Portrait(
        text=text, version=before.version + 1 if before else 1, written_day=day, origin=origin
    )

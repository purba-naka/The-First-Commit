from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .models import ActiveShock, WorldState
from .rng import SplitMix64

if TYPE_CHECKING:
    from .phases import PhaseContext

SUN = "matahari"
SILENT = ("hening", "matahari_padam")
STOP_AFTER_DAYS = 3


def silence(state: WorldState) -> str | None:
    found = sorted(name for name, shock in state.shocks.items() if shock.kind in SILENT)
    return f"intervensi:{found[0]}" if found else None


def _finish(ctx: PhaseContext, name: str, reason: str) -> None:
    ctx.emit("intervention_ended", {"intervention_id": name, "reason": reason})


def _forget(ctx: PhaseContext, name: str, percent: int) -> None:
    rng = SplitMix64.from_seed(ctx.config.seed, f"lupa:{name}")

    def lost() -> bool:
        return rng.next() % 100 < percent

    memories = [m.memory_id for _, kept in sorted(ctx.state.memories.items()) for m in kept if lost()]
    phrases = [index for index in range(len(ctx.state.phrases)) if lost()]
    ctx.emit("memories_lost", {"intervention_id": name, "memory_ids": memories, "phrases": phrases})


def _shine(ctx: PhaseContext) -> None:
    sun, state = ctx.config.sun, ctx.state
    if sun is None or any(s.kind == "matahari_padam" for s in state.shocks.values()):
        return
    share = sun.daily_ae
    for shock in state.shocks.values():
        if shock.kind == "krisis_energi":
            share = share * (100 - shock.percent) // 100
    share = min(share, state.sun_ae // len(state.agents))
    if share:
        ctx.emit("energy_released", {"payments": dict.fromkeys(sorted(state.agents), share)})


def daily(ctx: PhaseContext) -> None:
    day = ctx.item.day
    for spec in ctx.config.interventions:
        name, shock = spec.intervention_id, ctx.state.shocks.get(spec.intervention_id)
        if shock and shock.low_days >= STOP_AFTER_DAYS:
            _finish(ctx, name, f"kondisi berhenti: layanan di bawah {shock.stop_below_percent}% selama {shock.low_days} hari")
        elif shock and spec.days is not None and day >= spec.from_day + spec.days:
            _finish(ctx, name, "durasi selesai")
        elif day == spec.from_day:
            ctx.emit("intervention_started", spec.model_dump(mode="json"))
            if spec.kind == "lupa":
                _forget(ctx, name, spec.percent)
                _finish(ctx, name, "sekali jalan")
    _shine(ctx)


def note_service(state: WorldState, score: int) -> None:
    for shock in state.shocks.values():
        if shock.stop_below_percent is not None:
            low = 100 * score < shock.stop_below_percent * len(state.agents)
            shock.low_days = shock.low_days + 1 if low else 0


def apply_shock(state: WorldState, p: dict[str, Any], day: int, event_id: str, kind: str) -> None:
    if kind == "intervention_started":
        if p["intervention_id"] in state.shocks:
            raise ValueError(f"intervensi {p['intervention_id']} sudah berjalan")
        state.shocks[p["intervention_id"]] = ActiveShock(
            kind=p["kind"], started_day=day, percent=p["percent"], stop_below_percent=p["stop_below_percent"]
        )
    elif kind == "intervention_ended":
        del state.shocks[p["intervention_id"]]
    elif kind == "memories_lost":
        gone = set(p["memory_ids"])
        state.memories = {a: [m for m in kept if m.memory_id not in gone] for a, kept in state.memories.items()}
        state.phrases = [phrase for index, phrase in enumerate(state.phrases) if index not in set(p["phrases"])]
    elif kind == "energy_released":
        total = sum(p["payments"].values())
        if total > state.sun_ae or any(amount < 1 for amount in p["payments"].values()):
            raise ValueError(f"matahari hanya punya {state.sun_ae} Æ")
        state.sun_ae -= total
        for agent_id, amount in p["payments"].items():
            state.agents[agent_id].energy_ae += amount


SHOCK_EVENTS = ("intervention_started", "intervention_ended", "memories_lost", "energy_released")

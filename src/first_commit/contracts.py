from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any

from .agents import category_of
from .models import Attempt, Category, ConsultantSpec, Observation, Tally, WorldState

if TYPE_CHECKING:
    from .phases import PhaseContext

TERM_DAYS = 3
DELIVERY_DAYS = 1
MAX_PRICE = 8
NEED_VALUE = 10 * TERM_DAYS
PAIR_WEIGHT = 3
OWN_EXPERIENCE = 2
POLICY_OUTCOMES = frozenset({"refused", "filtered", "local_block"})


def snapshot_hash(obs: Observation) -> str:
    return hashlib.sha256(obs.model_dump_json(exclude=obs.unused).encode()).hexdigest()[:16]


def estimate(success: float, total: float) -> float:
    return (success + 1) / (total + 2)


def public_record(state: WorldState, consultant: str, category: Category) -> dict[str, float]:
    tallies = state.trust.get(consultant, {}).get(category, {})
    sums = dict.fromkeys(("verified", "success", "due", "on_time", "honored"), 0.0)
    for tally in tallies.values():
        for total, good in (("verified", "success"), ("due", "on_time")):
            count = getattr(tally, total)
            weight = min(count, PAIR_WEIGHT)
            sums[total] += weight
            sums[good] += weight * getattr(tally, good) / count if count else 0
        weight = min(tally.due, PAIR_WEIGHT)
        sums["honored"] += weight * (tally.due - tally.breaches) / tally.due if tally.due else 0
    return {
        "competence": estimate(sums["success"], sums["verified"]),
        "timeliness": estimate(sums["on_time"], sums["due"]),
        "integrity": estimate(sums["honored"], sums["due"]),
        "n": sum(t.verified for t in tallies.values()),
        "clients": sum(t.verified > 0 for t in tallies.values()),
        "reliability": (sums["honored"] + 1) / (sums["due"] + 1) * (sums["on_time"] + 1) / (sums["due"] + 1),
    }


def personal_trust(state: WorldState, employer: str, consultant: str, category: Category) -> tuple[float, int]:
    tally = state.trust.get(consultant, {}).get(category, {}).get(employer, Tally())
    return estimate(tally.success, tally.verified), tally.verified


def appraise(state: WorldState, employer: str, consultant: str, category: Category) -> dict[str, Any]:
    own, own_n = personal_trust(state, employer, consultant, category)
    public = public_record(state, consultant, category)
    basis, score = ("pribadi", own) if own_n >= OWN_EXPERIENCE else ("publik", public["competence"])
    return {
        "score": round(score * public["reliability"], 4),
        "basis": basis,
        "n": own_n if basis == "pribadi" else public["n"],
    }


def choose(state: WorldState, employer: str, category: Category, bids: dict[str, int], hiring: str) -> tuple[str, dict]:
    marks = {c: appraise(state, employer, c, category) for c in sorted(bids)}
    if hiring == "cheapest":
        winner = min(sorted(bids), key=lambda c: bids[c])
        reason = f"tawaran termurah, {bids[winner]} kredit"
    else:
        value = {c: marks[c]["score"] * (NEED_VALUE - bids[c]) for c in bids}
        winner = min(sorted(bids), key=lambda c: (-value[c], bids[c]))
        mark = marks[winner]
        reason = (
            f"nilai harapan tertinggi {value[winner]:.2f} dari skor {mark['basis']} {mark['score']:.2f} "
            f"(n={mark['n']:g}) dan harga {bids[winner]}"
        )
    return winner, {"reason": reason, "appraisals": marks}


def held_by_contract(state: WorldState, agent_id: str) -> bool:
    return any(c.employer == agent_id and c.status == "delivered" for c in state.contracts.values())


def wants_help(ctx: PhaseContext, obs: Observation) -> bool:
    config = ctx.config
    return (
        config.hiring is not None
        and obs.agent_id not in config.consultants
        and category_of(obs.triggers) == "crisis"
        and not any(c.employer == obs.agent_id for c in ctx.state.contracts.values())
        and obs.day + TERM_DAYS - 1 <= ctx.state.horizon
    )


def engage(ctx: PhaseContext, obs: Observation) -> tuple[dict[str, Any], Attempt | None] | None:
    config, employer = ctx.config, obs.agent_id
    category = category_of(obs.triggers)
    budget = min(MAX_PRICE, obs.credits // 10)
    contract_id = f"{employer}-c{obs.day:04d}"
    opened = ctx.emit(
        "tender_opened",
        {
            "contract_id": contract_id,
            "employer": employer,
            "category": category,
            "snapshot_hash": snapshot_hash(obs),
            "max_price": budget,
            "deliver_by": obs.day + DELIVERY_DAYS,
            "deadline": obs.day + TERM_DAYS - 1,
            "min_days_met": TERM_DAYS,
        },
    )
    bids = {}
    for consultant, spec in sorted(config.consultants.items()):
        if consultant not in ctx.state.agents:
            continue
        ctx.emit(
            "bid_placed",
            {"contract_id": contract_id, "consultant": consultant, "price": spec.ask, "claim": spec.claim},
            cause_id=opened,
        )
        if spec.ask <= budget:
            bids[consultant] = spec.ask
    if not bids:
        _close(ctx, contract_id, "no_bid", "tidak ada tawaran dalam anggaran")
        return None
    winner, reasoning = choose(ctx.state, employer, category, bids, config.hiring)
    accepted = ctx.emit(
        "contract_accepted",
        {"contract_id": contract_id, "consultant": winner, "price": bids[winner], **reasoning},
        cause_id=opened,
    )
    spec = config.consultants[winner]
    if not spec.delivers:
        return None
    return _deliver(ctx, obs, contract_id, winner, spec, accepted)


def _deliver(
    ctx: PhaseContext, obs: Observation, contract_id: str, consultant: str, spec: ConsultantSpec, cause_id: str
) -> tuple[dict[str, Any], Attempt | None]:
    payload, attempt = ctx.cortex.advisors[consultant].resolve(obs, ctx.state.closed)
    payload = {**payload, "contract_id": contract_id, "advisor_id": consultant}
    outcome = payload["outcome"]
    if outcome in POLICY_OUTCOMES:
        _close(ctx, contract_id, "void", f"provider menutup permintaan: {outcome}")
        return payload, attempt
    if outcome not in ("ok", "invalid"):
        _close(ctx, contract_id, "void", f"gangguan di luar kendali konsultan: {outcome}")
        return payload, attempt
    stamp = snapshot_hash(obs) if spec.honest else "0" * 16
    good_plan = payload["applied_action"] == "set_plan" and payload["plan"]["valid_days"] >= TERM_DAYS
    ctx.emit(
        "contract_delivered",
        {
            "contract_id": contract_id,
            "snapshot_hash": stamp,
            "plan_id": payload["plan"]["plan_id"] if good_plan else None,
            "on_time": True,
        },
        cause_id=cause_id,
    )
    if stamp != ctx.state.contracts[contract_id].snapshot_hash:
        _close(ctx, contract_id, "breach", "hasil bukan untuk snapshot yang disepakati")
        return ctx.cortex.reject(obs, payload, "snapshot_tidak_cocok"), attempt
    if not good_plan:
        _close(ctx, contract_id, "refunded", f"rencana tidak memenuhi syarat {TERM_DAYS} hari")
        return ctx.cortex.reject(obs, payload, payload["reason"] or "syarat_kontrak"), attempt
    return payload, attempt


def _close(ctx: PhaseContext, contract_id: str, result: str, reason: str) -> None:
    contract = ctx.state.contracts[contract_id]
    ctx.emit(
        "contract_settled",
        {
            "contract_id": contract_id,
            "employer": contract.employer,
            "consultant": contract.consultant,
            "category": contract.category,
            "result": result,
            "reason": reason,
            "amount": contract.escrow,
            "paid_to": contract.consultant if result == "paid" else contract.employer,
            "days_met": contract.days_met,
            "min_days_met": contract.min_days_met,
        },
    )


def close_for_departure(ctx: PhaseContext, agent_id: str) -> None:
    for contract_id, contract in sorted(ctx.state.contracts.items()):
        if agent_id in (contract.employer, contract.consultant):
            _close(ctx, contract_id, "void", f"{agent_id} diarsipkan sebelum kontrak selesai")


def settle_due(ctx: PhaseContext) -> None:
    day = ctx.item.day
    for contract_id, contract in sorted(ctx.state.contracts.items()):
        if contract.status == "accepted" and day >= contract.deliver_by:
            _close(ctx, contract_id, "expired", "hasil tidak dikirim sampai tenggat")
        elif contract.status == "delivered" and day >= contract.deadline:
            kept = contract.days_met >= contract.min_days_met
            evidence = f"kebutuhan terpenuhi {contract.days_met} dari {contract.min_days_met} hari"
            _close(ctx, contract_id, "paid" if kept else "refunded", evidence)


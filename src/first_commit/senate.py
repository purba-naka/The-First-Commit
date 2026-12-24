from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from .models import (
    CLOSING_OUTCOMES,
    AgentState,
    CivicReply,
    Constitution,
    Group,
    Law,
    Measure,
    Proposal,
    RunConfig,
    WorldState,
)
from .rng import SplitMix64

if TYPE_CHECKING:
    from .phases import PhaseContext

GROUP_ID = "g01"
GROUP_NAME = "Balai Pasar Fajar"
MIN_FOUNDERS = 3
MAX_OPEN_PROPOSALS = 3
STAGES = {0: "membership", 1: "proposal", 2: "vote"}


class MeasureRejected(ValueError):
    pass


def energy_shares(config: RunConfig, agent_ids: list[str]) -> dict[str, int]:
    if config.sun:
        return dict.fromkeys(agent_ids, config.sun.start_ae)
    if config.senate is None or not config.senate.unequal_start:
        return dict.fromkeys(agent_ids, config.energy_ae // len(agent_ids))
    weights = {a: 1 + SplitMix64.from_seed(config.seed, f"energy:{a}").next() % 9 for a in agent_ids}
    total = sum(weights.values())
    return {a: config.energy_ae * w // total for a, w in weights.items()}


def parse_measure(raw: Any) -> Measure:
    try:
        return Measure.model_validate_json(raw) if isinstance(raw, str) else Measure.model_validate(raw)
    except ValidationError as error:
        kinds = ",".join(sorted({e["type"] for e in error.errors()}))
        raise MeasureRejected(f"di luar wewenang voting atau bentuknya salah ({kinds})") from None


def merit(agent: AgentState) -> int:
    return 100 * agent.days_met // (agent.paid_decisions + 1)


def payments(rule: str, total: int, members: list[AgentState]) -> dict[str, int]:
    if rule == "equal":
        weights = {a.agent_id: 1 for a in members}
    elif rule == "merit":
        weights = {a.agent_id: merit(a) for a in members}
    else:
        average = sum(a.energy_ae for a in members) // len(members)
        weights = {a.agent_id: max(0, average - a.energy_ae) for a in members}
    whole = sum(weights.values())
    if not whole:
        weights, whole = {a.agent_id: 1 for a in members}, len(members)
    return {agent_id: total * weight // whole for agent_id, weight in weights.items()}


def check_measure(measure: Measure, treasury: int, members: int) -> None:
    if not members:
        raise MeasureRejected("kelompok tidak punya anggota")
    if measure.total_ae > treasury:
        raise MeasureRejected(f"butuh {measure.total_ae} Æ, kas hanya {treasury} Æ")


def grant_measure(amount_per_member: int, members: int) -> Measure:
    return Measure(rule="equal", total_ae=amount_per_member * members)


def tally(proposal: Proposal, constitution: Constitution) -> tuple[bool, str]:
    votes = list(proposal.votes.values())
    yes, no = votes.count("yes"), votes.count("no")
    turnout = 100 * len(votes) / len(proposal.roll)
    detail = f"setuju {yes}, tolak {no}, abstain {votes.count('abstain')}, hadir {turnout:.0f}%"
    if turnout < constitution.quorum_percent:
        return False, f"kuorum {constitution.quorum_percent}% tidak tercapai, {detail}"
    if yes == no:
        return False, f"hasil seri, {detail}"
    return yes > no, detail


def vote_problem(proposal: Proposal | None, voter: str, choice: str) -> str | None:
    if proposal is None or proposal.status != "open":
        return "usulan tidak sedang dibuka"
    if voter not in proposal.roll:
        return "tidak ada di daftar pemilih saat usulan dibuka"
    if voter in proposal.votes:
        return "sudah memberikan suara"
    return None if choice in ("yes", "no", "abstain") else "pilihan tidak dikenal"


def parse_reply(body: Any, stage: str) -> CivicReply:
    try:
        data = json.loads(body) if isinstance(body, str) else body
        reply = CivicReply.model_validate(data)
    except (ValueError, ValidationError):
        raise MeasureRejected("jawaban tidak sesuai skema") from None
    allowed = {"membership": {"join"}, "proposal": {"propose"}, "vote": {"votes"}}[stage]
    if set(data) - allowed:
        raise MeasureRejected("jawaban untuk tahap lain")
    return reply


def _group(ctx: PhaseContext) -> Group | None:
    return ctx.state.groups.get(GROUP_ID)


def _members(state: WorldState, ids: list[str]) -> list[AgentState]:
    return [state.agents[a] for a in ids if a in state.agents]


def _context(ctx: PhaseContext, agent: AgentState, stage: str) -> dict[str, Any]:
    group, folk = _group(ctx), list(ctx.state.agents.values())
    member = group is not None and agent.agent_id in group.members
    context: dict[str, Any] = {
        "stage": stage,
        "member": member,
        "energy": agent.energy_ae,
        "average_energy": sum(a.energy_ae for a in folk) // len(folk),
        "paid_dues": agent.dues_paid,
        "received": agent.energy_received,
        "dues_percent": ctx.config.senate.dues_percent,
        "members": len(group.members) if group else 0,
        "treasury": group.treasury_ae if group else 0,
    }
    if stage != "membership" and group:
        table = _members(ctx.state, group.members)
        if stage == "proposal":
            for rule in ("equal", "merit", "need"):
                context[f"share_if_{rule}"] = payments(rule, group.treasury_ae, table).get(agent.agent_id, 0)
        else:
            context["proposals"] = [
                {
                    "id": p.proposal_id,
                    "rule": p.measure.rule,
                    "total": p.measure.total_ae,
                    "your_share": payments(p.measure.rule, p.measure.total_ae, table).get(agent.agent_id, 0),
                }
                for p in group.proposals.values()
                if p.status == "open"
            ]
    return context


def _ask(ctx: PhaseContext, agent_id: str, stage: str) -> CivicReply | None:
    mind, day = ctx.cortex.civics, ctx.item.day
    if mind is None:
        return None
    obs = ctx.state.observations[agent_id].model_copy(
        update={"civic": _context(ctx, ctx.state.agents[agent_id], stage)}
    )
    decision_id = f"{agent_id}-v{day:04d}"
    result = mind.ask(decision_id, obs)
    if result is None:
        return None
    outcome, reason, reply = result.outcome, result.reason, None
    if outcome == "ok":
        try:
            reply = parse_reply(result.decision, stage)
        except MeasureRejected as error:
            outcome, reason = "invalid", str(error)
    attempt = result.attempt
    answered = ctx.emit(
        "civic_answer",
        {
            "agent_id": agent_id,
            "decision_id": decision_id,
            "stage": stage,
            "source": result.source,
            "outcome": outcome,
            "reason": reason,
            "answer": reply.model_dump(mode="json", exclude_none=True) if reply else None,
            "cost_ae": attempt.cost_ae or 0 if attempt else 0,
        },
    )
    if attempt:
        ctx.emit(
            "attempt_recorded",
            {"owner_id": agent_id, "decision_id": decision_id, "civic": True, **attempt.model_dump(mode="json")},
            cause_id=answered,
        )
    return reply


def _found(ctx: PhaseContext, members: list[str]) -> None:
    spec = ctx.config.senate
    ctx.emit(
        "group_founded",
        {
            "group_id": GROUP_ID,
            "name": GROUP_NAME,
            "members": members,
            "constitution": Constitution(
                version=1, quorum_percent=spec.quorum_percent, dues_percent=spec.dues_percent
            ).model_dump(mode="json"),
        },
    )


def _collect(ctx: PhaseContext) -> None:
    group = _group(ctx)
    dues = {
        a.agent_id: a.energy_ae * group.constitution.dues_percent // 100
        for a in _members(ctx.state, group.members)
    }
    paid = {k: v for k, v in dues.items() if v}
    if paid:
        ctx.emit("dues_paid", {"group_id": GROUP_ID, "payments": paid})


def _membership(ctx: PhaseContext) -> None:
    group, willing = _group(ctx), []
    for agent_id in sorted(ctx.state.agents):
        reply = _ask(ctx, agent_id, "membership")
        wants = reply.join if reply else None
        inside = group is not None and agent_id in group.members
        if wants and not inside:
            willing.append(agent_id)
        elif wants is False and inside:
            ctx.emit("member_left", {"group_id": GROUP_ID, "agent_id": agent_id})
    if group is None and len(willing) >= MIN_FOUNDERS:
        _found(ctx, willing)
    elif group is None:
        ctx.emit("assembly_failed", {"willing": willing, "needed": MIN_FOUNDERS})
    else:
        for agent_id in willing:
            ctx.emit("member_joined", {"group_id": GROUP_ID, "agent_id": agent_id})
    if _group(ctx) and _group(ctx).members:
        _collect(ctx)


def submit(ctx: PhaseContext, author: str, raw: Any) -> str | None:
    group, day = _group(ctx), ctx.item.day
    problem, measure = None, None
    if group is None or author not in group.members:
        problem = "pengusul bukan anggota"
    elif sum(p.status == "open" for p in group.proposals.values()) >= MAX_OPEN_PROPOSALS:
        problem = "terlalu banyak usulan terbuka"
    else:
        try:
            measure = parse_measure(raw)
            check_measure(measure, group.treasury_ae, len(group.members))
        except MeasureRejected as error:
            problem = str(error)
    if problem:
        ctx.emit("proposal_rejected", {"group_id": GROUP_ID, "author": author, "reason": problem})
        return None
    proposal_id = f"{GROUP_ID}-u{day:04d}-{len(group.proposals) + 1}"
    ctx.emit(
        "proposal_opened",
        {
            "group_id": GROUP_ID,
            "proposal_id": proposal_id,
            "author": author,
            "measure": measure.model_dump(mode="json"),
            "roll": sorted(group.members),
            "constitution_version": group.constitution.version,
        },
    )
    return proposal_id


def cast(ctx: PhaseContext, voter: str, proposal_id: str, choice: str) -> bool:
    group = _group(ctx)
    proposal = group.proposals.get(proposal_id) if group else None
    problem = vote_problem(proposal, voter, choice)
    payload = {"group_id": GROUP_ID, "proposal_id": proposal_id, "voter": voter}
    if problem:
        ctx.emit("vote_rejected", {**payload, "reason": problem})
        return False
    ctx.emit("vote_cast", {**payload, "choice": choice})
    return True


def _proposals(ctx: PhaseContext) -> None:
    group = _group(ctx)
    if group is None or not group.treasury_ae:
        return
    speakers = SplitMix64.from_seed(ctx.config.seed, f"speakers:{ctx.item.day}").shuffled(sorted(group.members))
    for agent_id in speakers:
        reply = _ask(ctx, agent_id, "proposal")
        if reply and reply.propose:
            wish = reply.propose
            submit(ctx, agent_id, {"rule": wish.rule, "total_ae": group.treasury_ae * wish.percent // 100})


def _votes(ctx: PhaseContext) -> None:
    group = _group(ctx)
    if group is None:
        return
    pending = [p.proposal_id for p in group.proposals.values() if p.status == "open"]
    if pending:
        for agent_id in sorted({v for p in pending for v in group.proposals[p].roll}):
            if agent_id not in ctx.state.agents:
                continue
            reply = _ask(ctx, agent_id, "vote")
            for proposal_id, choice in sorted((reply.votes if reply and reply.votes else {}).items()):
                cast(ctx, agent_id, proposal_id, choice)
    close_votes(ctx)


def close_votes(ctx: PhaseContext) -> None:
    group = _group(ctx)
    for proposal in list(group.proposals.values()):
        if proposal.status != "open":
            continue
        passed, detail = tally(proposal, group.constitution)
        ctx.emit(
            "vote_closed",
            {
                "group_id": GROUP_ID,
                "proposal_id": proposal.proposal_id,
                "passed": passed,
                "detail": detail,
                "effective_day": ctx.item.day + 1 if passed else None,
            },
        )


def _support(proposal: Proposal) -> tuple[int, int, str]:
    votes = list(proposal.votes.values())
    return -votes.count("yes"), votes.count("no"), proposal.proposal_id


def enact_due(ctx: PhaseContext) -> None:
    group, day = _group(ctx), ctx.item.day
    if group is None:
        return
    for proposal in sorted(group.proposals.values(), key=_support):
        if proposal.status != "passed" or proposal.effective_day > day:
            continue
        group = _group(ctx)
        base = {"group_id": GROUP_ID, "proposal_id": proposal.proposal_id}
        gone = [a for a in proposal.roll if a not in group.members]
        try:
            check_measure(proposal.measure, group.treasury_ae, len(group.members))
            if gone:
                raise MeasureRejected(f"hak berubah, {len(gone)} pemilih sudah keluar")
        except MeasureRejected as error:
            ctx.emit("proposal_returned", {**base, "reason": str(error)})
            continue
        shares = payments(proposal.measure.rule, proposal.measure.total_ae, _members(ctx.state, proposal.roll))
        _enact(ctx, proposal.measure.rule, shares, proposal.proposal_id)


def _enact(ctx: PhaseContext, rule: str, shares: dict[str, int], proposal_id: str | None) -> None:
    ctx.emit(
        "law_enacted",
        {
            "group_id": GROUP_ID,
            "proposal_id": proposal_id,
            "rule": rule,
            "payments": {k: v for k, v in shares.items() if v},
            "law_version": len(_group(ctx).laws) + 1,
        },
    )


def _decree(ctx: PhaseContext, rule: str) -> None:
    if _group(ctx) is None:
        _found(ctx, sorted(ctx.state.agents))
    _collect(ctx)
    group = _group(ctx)
    if group.treasury_ae:
        _enact(ctx, rule, payments(rule, group.treasury_ae, _members(ctx.state, group.members)), None)


def civic_round(ctx: PhaseContext) -> None:
    spec = ctx.config.senate
    if spec is None or spec.mode == "none":
        return
    stage = STAGES.get((ctx.item.day - 1) % spec.period_days)
    if spec.mode in ("equal", "merit"):
        if stage == "membership":
            _decree(ctx, spec.mode)
        return
    if stage == "membership":
        _membership(ctx)
    elif stage == "proposal":
        _proposals(ctx)
    elif stage == "vote":
        _votes(ctx)


def apply_civic(state: WorldState, kind: str, p: dict[str, Any], day: int) -> None:
    if kind == "civic_answer":
        if p["outcome"] in CLOSING_OUTCOMES:
            state.closed[p["decision_id"]] = p["outcome"]
        return
    if kind in ("assembly_failed", "proposal_rejected", "vote_rejected"):
        return
    if kind == "group_founded":
        if p["group_id"] in state.groups:
            raise ValueError(f"kelompok {p['group_id']} sudah ada")
        state.groups[p["group_id"]] = Group(
            group_id=p["group_id"],
            name=p["name"],
            members=list(p["members"]),
            constitution=Constitution.model_validate(p["constitution"]),
            founded_day=day,
        )
        return
    group = state.groups[p["group_id"]]
    if kind == "member_joined":
        if p["agent_id"] in group.members:
            raise ValueError("anggota ganda")
        group.members = sorted([*group.members, p["agent_id"]])
    elif kind == "member_left":
        group.members.remove(p["agent_id"])
    elif kind == "dues_paid":
        for agent_id, amount in p["payments"].items():
            agent = state.agents[agent_id]
            if agent_id not in group.members or not 0 < amount <= agent.energy_ae:
                raise ValueError(f"iuran {agent_id} tidak sah")
            agent.energy_ae -= amount
            agent.dues_paid += amount
            group.treasury_ae += amount
    elif kind == "proposal_opened":
        measure = Measure.model_validate(p["measure"])
        check_measure(measure, group.treasury_ae, len(group.members))
        if p["constitution_version"] != group.constitution.version or sorted(p["roll"]) != sorted(group.members):
            raise ValueError("daftar pemilih atau versi konstitusi tidak cocok")
        group.proposals[p["proposal_id"]] = Proposal(
            proposal_id=p["proposal_id"],
            author=p["author"],
            measure=measure,
            roll=list(p["roll"]),
            opened_day=day,
        )
    elif kind == "vote_cast":
        proposal = group.proposals.get(p["proposal_id"])
        problem = vote_problem(proposal, p["voter"], p["choice"])
        if problem:
            raise ValueError(f"suara {p['voter']} {problem}")
        proposal.votes[p["voter"]] = p["choice"]
    elif kind == "vote_closed":
        proposal = group.proposals[p["proposal_id"]]
        if p["passed"] and not tally(proposal, group.constitution)[0]:
            raise ValueError("usulan tidak memenuhi syarat konstitusi")
        proposal.status = "passed" if p["passed"] else "failed"
        proposal.effective_day = p["effective_day"]
    elif kind == "proposal_returned":
        group.proposals[p["proposal_id"]].status = "returned"
    elif kind == "law_enacted":
        total = sum(p["payments"].values())
        if total > group.treasury_ae or any(v < 1 for v in p["payments"].values()):
            raise ValueError(f"kas {group.treasury_ae} Æ tidak cukup untuk {total} Æ")
        if set(p["payments"]) - set(group.members):
            raise ValueError("penerima bukan anggota")
        if p["proposal_id"] is not None:
            proposal = group.proposals[p["proposal_id"]]
            if proposal.status != "passed" or day < proposal.effective_day or total > proposal.measure.total_ae:
                raise ValueError("usulan belum sah berlaku")
            proposal.status = "enacted"
        group.treasury_ae -= total
        for agent_id, amount in p["payments"].items():
            state.agents[agent_id].energy_ae += amount
            state.agents[agent_id].energy_received += amount
        group.laws.append(Law(version=p["law_version"], day=day, rule=p["rule"], proposal_id=p["proposal_id"]))


CIVIC_EVENTS = (
    "civic_answer",
    "assembly_failed",
    "proposal_rejected",
    "vote_rejected",
    "group_founded",
    "member_joined",
    "member_left",
    "dues_paid",
    "proposal_opened",
    "vote_cast",
    "vote_closed",
    "proposal_returned",
    "law_enacted",
)

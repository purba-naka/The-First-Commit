from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple

from ..aether import FIXTURE_CAP_AE, FIXTURE_CYCLE, Ledger
from ..boxes import apply_box, box_events, box_habits, box_view, boxed
from ..cortex import Mind
from ..files import (
    apply_file,
    cards,
    clear_answered,
    file_events,
    habits,
    line_id,
    one_file,
    opened,
    own_lines,
    tidied,
    tidy_due,
    used,
    visible,
)
from ..foresee import foresee
from ..gateway import Gateway
from ..models import CLOSING_OUTCOMES, Attempt, Event, ProviderResult
from ..providers import Provider
from ..psyche import (
    DecisionRefused,
    apply_goal,
    apply_note,
    goal_events,
    live_notes,
    note_event,
    open_goals,
    parse_decision,
    text_violations,
)
from ..reducer import EventGap, ReducerError
from ..rng import SplitMix64
from ..utterance import speech_events
from .natural_land import BRIDGED, DRY, PLAIN, WATER, Land, land_of
from .natural_prompt import DECAY_RULES, RULES_OF_PROMPT, SAVINGS_PROMPTS
from .natural_types import (
    ACTION,
    BASKET_LIMIT,
    BEINGS,
    CAPACITY,
    CARRY_LIMIT,
    KEEP_PLAN_RULES,
    MARK_DAYS,
    OWN_FILE,
    PLACES,
    SITE_DAYS,
    SITE_LOSS_EVERY,
    STEP,
    THINGS,
    TOOL_DAYS,
    WORKSHOP_DAYS,
    Acted,
    Ask,
    Being,
    Build,
    CancelPlan,
    Chosen,
    Combine,
    ContinuePlan,
    Decision,
    Desk,
    DeskView,
    Drop,
    Fact,
    Flow,
    Give,
    Goal,
    Known,
    LeaveMark,
    LocalView,
    Mark,
    Message,
    Move,
    MoveTo,
    NaturalConfig,
    NaturalFixture,
    NaturalItem,
    NaturalManifest,
    NaturalObservation,
    NaturalOrigin,
    NaturalState,
    Note,
    Observe,
    Place,
    PlanEnd,
    Request,
    Rest,
    Said,
    Say,
    Seen,
    SetPlan,
    Site,
    StandingPlan,
    StepCheck,
    Take,
    Tool,
    Turn,
)

if TYPE_CHECKING:
    from ..chronos import Engine
    from ..store import RunStore

SHOWN = {"goals": 8, "notes": 10, "facts": 8, "messages": 5, "marks": 8, "requests": 5}
NOTES_BESIDE_FILES = 5
FACTS_KEPT = 30
WAITS = frozenset({"budget_denied", "rate_limited", "unavailable"})
ANSWERED = frozenset({"ok", "invalid"})
BLOCKED = frozenset({"refused", "filtered", "local_block"})
MEASURED_RULES = frozenset({"natural-4", "natural-5"}) | KEEP_PLAN_RULES
PLAN_SOURCES = ("standing_plan", "continued_plan")
NEW_SENSES = ("known_places", "tools", "tools_here", "tried", "carry_limit", "requests", "site", "desk", "plan_check", "last_said")
DECAY_PAIRS = tuple((place_id, thing) for place_id in PLACES for thing in THINGS)


def decay_pick(seed: int, day: int) -> tuple[str, str]:
    return DECAY_PAIRS[SplitMix64.from_seed(seed, f"pelapukan:{day}").next() % len(DECAY_PAIRS)]


class InvariantError(Exception):
    pass


def day_schedule(day: int) -> list[NaturalItem]:
    return [NaturalItem(day=day, phase=index) for index in range(len(NaturalItem.phases))]


def quota(config: NaturalConfig) -> int:
    return config.energy_ae // len(BEINGS)


def place_beings(config: NaturalConfig, starts: tuple[str, ...] = PLACES) -> dict[str, str]:
    stream = "penempatan" if config.placement == "baku" else "penempatan-kontrol"
    order = SplitMix64.from_seed(config.seed, stream).shuffled(BEINGS)
    return {agent_id: starts[index // 2] for index, agent_id in enumerate(order)}


def _own_desk(old: Desk | None, day: int, land: Land) -> Desk:
    if not land.boxes:
        return one_file(old, day)
    return boxed(old if old and old.boxes else one_file(old, day), land.guides)


def continued_state(manifest: NaturalManifest) -> NaturalState:
    """Keadaan induk pada akhir harinya, dengan identitas, ledger dan bangunan milik dunia lanjutan."""
    origin, config, land = manifest.origin, manifest.config, land_of(manifest.rules_version)
    state = origin.state.model_copy(deep=True)
    if land is None or set(state.places) != set(land.capacity) or things_of(state) != land.things:
        raise ValueError(f"dunia {origin.rules_version} tidak bisa dilanjutkan dengan {manifest.rules_version}")
    for being in state.beings.values():
        being.energy_ae = 0
        if land.talks:
            being.desk = _own_desk(being.desk, origin.day, land)
    fresh = {
        "world_id": manifest.world_id, "horizon": config.days, "log_seq": 0, "queue": day_schedule(origin.day + 1),
        "observations": {}, "turns": {}, "order": [], "chosen": {}, "acted": {}, "closed": {}, "corrected": {},
        "cycle_id": None, "energy_period": 0, "savings_cap_ae": config.energy_ae if config.refill == "tabungan" else None,
    }
    sites = {
        place_id: state.sites.get(place_id) or Site(place_id=place_id, kind=kind, needs=dict(needs), placed=dict.fromkeys(needs, 0))
        for place_id, (kind, needs) in land.sites.items()
    }
    return state.model_copy(update=fresh | {"sites": sites})


def initial_state(manifest: NaturalManifest) -> NaturalState:
    if manifest.origin:
        return continued_state(manifest)
    config, land = manifest.config, land_of(manifest.rules_version)
    homes = place_beings(config, land.starts if land else PLACES)
    capacity = land.capacity if land else {
        place_id: {thing: CAPACITY[thing][index] for thing in THINGS} for index, place_id in enumerate(PLACES)
    }
    empty = dict.fromkeys(land.things if land else THINGS, 0)
    return NaturalState(
        world_id=manifest.world_id,
        horizon=config.days,
        queue=day_schedule(1),
        savings_cap_ae=config.energy_ae if config.refill == "tabungan" else None,
        places={
            place_id: Place(place_id=place_id, capacity=dict(room), stock=dict(room), waiting=dict(empty))
            for place_id, room in capacity.items()
        },
        beings={
            agent_id: Being(
                agent_id=agent_id, place_id=homes[agent_id], carrying=empty | {"water": 1, "fiber": 1},
                energy_ae=0 if config.refill == "tabungan" else quota(config),
                desk=_own_desk(None, 0, land) if land and land.talks else None,
            )
            for agent_id in BEINGS
        },
        sites={
            place_id: Site(place_id=place_id, kind=kind, needs=dict(needs), placed=dict.fromkeys(needs, 0))
            for place_id, (kind, needs) in (land.sites if land else {}).items()
        },
    )


def build_natural_manifest(
    config: NaturalConfig,
    created_at: str,
    run_id: str,
    fixture: NaturalFixture | None,
    provider: dict[str, Any],
    origin: NaturalOrigin | None = None,
) -> NaturalManifest:
    if (config.mode == "fixture") != (fixture is not None):
        raise ValueError("mode fixture butuh fixture, mode live tidak boleh memakainya")
    if (config.refill == "tabungan") != (provider["prompt_version"] in SAVINGS_PROMPTS):
        raise ValueError("aturan tabungan dan prompt tidak sesuai")
    rules = RULES_OF_PROMPT[provider["prompt_version"]]
    order = config.option_order or ("baku" if rules == "natural-1" else "undi")
    config = config.model_copy(update={"option_order": order})
    content = {
        "world_kind": "natural",
        "rules": rules,
        "config": config.model_dump(
            mode="json", exclude={"seconds_per_day", "allow_paid_calls"} | (set() if config.refill else {"refill"})
        ),
        "fixture": fixture and fixture.model_dump(mode="json"),
        **provider,
    }
    if config.mode == "live":
        content["run_id"] = run_id
    if measured := rules in MEASURED_RULES:
        content["measures_text"] = True
    if origin:
        content["origin"] = {
            "world_id": origin.world_id, "day": origin.day, "state": hashlib.sha256(origin.state.model_dump_json().encode()).hexdigest(),
        }
    seal = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    rng = SplitMix64.from_seed(config.seed, "audit")
    return NaturalManifest(
        run_id=run_id,
        world_id=f"natural-s{config.seed}-{seal[:8]}",
        created_at=created_at,
        rules_version=rules,
        config=config,
        fixture=fixture,
        audit={"agent_id": BEINGS[rng.next() % len(BEINGS)], "day": 1 + rng.next() % (min(config.days, 30) if config.refill else config.days)},
        content_sha256=seal,
        measures_text=measured or None,
        origin=origin,
        **provider,
    )


class DayContext:
    def __init__(self, state: NaturalState, manifest: NaturalManifest, item: NaturalItem, mind: Mind):
        self.state = state
        self.manifest = manifest
        self.item = item
        self.mind = mind
        self.events: list[Event] = []

    @property
    def day(self) -> int:
        return self.item.day

    @property
    def keeps_plans(self) -> bool:
        return self.manifest.rules_version in KEEP_PLAN_RULES

    @property
    def land(self) -> Land | None:
        return land_of(self.manifest.rules_version)

    def draw(self, stream: str, things: list[str]) -> list[str]:
        return SplitMix64.from_seed(self.manifest.config.seed, f"{stream}:{self.day}").shuffled(sorted(things))

    def emit(self, kind: str, payload: dict[str, Any], cause_id: str | None = None) -> str:
        event = Event(
            event_id=f"{self.item.item_id}-{len(self.events):03d}",
            world_id=self.state.world_id,
            seq=self.state.log_seq + 1,
            day=self.day,
            phase=self.item.phase_name,
            kind=kind,
            cause_id=cause_id,
            payload=payload,
        )
        apply_in_place(self.state, event)
        self.events.append(event)
        return event.event_id


def _open(ctx: DayContext) -> None:
    state, day, land = ctx.state, ctx.day, ctx.land
    ctx.emit("day_opened", {"day": day})
    for tool in [t for _, t in sorted(state.tools.items()) if t.last_day < day]:
        ctx.emit("tool_worn", {"tool_id": tool.tool_id, "kind": tool.kind, "holder": tool.holder})
    for mark in [m for _, m in sorted(state.marks.items()) if m.day + MARK_DAYS < day]:
        ctx.emit("mark_expired", {"mark_id": mark.mark_id, "place_id": mark.place_id})
    for place_id, site in sorted(state.sites.items()):
        if site.stands_until is not None and site.stands_until < day:
            ctx.emit("site_gone", {"place_id": place_id, "kind": site.kind})
        elif site.stands_until is None and day % SITE_LOSS_EVERY == 0 and any(site.placed.values()):
            units = [item for item, qty in site.placed.items() for _ in range(qty)]
            pick = SplitMix64.from_seed(ctx.manifest.config.seed, f"bangunan:{place_id}:{day}").next() % len(units)
            ctx.emit("site_worn", {"place_id": place_id, "item": units[pick]})
    things = things_of(state)
    kept = {(place_id, thing): place.stock[thing] for place_id, place in state.places.items() for thing in things}
    for index, (place_id, place) in enumerate(state.places.items()):
        for thing in things:
            if place.waiting[thing]:
                ctx.emit("drop_released", {"place_id": place_id, "item": thing, "qty": place.waiting[thing]})
            if place.stock[thing] < place.capacity[thing] and (land is None or (day + index) % _pace(state, place_id, land.grows[thing]) == 0):
                ctx.emit("regrown", {"place_id": place_id, "item": thing, "qty": 1})
    old = [pair for pair, qty in kept.items() if qty]
    if land and old:
        place_id, thing = old[SplitMix64.from_seed(ctx.manifest.config.seed, f"pelapukan:{day}").next() % len(old)]
        ctx.emit("decayed", {"place_id": place_id, "item": thing, "qty": 1, "kept": kept[(place_id, thing)]})
    elif land is None and ctx.manifest.rules_version in DECAY_RULES:
        place_id, thing = decay_pick(ctx.manifest.config.seed, day)
        qty = 1 if kept[(place_id, thing)] else 0
        ctx.emit("decayed", {"place_id": place_id, "item": thing, "qty": qty, "kept": kept[(place_id, thing)]})
    for agent_id, being in state.beings.items():
        if being.resting_until is not None and being.resting_until <= day:
            ctx.emit("agent_woke", {"agent_id": agent_id, "decision_id": being.ruling_decision})
    for message in list(state.mail):
        ctx.emit("message_delivered", {"message_id": message.message_id, "recipient": message.recipient})


def _last(items: list[Any], limit: int, name: Callable[[Any], str]) -> tuple[list[Any], list[str]]:
    return items[-limit:], [name(item) for item in items[:-limit]]


def _version(item: Goal | Note, name: str) -> str:
    return f"{name}@{item.now.revision}"


def _suspects(state: NaturalState, being: Being, shown: list[str]) -> list[str]:
    found = []
    for name in shown:
        own = being.goals.get(name) or being.notes.get(name)
        if own:
            fresh = name not in being.known if being.answered_on is None else own.now.day >= being.answered_on
            found += [_version(own, name)] if fresh else []
        elif name in state.marks and name not in being.known:
            found.append(name)
    for line in own_lines(being):
        name = line_id(being.agent_id, line)
        if name in shown and (name not in being.known if being.answered_on is None else line.day >= being.answered_on):
            found.append(name)
    return found


def _split(items: list[Any], being: Being, name: Callable[[Any], str]) -> tuple[list[Any], list[Any]]:
    return [i for i in items if name(i) not in being.withheld], [i for i in items if name(i) in being.withheld]


def things_of(state: NaturalState) -> tuple[str, ...]:
    return tuple(next(iter(state.places.values())).stock)


def held(state: NaturalState, holder: str) -> list[Tool]:
    return sorted((t for t in state.tools.values() if t.holder == holder), key=lambda t: (t.last_day, t.tool_id))


def has(state: NaturalState, being: Being, kind: str) -> bool:
    return any(t.kind == kind for t in held(state, being.agent_id))


def standing(state: NaturalState, place_id: str, kind: str) -> bool:
    site = state.sites.get(place_id)
    return site is not None and site.kind == kind and site.stands_until is not None


def _pace(state: NaturalState, place_id: str, days: int) -> int:
    return max(1, days // 2) if standing(state, place_id, "garden") else days


def _road(state: NaturalState, land: Land, start: str, end: str) -> str | None:
    kind = land.paths[start].get(end)
    return PLAIN if {start, end} == BRIDGED and standing(state, "gimo", "bridge") else kind


def carry_limit(state: NaturalState, being: Being) -> int:
    return BASKET_LIMIT if has(state, being, "basket") else CARRY_LIMIT


def load(state: NaturalState, being: Being) -> int:
    return sum(being.carrying.values()) + len(held(state, being.agent_id))


def _neighbours(state: NaturalState, place_id: str, land: Land | None) -> dict[str, str]:
    if land and land.paths:
        return {name: _road(state, land, place_id, name) for name in land.paths[place_id]}
    index = PLACES.index(place_id)
    return {"-1": PLACES[index - 1], "1": PLACES[(index + 1) % len(PLACES)]}


def _new_senses(state: NaturalState, being: Being, day: int, land: Land | None) -> dict[str, Any]:
    """Hanya terisi menurut aturan dunianya. Kosong berarti tidak ditulis ke event."""
    senses: dict[str, Any] = {}
    if land and land.paths:
        senses["known_places"] = [known for name, known in sorted(being.places_seen.items()) if name != being.place_id]
    if land and land.recipes:
        senses["tools"] = held(state, being.agent_id)
        senses["tools_here"] = held(state, being.place_id)
        senses["tried"] = dict(being.tried)
        senses["carry_limit"] = carry_limit(state, being)
    if land and land.shares:
        senses["requests"] = being.asked_of_me[: SHOWN["requests"]]
    if land and land.sites:
        senses["site"] = state.sites.get(being.place_id)
    return senses


def _desk(being: Being, older: list[Note], day: int, tidies: bool) -> DeskView:
    files = being.desk.files if being.desk else {}
    own = files.get(OWN_FILE)
    return DeskView(
        used=used(own),
        lines=visible(being, own.lines) if own else [],
        files=cards(being, preview=tidies),
        opened=opened(being, older),
        refused=being.desk.refused if being.desk else [],
        notes_hidden=len(older),
        whole={name: visible(being, file.lines) for name, file in sorted(files.items()) if name != OWN_FILE} if tidies and tidy_due(being.desk, day) else None,
        single=being.desk.single if being.desk else None,
    )


def _seen(state: NaturalState, other: Being, land: Land | None) -> Seen:
    if not (land and land.shares):
        return Seen(id=other.agent_id, resting=other.resting_until is not None)
    bag = {thing: qty for thing, qty in other.carrying.items() if qty}
    kinds = [t.kind for t in held(state, other.agent_id)]
    return Seen(id=other.agent_id, resting=other.resting_until is not None, carrying=bag, tools=kinds)


def observe(state: NaturalState, agent_id: str, day: int, land: Land | None = None) -> NaturalObservation:
    being = state.beings[agent_id]
    place = state.places[being.place_id]
    here, held_marks = _split(
        [m for m in state.marks.values() if m.place_id == being.place_id and m.day < day], being, lambda m: m.mark_id
    )
    aims, held_goals = _split(open_goals(being), being, lambda g: _version(g, g.goal_id))
    written, held_notes = _split(live_notes(being), being, lambda n: _version(n, n.note_id))
    marks, old_marks = _last(sorted(here, key=lambda m: (m.day, m.mark_id)), SHOWN["marks"], lambda m: m.mark_id)
    goals, old_goals = _last(aims, SHOWN["goals"], lambda g: g.goal_id)
    room = (NOTES_BESIDE_FILES if land.journal else 0) if land and land.files else SHOWN["notes"]
    recent = len(written) - min(room, len(written))
    notes, old_notes = written[recent:], [n.note_id for n in written[:recent]]
    facts, old_facts = _last(being.facts, SHOWN["facts"], lambda f: f.event_id)
    messages, later = being.inbox[: SHOWN["messages"]], being.inbox[SHOWN["messages"] :]
    seen = NaturalObservation(
        observation_id=f"{agent_id}-d{day:03d}-obs",
        day=day,
        agent_id=agent_id,
        place_id=being.place_id,
        stock=dict(place.stock),
        capacity=dict(place.capacity),
        neighbours=_neighbours(state, being.place_id, land),
        present=[
            _seen(state, other, land)
            for other in state.beings.values()
            if other.agent_id != agent_id and other.place_id == being.place_id
        ],
        marks=marks,
        messages=messages,
        carrying=dict(being.carrying),
        energy_ae=being.energy_ae,
        billing_cycle=state.cycle_id if state.energy_period else None,
        goals=goals,
        notes=notes,
        facts=facts,
        plan=being.plan,
        last_plan=being.last_plan,
        left_out=[
            *old_marks,
            *(m.message_id for m in later),
            *(r.request_id for r in being.asked_of_me[SHOWN["requests"] :]),
            *old_goals,
            *old_notes,
            *old_facts,
            *(m.mark_id for m in held_marks),
            *(g.goal_id for g in held_goals),
            *(n.note_id for n in held_notes),
        ],
        **_new_senses(state, being, day, land),
        desk=(box_view(being, written[:recent], day) if land.boxes else _desk(being, written[:recent], day, land.tidies)) if land and land.files else None,
        last_said=being.last_said,
    )
    if land and land.warns and being.plan:
        step = being.plan.steps[being.plan.position]
        if problem := foresee(seen, step.model_dump(mode="json")):
            seen.plan_check = StepCheck(step=being.plan.position + 1, action=problem.action, reason=problem.reason)
    return seen


def _observe(ctx: DayContext) -> None:
    config = ctx.manifest.config
    if config.refill == "tabungan":
        release = ctx.mind.savings(ctx.day)
        if release and (
            release["cycle_id"] != ctx.state.cycle_id or release["period"] != ctx.state.energy_period
            or release["energy"] != {a: b.energy_ae for a, b in ctx.state.beings.items()}
        ):
            ctx.emit("energy_released", release)
    else:
        if config.refill:
            shares = dict.fromkeys(ctx.state.beings, quota(config))
            if cycle := ctx.mind.new_cycle(ctx.day, ctx.state.cycle_id, shares):
                ctx.emit("energy_refilled", cycle)
        for bill in ctx.mind.late_bills(ctx.day):
            ctx.emit("energy_corrected", bill)
    frozen = [observe(ctx.state, a, ctx.day, ctx.land) for a, b in ctx.state.beings.items() if b.resting_until is None]
    for obs in frozen:
        excluded = {"billing_cycle"} if obs.billing_cycle is None else set()
        if not ctx.keeps_plans:
            excluded.add("last_plan")
        excluded |= {name for name in NEW_SENSES if getattr(obs, name) is None}
        ctx.emit("observation_frozen", obs.model_dump(mode="json", exclude=excluded))


def _view(obs: NaturalObservation) -> LocalView:
    return LocalView(
        place_id=obs.place_id, stock=obs.stock, present=[s.id for s in obs.present], marks=[m.mark_id for m in obs.marks]
    )


def _triggers(state: NaturalState, being: Being, day: int) -> tuple[list[str], list[str]]:
    mine, rules, plan = [], [], being.plan
    if day == 1:
        rules.append("run_start")
    if being.woke_on == day:
        mine.append("woke")
    if being.waiting_since is not None:
        rules.append("still_waiting")
    if plan is not None:
        if plan.review_day == day:
            mine.append("review_day")
        if plan.review_after is not None and not plan.asked and plan.position >= plan.review_after:
            mine.append("review_due")
        if "message_received" in plan.review_on and any(m.day == day - 1 for m in [*being.inbox, *being.asked_of_me]):
            mine.append("message_received")
        before, now = being.last_view, _view(state.observations[being.agent_id])
        if before:
            before = before.model_copy(update={"marks": [name for name in before.marks if name not in being.withheld]})
        if "local_change" in plan.review_on and before and before.place_id == now.place_id and before != now:
            mine.append("local_change")
        if state.observations[being.agent_id].plan_check:
            rules.append("step_will_fail")
    elif being.plan_ended and being.plan_ended[0] == day - 1:
        rules.append(being.plan_ended[1])
    elif not (mine or rules):
        rules.append("no_plan")
    return mine, rules


def _turns(ctx: DayContext) -> None:
    state, day, turns = ctx.state, ctx.day, []
    for agent_id, being in state.beings.items():
        if being.resting_until is not None:
            turns.append(Turn(agent_id=agent_id, eligible=False, not_scheduled="resting"))
            continue
        mine, rules = _triggers(state, being, day)
        if not (mine or rules):
            turns.append(Turn(agent_id=agent_id, eligible=False, not_scheduled="standing_plan"))
            continue
        decision_id = f"{agent_id}-d{day:03d}"
        turns.append(
            Turn(
                agent_id=agent_id,
                eligible=True,
                opportunity_id=f"{decision_id}-o1",
                decision_id=decision_id,
                agent_triggers=mine,
                protocol_triggers=rules,
                waiting_since=being.waiting_since,
            )
        )
    ctx.emit("turns_opened", {"turns": [t.model_dump(mode="json") for t in turns]})
    lots = ctx.draw("giliran", [t.agent_id for t in turns if t.eligible])
    since = {t.agent_id: t.waiting_since or day for t in turns}
    order = sorted(lots, key=lambda agent_id: since[agent_id])
    ctx.emit("turn_order", {"order": order, "waited_days": {a: day - since[a] for a in order}})


def _check_world(state: NaturalState, being: Being, decision: Decision) -> None:
    action = decision.action
    if isinstance(action, (Say, Give, Ask)) and (action.target_id not in state.beings or action.target_id == being.agent_id):
        raise DecisionRefused("penerima_tidak_dikenal")
    if isinstance(action, (CancelPlan, ContinuePlan)) and (being.plan is None or being.plan.plan_id != action.plan_id):
        raise DecisionRefused("rencana_bukan_milik_atau_tidak_aktif")


class Verdict(NamedTuple):
    """Jawaban yang sudah diperiksa. decision kosong berarti tidak ada yang dijalankan."""

    outcome: str
    reason: str | None
    decision: Decision | None = None
    goals: Sequence[dict[str, Any]] = ()
    note: dict[str, Any] | None = None


def _judge(ctx: DayContext, being: Being, result: ProviderResult, decision_id: str) -> Verdict:
    """Bila hanya catatannya yang ditolak, goals tetap dibawa, karena jumlahnya ikut tercatat di decision_made."""
    if result.outcome != "ok":
        return Verdict(result.outcome, result.reason)
    shown, goals = result.context.items_loaded if result.context else [], ()
    try:
        decision = parse_decision(result.decision, ctx.manifest.rules_version)
        _check_world(ctx.state, being, decision)
        if isinstance(decision.action, SetPlan) and len(decision.action.steps) > ctx.manifest.config.max_plan_days:
            raise DecisionRefused("rencana_terlalu_panjang")
        goals = goal_events(being, decision, decision_id, ctx.day, shown)
        note = note_event(being, decision, decision_id, ctx.day, shown)
    except DecisionRefused as refused:
        return Verdict("invalid", str(refused), goals=goals)
    return Verdict(result.outcome, result.reason, decision, goals, note)


def _decision_record(ctx: DayContext, turn: Turn, obs: NaturalObservation, result: ProviderResult, verdict: Verdict) -> dict[str, Any]:
    decision, attempt, context, measured = verdict.decision, result.attempt, result.context, {}
    if ctx.mind.measures_text:
        invalid = verdict.outcome == "invalid"
        measured = {"too_long": text_violations(result.decision, ctx.manifest.rules_version) if invalid else []}
    return {
        "decision_id": turn.decision_id,
        "opportunity_id": turn.opportunity_id,
        "observation_id": obs.observation_id,
        "agent_id": turn.agent_id,
        "source": result.source,
        "outcome": verdict.outcome,
        "reason": verdict.reason,
        "valid": decision is not None,
        "action": decision and decision.action.model_dump(mode="json"),
        "goal_changes": len(verdict.goals),
        "note_change": verdict.note is not None,
        "closed": verdict.outcome in CLOSING_OUTCOMES,
        "prompt_version": context.prompt_version if context else None,
        "model_version": result.model_version,
        **measured,
        "context": context and context.recorded(),
        "cost_ae": attempt.cost_ae or 0 if attempt else 0,
    }


def _interrupt_plan(ctx: DayContext, being: Being, action: Any, decision_id: str, made: str) -> None:
    """Rencana lama ditunda bila aturannya mempertahankan rencana, selain itu ditutup."""
    if being.plan is None:
        return
    owner = {"agent_id": being.agent_id, "plan_id": being.plan.plan_id}
    if not ctx.keeps_plans or isinstance(action, (SetPlan, CancelPlan)):
        ended = "cancelled" if isinstance(action, CancelPlan) else "replaced"
        ctx.emit("plan_closed", {**owner, "reason": ended, "decision_id": decision_id}, cause_id=made)
    elif not isinstance(action, ContinuePlan):
        asleep = isinstance(action, Rest)
        payload = {**owner, "decision_id": decision_id, "cause": "rest" if asleep else "action", "days": action.days if asleep else 1}
        ctx.emit("plan_postponed", payload, cause_id=made)


def _write_desk(ctx: DayContext, being: Being, obs: NaturalObservation, changes: Any, decision_id: str, made: str) -> None:
    land, whole = ctx.land, obs.desk.whole is not None
    if land.boxes:
        events = box_events(being, changes, ctx.day, box_habits(whole, land.guides), decision_id)
    else:
        events = file_events(being, changes, ctx.day, habits(land.journal, land.tidies, whole, land.talks), decision_id)
    for kind, payload in events:
        ctx.emit(kind, payload, cause_id=made)


def _begin_plan_or_rest(ctx: DayContext, agent_id: str, action: Any, decision_id: str, made: str) -> None:
    day = ctx.day
    if isinstance(action, SetPlan):
        plan = StandingPlan(
            plan_id=f"{agent_id}-p{day:03d}",
            decision_id=decision_id,
            steps=action.steps,
            start_day=day + 1,
            end_day=day + len(action.steps),
            review_on=sorted(set(action.review_on)),
            review_day=day + action.review_after_days if action.review_after_days and not ctx.keeps_plans else None,
            review_after=action.review_after_days if ctx.keeps_plans else None,
        )
        ctx.emit("plan_set", {"agent_id": agent_id, "plan": plan.model_dump(mode="json")}, cause_id=made)
    elif isinstance(action, Rest):
        ctx.emit("rest_started", {"agent_id": agent_id, "wake_day": day + action.days, "decision_id": decision_id}, cause_id=made)


def _decide_one(ctx: DayContext, agent_id: str) -> None:
    being, turn = ctx.state.beings[agent_id], ctx.state.turns[agent_id]
    why = {"your_choice": turn.agent_triggers, "calendar": turn.protocol_triggers}
    obs = ctx.state.observations[agent_id].model_copy(update={"why_now": why})
    decision_id = turn.decision_id
    result = ctx.mind.ask(decision_id, obs)
    if result is None:
        raise LookupError(f"tidak ada sumber keputusan untuk {decision_id}")
    verdict = _judge(ctx, being, result, decision_id)
    made = ctx.emit("decision_made", _decision_record(ctx, turn, obs, result, verdict))
    if result.attempt:
        _record_attempt(ctx, agent_id, decision_id, result.attempt, made)
    decision = verdict.decision
    if decision is None:
        return
    _interrupt_plan(ctx, being, decision.action, decision_id, made)
    for change in verdict.goals:
        ctx.emit("goal_changed", change, cause_id=made)
    if verdict.note:
        ctx.emit("note_changed", verdict.note, cause_id=made)
    if ctx.land and ctx.land.files:
        _write_desk(ctx, being, obs, decision.file_changes, decision_id, made)
    if ctx.land and ctx.land.talks:
        for kind, payload in speech_events(obs, decision.message):
            ctx.emit(kind, payload, cause_id=made)
    _begin_plan_or_rest(ctx, agent_id, decision.action, decision_id, made)


def _record_attempt(ctx: DayContext, agent_id: str, decision_id: str, attempt: Attempt, made: str) -> None:
    payload = {"owner_id": agent_id, "decision_id": decision_id, **attempt.model_dump(mode="json")}
    ctx.emit("attempt_recorded", payload, cause_id=made)


def _decide(ctx: DayContext) -> None:
    for agent_id in list(ctx.state.order):
        _decide_one(ctx, agent_id)


def _nothing() -> dict[str, Any]:
    return {"carrying": {}, "stock": {}, "waiting": {}, "used": {}, "place_id": None}


def _walk(state: NaturalState, being: Being, action: MoveTo, land: Land) -> tuple[str, str | None, dict]:
    change, path = _nothing(), _road(state, land, being.place_id, action.to)
    if path is None:
        return "failed", "bukan_tetangga", change
    if path == WATER and not has(state, being, "raft"):
        return "failed", "terhalang_air", change
    if path == DRY and not has(state, being, "jar"):
        if not being.carrying["water"]:
            return "failed", "butuh_satu_water", change
        change |= {"carrying": {"water": -1}, "used": {"water": 1}}
    return "done", None, {**change, "place_id": action.to}


def _handle_tool(state: NaturalState, being: Being, action: Any, view: NaturalObservation) -> tuple[str, str | None, dict]:
    change, taking = _nothing(), isinstance(action, Take)
    pile = held(state, being.place_id if taking else being.agent_id)
    found = next((t for t in pile if t.kind == action.item and t.ready_on <= state.day), None)
    if found is None:
        if not taking:
            return "failed", "tidak_punya_barang", change
        seen = any(t.kind == action.item for t in view.tools_here)
        return ("conflict", "keduluan", change) if seen else ("failed", "stok_kosong", change)
    moved = {"holder": being.agent_id, "ready_on": 0} if taking else {"holder": being.place_id, "ready_on": state.day + 1}
    return "done", None, {**change, "tool": found.model_copy(update=moved).model_dump(mode="json")}


def _combine(state: NaturalState, being: Being, action: Combine, land: Land) -> tuple[str, str | None, dict]:
    change, pair = _nothing(), tuple(sorted(action.items))
    for item in pair:
        owned = being.carrying.get(item, 0) + sum(t.kind == item for t in held(state, being.agent_id))
        if owned < pair.count(item):
            return "failed", "tidak_punya_barang", change
    made = land.recipes.get(pair)
    change["tried"] = {"pair": "+".join(pair), "result": made}
    if made is None:
        return "failed", "tidak_menghasilkan", change
    spent = {item: pair.count(item) for item in pair}
    tool = Tool(
        tool_id=f"alat-{being.agent_id}-d{state.day:03d}", kind=made, made_by=being.agent_id, made_day=state.day,
        last_day=state.day + (WORKSHOP_DAYS if standing(state, being.place_id, "workshop") else TOOL_DAYS), holder=being.agent_id,
    )
    return "done", None, {
        **change, "carrying": {item: -qty for item, qty in spent.items()}, "used": spent, "tool": tool.model_dump(mode="json")
    }


def _give(state: NaturalState, being: Being, action: Give, view: NaturalObservation) -> tuple[str, str | None, dict]:
    """failed bila halangannya sudah terlihat pagi itu, conflict bila keadaan berubah sesudahnya."""
    change, seen = _nothing(), next((s for s in view.present if s.id == action.target_id), None)
    tool = next((t for t in held(state, being.agent_id) if t.kind == action.item), None)
    if tool is None and not being.carrying.get(action.item):
        return "failed", "tidak_punya_barang", change
    if seen is None:
        return "failed", "penerima_tidak_hadir", change
    target = state.beings[action.target_id]
    if target.place_id != being.place_id:
        return "conflict", "penerima_sudah_pergi", change
    if target.resting_until is not None:
        return "failed" if seen.resting else "conflict", "penerima_tidur", change
    if load(state, target) >= carry_limit(state, target):
        was = sum(seen.carrying.values()) + len(seen.tools) >= (BASKET_LIMIT if "basket" in seen.tools else CARRY_LIMIT)
        return "failed" if was else "conflict", "penerima_penuh", change
    change["given"] = {"to": target.agent_id, "item": action.item}
    if tool:
        return "done", None, {**change, "tool": tool.model_copy(update={"holder": target.agent_id}).model_dump(mode="json")}
    return "done", None, {**change, "carrying": {action.item: -1}}


def _build(state: NaturalState, being: Being, action: Build) -> tuple[str, str | None, dict]:
    change, site = _nothing(), state.sites.get(being.place_id)
    if site is None:
        return "failed", "tidak_ada_bangunan", change
    if site.stands_until is not None:
        return "failed", "bangunan_sudah_jadi", change
    if site.placed.get(action.item, 0) >= site.needs.get(action.item, 0):
        return "failed", "bahan_tidak_dibutuhkan", change
    if not being.carrying.get(action.item):
        return "failed", "tidak_punya_barang", change
    return "done", None, {**change, "carrying": {action.item: -1}, "used": {action.item: 1}, "built": {"item": action.item}}


def _what(action: Any, status: str, from_place: str, change: dict[str, Any]) -> str | None:
    if isinstance(action, MoveTo):
        return f"{from_place}->{action.to}"
    if isinstance(action, Move):
        return f"{from_place}->{change['place_id'] or 'tetap'}"
    if isinstance(action, (Take, Drop)):
        moved = abs(change["carrying"].get(action.item, 1)) if status == "done" else 0
        return f"{moved} {action.item}"
    if isinstance(action, Combine):
        return f"{'+'.join(action.items)}->{change['tried']['result'] or 'tidak ada'}" if "tried" in change else "+".join(action.items)
    if isinstance(action, Say):
        return f"ke {action.target_id}"
    if isinstance(action, Give):
        return f"{int(status == 'done')} {action.item} ke {action.target_id}"
    if isinstance(action, Ask):
        return f"{action.item} dari {action.target_id}"
    if isinstance(action, Build):
        return f"{int(status == 'done')} {action.item} ke bangunan"
    return None


def _go_around(state: NaturalState, being: Being, action: Move) -> tuple[str, str | None, dict]:
    change, dry = _nothing(), action.steps == 2 and not has(state, being, "jar")
    if dry and not being.carrying["water"]:
        return "failed", "butuh_satu_water", change
    if dry:
        change |= {"carrying": {"water": -1}, "used": {"water": 1}}
    index = PLACES.index(being.place_id) + action.direction * action.steps
    return "done", None, {**change, "place_id": PLACES[index % len(PLACES)]}


def _take(state: NaturalState, being: Being, action: Take, view: NaturalObservation) -> tuple[str, str | None, dict]:
    stock, change, room = state.places[being.place_id].stock, _nothing(), carry_limit(state, being) - load(state, being)
    if room <= 0:
        return "failed", "bawaan_penuh", change
    if action.item not in stock:
        return _handle_tool(state, being, action, view)
    if not stock[action.item]:
        return ("conflict", "keduluan", change) if view.stock[action.item] else ("failed", "stok_kosong", change)
    qty = 2 if room >= 2 and stock[action.item] >= 2 and has(state, being, "tool") else 1
    return "done", None, {**change, "carrying": {action.item: qty}, "stock": {action.item: -qty}}


def _drop(state: NaturalState, being: Being, action: Drop, view: NaturalObservation, land: Land | None) -> tuple[str, str | None, dict]:
    place, change, item = state.places[being.place_id], _nothing(), action.item
    if item not in being.carrying:
        return _handle_tool(state, being, action, view)
    if not being.carrying[item]:
        return "failed", "tidak_punya_barang", change
    unlimited = bool(land and land.recipes)
    if not unlimited and place.stock[item] + place.waiting[item] >= place.capacity[item]:
        return "failed" if view.stock[item] >= view.capacity[item] else "conflict", "lokasi_penuh", change
    return "done", None, {**change, "carrying": {item: -1}, "waiting": {item: 1}}


def _attempt_action(
    state: NaturalState, being: Being, action: Any, view: NaturalObservation, land: Land | None = None
) -> tuple[str, str | None, dict]:
    if isinstance(action, MoveTo):
        return _walk(state, being, action, land)
    if isinstance(action, Move):
        return _go_around(state, being, action)
    if isinstance(action, Take):
        return _take(state, being, action, view)
    if isinstance(action, Drop):
        return _drop(state, being, action, view, land)
    if isinstance(action, Combine):
        return _combine(state, being, action, land)
    if isinstance(action, Give):
        return _give(state, being, action, view)
    if isinstance(action, Build):
        return _build(state, being, action)
    change = _nothing()
    if isinstance(action, Observe) and land and land.paths:
        near = {name: {t: n for t, n in state.places[name].stock.items() if n} for name in sorted(land.paths[being.place_id])}
        return "done", None, {**change, "seen": near}
    if isinstance(action, LeaveMark):
        if not being.carrying["fiber"]:
            return "failed", "butuh_satu_fiber", change
        return "done", None, {**change, "carrying": {"fiber": -1}, "used": {"fiber": 1}}
    if isinstance(action, (Say, Ask)) and action.target_id not in {s.id for s in view.present}:
        return "failed", "penerima_tidak_hadir", change
    return "done", None, change


class Due(NamedTuple):
    """Tindakan yang dijalankan hari ini. step hanya terisi bila asalnya rencana."""

    action: Any
    source: str
    decision_id: str
    step: int | None
    cause_id: str | None


def _due(ctx: DayContext, being: Being) -> Due | None:
    chosen, plan = ctx.state.chosen.get(being.agent_id), being.plan
    if chosen and chosen.valid:
        if isinstance(chosen.action, ContinuePlan):
            return Due(plan.steps[plan.position], "continued_plan", chosen.decision_id, plan.position, chosen.event_id)
        return Due(chosen.action, "decision", chosen.decision_id, None, chosen.event_id)
    if plan and being.resting_until is None and plan.start_day <= ctx.day and (ctx.keeps_plans or ctx.day <= plan.end_day):
        return Due(plan.steps[plan.position], "standing_plan", plan.decision_id, plan.position, plan.event_id)
    return None


def _follow_up(ctx: DayContext, being: Being, action: Any, done: str) -> None:
    """Akibat tindakan yang berhasil, selain perubahan barang dan lokasi."""
    agent_id, day = being.agent_id, ctx.day
    if isinstance(action, LeaveMark):
        mark = Mark(mark_id=f"tanda-{agent_id}-d{day:03d}", author=agent_id, place_id=being.place_id, day=day, text=action.text)
        ctx.emit("mark_left", mark.model_dump(mode="json"), cause_id=done)
    elif isinstance(action, Say):
        message = Message(message_id=f"pesan-{agent_id}-d{day:03d}", sender=agent_id, recipient=action.target_id, day=day, text=action.text)
        ctx.emit("message_sent", message.model_dump(mode="json"), cause_id=done)
    elif isinstance(action, Ask):
        request = Request(request_id=f"minta-{agent_id}-d{day:03d}", sender=agent_id, recipient=action.target_id, day=day, item=action.item)
        ctx.emit("goods_asked", request.model_dump(mode="json"), cause_id=done)
    elif isinstance(action, Build):
        site = ctx.state.sites[being.place_id]
        if site.placed == site.needs:
            payload = {"place_id": site.place_id, "kind": site.kind, "placed_by": dict(site.placed_by), "stands_until": day + SITE_DAYS}
            ctx.emit("site_done", payload, cause_id=done)


def _act_one(ctx: DayContext, being: Being, due: Due) -> None:
    agent_id, action = being.agent_id, due.action
    plan_id = being.plan.plan_id if due.source in PLAN_SOURCES else None
    status, reason, changes = _attempt_action(ctx.state, being, action, ctx.state.observations[agent_id], ctx.land)
    what = {"what": _what(action, status, being.place_id, changes)} if ctx.land else {}
    done = ctx.emit(
        "action_done",
        {
            "agent_id": agent_id,
            "action_source": due.source,
            "decision_id": due.decision_id,
            "plan_id": plan_id,
            "step": due.step,
            "action": action.model_dump(mode="json"),
            "status": status,
            "reason": reason,
            "from_place": being.place_id,
            "changes": changes,
            **what,
        },
        cause_id=due.cause_id,
    )
    if status == "done":
        _follow_up(ctx, being, action, done)
    if plan_id and (status != "done" or due.step + 1 == len(being.plan.steps)):
        ended = "plan_finished" if status == "done" else "plan_failed"
        ctx.emit("plan_closed", {"agent_id": agent_id, "plan_id": plan_id, "reason": ended, "decision_id": due.decision_id}, cause_id=done)


def _act(ctx: DayContext) -> None:
    due = {agent_id: found for agent_id, being in ctx.state.beings.items() if (found := _due(ctx, being))}
    order = ctx.draw("konflik", list(due))
    ctx.emit("action_order", {"order": order})
    for agent_id in order:
        _act_one(ctx, ctx.state.beings[agent_id], due[agent_id])


STATUS = {
    "budget_denied": "deferred",
    "rate_limited": "interrupted",
    "unavailable": "interrupted",
    "unknown": "interrupted",
    "refused": "blocked",
    "filtered": "blocked",
    "local_block": "blocked",
    "invalid": "invalid",
}


def _close(ctx: DayContext) -> None:
    state = ctx.state
    for agent_id, being in state.beings.items():
        turn, chosen, act = state.turns[agent_id], state.chosen.get(agent_id), state.acted.get(agent_id)
        source = act.source if act else "none"
        if turn.not_scheduled == "resting":
            status = "resting"
        elif source == "standing_plan":
            status = "following_plan"
        elif source == "continued_plan":
            status = "continuing_plan"
        elif source == "decision":
            status = "decided"
        else:
            status = STATUS[chosen.outcome] if chosen else "idle"
        prior = None if source in ("decision", "continued_plan") else act.decision_id if act else being.ruling_decision
        ctx.emit(
            "agent_day",
            {
                "agent_id": agent_id,
                "eligible": turn.eligible,
                "opportunity_id": turn.opportunity_id,
                "decision_id": turn.decision_id,
                "prior_decision_id": prior,
                "request_outcome": chosen.outcome if chosen else None,
                "action_source": source,
                "day_status": status,
                "wake_day": being.resting_until,
                **({"energy_end_ae": being.energy_ae, "cycle_id": state.cycle_id, "period": state.energy_period}
                   if ctx.manifest.config.refill == "tabungan" else {}),
            },
            cause_id=act.event_id if act else chosen.event_id if chosen else None,
        )
    ctx.emit("day_closed", {"flow": {thing: state.flow[thing].model_dump(exclude_none=True) for thing in things_of(state)}})


PHASES: dict[str, Callable[[DayContext], None]] = {
    "open": _open,
    "observe": _observe,
    "turns": _turns,
    "decide": _decide,
    "act": _act,
    "close": _close,
}


def total(state: NaturalState, thing: str) -> int:
    placed = sum(p.stock[thing] + p.waiting[thing] for p in state.places.values())
    return placed + sum(b.carrying[thing] for b in state.beings.values())


def check_invariants(state: NaturalState) -> None:
    things = things_of(state)
    useful = "wood" in things
    for being in state.beings.values():
        most = BASKET_LIMIT if useful else CARRY_LIMIT
        if min(being.carrying.values()) < 0 or load(state, being) > most or being.energy_ae < 0:
            raise InvariantError(f"hari {state.day}: bawaan atau energi {being.agent_id} tidak sah")
        if being.plan and being.plan.position >= len(being.plan.steps):
            raise InvariantError(f"hari {state.day}: rencana {being.plan.plan_id} sudah habis tetapi masih aktif")
    for tool in state.tools.values():
        if tool.holder not in state.beings and tool.holder not in state.places or tool.last_day < state.day:
            raise InvariantError(f"hari {state.day}: alat {tool.tool_id} tidak sah")
    for site in state.sites.values():
        if any(not 0 <= site.placed[item] <= need for item, need in site.needs.items()) or (site.stands_until or state.day) < state.day:
            raise InvariantError(f"hari {state.day}: bangunan di {site.place_id} tidak sah")
    for place in state.places.values():
        for thing in things:
            over = not useful and place.stock[thing] + place.waiting[thing] > place.capacity[thing]
            if place.stock[thing] < 0 or place.waiting[thing] < 0 or over:
                raise InvariantError(f"hari {state.day}: stok {thing} di {place.place_id} tidak sah")
    for thing, flow in state.flow.items():
        if flow.start + flow.regrown - flow.used - (flow.decayed or 0) != total(state, thing):
            raise InvariantError(f"hari {state.day}: jumlah {thing} tidak seimbang")


def _day_opened(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    s.day = e.day
    s.observations, s.turns, s.order, s.chosen, s.acted = {}, {}, [], {}, {}
    s.flow = {thing: Flow(start=total(s, thing)) for thing in things_of(s)}


def _mark_expired(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    del s.marks[p["mark_id"]]


def _drop_released(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    place = s.places[p["place_id"]]
    place.waiting[p["item"]] -= p["qty"]
    place.stock[p["item"]] += p["qty"]


def _regrown(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    s.places[p["place_id"]].stock[p["item"]] += p["qty"]
    s.flow[p["item"]].regrown += p["qty"]


def _decayed(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    place, qty = s.places[p["place_id"]], p["qty"]
    if qty not in (0, 1) or qty > p["kept"] or place.stock[p["item"]] < qty:
        raise ValueError(f"pelapukan {p['place_id']} {p['item']} tidak sah")
    place.stock[p["item"]] -= qty
    for flow in s.flow.values():
        flow.decayed = flow.decayed or 0
    s.flow[p["item"]].decayed += qty


def _tool_worn(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    tool = s.tools.pop(p["tool_id"])
    if tool.holder != p["holder"] or tool.last_day >= e.day:
        raise ValueError(f"alat {tool.tool_id} belum aus")
    if tool.holder in s.beings:
        being = s.beings[tool.holder]
        fact = Fact(event_id=e.event_id, day=e.day, action="tool_worn", status="done", what=tool.kind)
        being.facts = [*being.facts, fact][-FACTS_KEPT:]


def _agent_woke(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["agent_id"]]
    being.resting_until, being.woke_on, being.ruling_decision = None, e.day, None


def _message_delivered(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    message = next(m for m in s.mail if m.message_id == p["message_id"])
    s.mail = [m for m in s.mail if m is not message]
    s.beings[message.recipient].inbox.append(message)


def _observation_frozen(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    obs = NaturalObservation.model_validate_json(json.dumps(p))
    s.observations[obs.agent_id] = obs
    if obs.known_places is not None:
        near = {thing: qty for thing, qty in obs.stock.items() if qty}
        site = obs.site and f"{obs.site.kind}, {'belum jadi' if obs.site.stands_until is None else 'sudah jadi'}"
        s.beings[obs.agent_id].places_seen[obs.place_id] = Known(
            place_id=obs.place_id, day=e.day, stock=near, paths=obs.neighbours, site=site
        )


def _turns_opened(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    s.turns = {t["agent_id"]: Turn.model_validate(t) for t in p["turns"]}
    for agent_id, obs in s.observations.items():
        s.beings[agent_id].last_view = _view(obs)
    for agent_id, turn in s.turns.items():
        if "review_due" in turn.agent_triggers:
            s.beings[agent_id].plan.asked = True


def _turn_order(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    s.order = list(p["order"])


def _decision_made(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["agent_id"]]
    action = p["action"] and ACTION.validate_json(json.dumps(p["action"]))
    s.chosen[being.agent_id] = Chosen(
        decision_id=p["decision_id"], event_id=e.event_id, outcome=p["outcome"], valid=p["valid"], action=action
    )
    if p["closed"]:
        s.closed[p["decision_id"]] = p["outcome"]
    if p["outcome"] not in WAITS:
        being.waiting_since = None
    elif being.waiting_since is None:
        being.waiting_since = e.day
    context = p["context"]
    if not context:
        return
    shown, old_record = context["items_loaded"], "processed" not in context
    answered = context["delivery"] == "terkirim" if old_record else p["outcome"] in ANSWERED
    blocked = not old_record and p["outcome"] in BLOCKED
    if blocked:
        being.withheld = [*being.withheld, *(n for n in _suspects(s, being, shown) if n not in being.withheld)]
    if answered or blocked:
        clear_answered(being)
        seen = s.observations.get(being.agent_id)
        if seen and seen.desk and seen.desk.whole is not None and (p["valid"] or blocked):
            tidied(being, e.day)
        being.inbox = [m for m in being.inbox if m.message_id not in shown]
        being.asked_of_me = [r for r in being.asked_of_me if r.request_id not in shown]
    if answered:
        being.last_plan = None
        being.answered_on = e.day
        being.known = [*being.known, *(i for i in shown if i not in being.known)]


def _attempt_recorded(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["owner_id"]]
    being.energy_ae = max(0, being.energy_ae - (p["reserved_ae"] if p["cost_ae"] is None else p["cost_ae"]))


def _energy_released(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    period, share = p["period"], p["share_ae"]
    if not 1 <= period <= 30 or share < 0 or (s.cycle_id == p["cycle_id"] and period < s.energy_period):
        raise ValueError("periode energi tidak sah")
    if set(p["energy"]) != set(s.beings) or set(p["saved"]) != set(s.beings):
        raise ValueError("pemilik tabungan tidak lengkap")
    cap = s.savings_cap_ae
    if cap is None or max(p["saved"].values()) > cap // len(s.beings):
        raise ValueError("tabungan di luar batas individu")
    if share != (cap - sum(p["saved"].values())) // len(s.beings):
        raise ValueError("jatah tidak sesuai batas dunia")
    for agent, balance in p["energy"].items():
        if p["saved"][agent] < 0 or not 0 <= balance <= p["saved"][agent] + share * period // 30:
            raise ValueError(f"saldo {agent} di luar jatah")
        s.beings[agent].energy_ae = balance
    s.cycle_id, s.energy_period = p["cycle_id"], period


def _energy_refilled(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    if p["cycle_id"] == s.cycle_id or set(p["energy"]) != set(s.beings):
        raise ValueError(f"isi ulang siklus {p['cycle_id']} tidak sah")
    s.cycle_id, s.corrected = p["cycle_id"], {}
    for agent_id, energy in p["energy"].items():
        s.beings[agent_id].energy_ae = energy


def _energy_corrected(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being, before, after = s.beings[p["agent_id"]], p["before_ae"], p["after_ae"]
    if before == after or s.corrected.get(p["attempt_id"], before) != before:
        raise ValueError(f"koreksi {p['attempt_id']} tidak berurutan")
    being.energy_ae = max(0, being.energy_ae + before - after)
    s.corrected[p["attempt_id"]] = after


def _plan_closed(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["agent_id"]]
    if being.plan is None or being.plan.plan_id != p["plan_id"]:
        raise ValueError(f"rencana {p['plan_id']} tidak aktif")
    being.last_plan = PlanEnd(
        plan_id=p["plan_id"], day=e.day, how=p["reason"], steps_done=being.plan.position, steps_total=len(being.plan.steps)
    )
    being.plan, being.ruling_decision = None, None
    being.plan_ended = (e.day, p["reason"]) if p["reason"] in ("plan_finished", "plan_failed") else None


def _goal_changed(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    apply_goal(s.beings[p["agent_id"]], p)


def _note_changed(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    apply_note(s.beings[p["agent_id"]], p)


def _file_event(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["agent_id"]]
    (apply_box if being.desk and being.desk.boxes else apply_file)(being, e.kind, p, e.day)


def _plan_set(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being, plan = s.beings[p["agent_id"]], StandingPlan.model_validate_json(json.dumps(p["plan"]))
    if being.plan:
        raise ValueError(f"{being.agent_id} masih punya rencana aktif")
    being.plan, being.ruling_decision = plan.model_copy(update={"event_id": e.event_id}), plan.decision_id


def _plan_postponed(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["agent_id"]]
    if being.plan is None or being.plan.plan_id != p["plan_id"]:
        raise ValueError(f"rencana {p['plan_id']} tidak aktif")
    if p["days"] < 1:
        raise ValueError("penundaan paling sedikit satu hari")
    being.plan.postponed = (being.plan.postponed or 0) + p["days"]


def _rest_started(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being = s.beings[p["agent_id"]]
    being.resting_until, being.ruling_decision = p["wake_day"], p["decision_id"]


def _action_order(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    if len(set(p["order"])) != len(p["order"]):
        raise ValueError("urutan aksi memuat individu ganda")


def _action_done(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    being, change = s.beings[p["agent_id"]], p["changes"]
    if being.agent_id in s.acted:
        raise ValueError(f"{being.agent_id} sudah bertindak hari ini")
    place = s.places[being.place_id]
    for pile, name in ((being.carrying, "carrying"), (place.stock, "stock"), (place.waiting, "waiting")):
        for thing, qty in change[name].items():
            pile[thing] += qty
            if pile[thing] < 0:
                raise ValueError(f"{thing} menjadi negatif")
    for thing, qty in change["used"].items():
        s.flow[thing].used += qty
    if change["place_id"]:
        being.place_id = change["place_id"]
    if tool := change.get("tool"):
        s.tools[tool["tool_id"]] = Tool.model_validate(tool)
    if given := change.get("given"):
        target = s.beings[given["to"]]
        if target.place_id != place.place_id or target is being:
            raise ValueError(f"{target.agent_id} tidak berada di tempat pemberian")
        if not change.get("tool"):
            target.carrying[given["item"]] += 1
        got = Fact(
            event_id=e.event_id, day=e.day, action="received", status="done", what=f"1 {given['item']} dari {being.agent_id}"
        )
        target.facts = [*target.facts, got][-FACTS_KEPT:]
    if built := change.get("built"):
        site = s.sites[place.place_id]
        site.placed[built["item"]] += 1
        site.placed_by[being.agent_id] = site.placed_by.get(being.agent_id, 0) + 1
    if tried := change.get("tried"):
        being.tried[tried["pair"]] = tried["result"]
    for name, stock in change.get("seen", {}).items():
        before = being.places_seen.get(name)
        being.places_seen[name] = Known(
            place_id=name, day=e.day, stock=stock, paths=before and before.paths, site=before and before.site
        )
    s.acted[being.agent_id] = Acted(
        source=p["action_source"], decision_id=p["decision_id"], event_id=e.event_id, status=p["status"]
    )
    if p["action_source"] in PLAN_SOURCES:
        if STEP.validate_json(json.dumps(p["action"])) != being.plan.steps[being.plan.position]:
            raise ValueError(f"langkah {p['plan_id']} berbeda dari rencana")
        being.plan.position += 1
    fact = Fact(event_id=e.event_id, day=e.day, action=p["action"]["kind"], status=p["status"], reason=p["reason"], what=p.get("what"))
    being.facts = [*being.facts, fact][-FACTS_KEPT:]


def _mark_left(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    s.marks[p["mark_id"]] = Mark.model_validate(p)


def _message_sent(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    s.mail.append(Message.model_validate(p))


def _message_tried(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    said = Said.model_validate(p["said"])
    if said.day != e.day:
        raise ValueError("hari pesan tidak cocok")
    s.beings[p["agent_id"]].last_said = said


def _site_worn(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    site = s.sites[p["place_id"]]
    if site.stands_until is not None or site.placed[p["item"]] < 1:
        raise ValueError(f"bangunan di {site.place_id} tidak bisa melapuk")
    site.placed[p["item"]] -= 1


def _site_done(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    site = s.sites[p["place_id"]]
    if site.placed != site.needs or site.stands_until is not None:
        raise ValueError(f"bangunan di {site.place_id} belum lengkap")
    site.stands_until = p["stands_until"]


def _site_gone(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    site = s.sites[p["place_id"]]
    if site.stands_until is None or site.stands_until >= e.day:
        raise ValueError(f"bangunan di {site.place_id} belum waktunya runtuh")
    site.placed, site.placed_by, site.stands_until = dict.fromkeys(site.needs, 0), {}, None


def _goods_asked(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    request = Request.model_validate(p)
    s.beings[request.recipient].asked_of_me.append(request)


def _agent_day(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    if p["agent_id"] not in s.beings:
        raise ValueError(f"{p['agent_id']} tidak dikenal")


def _day_closed(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    if e.day < s.horizon:
        s.queue = sorted([*s.queue, *day_schedule(e.day + 1)], key=lambda item: item.key)


def _item_done(s: NaturalState, p: dict[str, Any], e: Event) -> None:
    if not s.queue or s.queue[0].item_id != p["item_id"]:
        raise ValueError(f"{p['item_id']} bukan kepala antrean")
    s.queue.pop(0)


HANDLERS: dict[str, Callable[[NaturalState, dict[str, Any], Event], None]] = {
    "day_opened": _day_opened,
    "mark_expired": _mark_expired,
    "drop_released": _drop_released,
    "regrown": _regrown,
    "decayed": _decayed,
    "tool_worn": _tool_worn,
    "agent_woke": _agent_woke,
    "message_delivered": _message_delivered,
    "observation_frozen": _observation_frozen,
    "turns_opened": _turns_opened,
    "turn_order": _turn_order,
    "decision_made": _decision_made,
    "attempt_recorded": _attempt_recorded,
    "energy_corrected": _energy_corrected,
    "energy_refilled": _energy_refilled,
    "energy_released": _energy_released,
    "plan_closed": _plan_closed,
    "goal_changed": _goal_changed,
    "note_changed": _note_changed,
    "file_changed": _file_event,
    "file_refused": _file_event,
    "plan_set": _plan_set,
    "plan_postponed": _plan_postponed,
    "rest_started": _rest_started,
    "action_order": _action_order,
    "action_done": _action_done,
    "mark_left": _mark_left,
    "message_sent": _message_sent,
    "message_tried": _message_tried,
    "goods_asked": _goods_asked,
    "site_worn": _site_worn,
    "site_done": _site_done,
    "site_gone": _site_gone,
    "agent_day": _agent_day,
    "day_closed": _day_closed,
    "item_done": _item_done,
}


def apply_in_place(state: NaturalState, event: Event) -> None:
    if event.world_id != state.world_id:
        raise ReducerError(f"{event.event_id} milik dunia {event.world_id}, bukan {state.world_id}")
    if event.seq <= state.log_seq:
        return
    if event.seq != state.log_seq + 1:
        raise EventGap(f"event urutan {state.log_seq + 1} hilang sebelum {event.event_id}")
    handler = HANDLERS.get(event.kind)
    if handler is None:
        raise ReducerError(f"{event.event_id}: jenis event {event.kind} tidak dikenal di dunia natural")
    try:
        handler(state, event.payload, event)
    except (KeyError, ValueError, StopIteration) as error:
        raise ReducerError(f"{event.event_id}: {error}") from None
    state.log_seq = event.seq


def reduce(state: NaturalState, events: list[Event]) -> NaturalState:
    new = state.model_copy(deep=True)
    for event in events:
        apply_in_place(new, event)
    return new


def natural_ledger(path: Any, manifest: NaturalManifest, clock: Any) -> Ledger:
    ledger, energy = Ledger(path, "fixture", clock), manifest.config.energy_ae
    saving = manifest.config.refill == "tabungan"
    active = ledger.current_cycle()
    cycle = FIXTURE_CYCLE
    if saving:
        cycle = active["cycle_id"] if active else f"{clock.utcnow():%Y-%m-%d}"
    ledger.open_cycle(cycle, clock.utcnow(), 30 if saving else 36_500, FIXTURE_CAP_AE)
    for pool, percent in (("life", 60), ("research", 25), ("reserve", 15)):
        ledger.allocate(cycle, "pool", pool, FIXTURE_CAP_AE * percent // 100)
    ledger.allocate(cycle, "world", manifest.world_id, energy)
    ledger.allocate(cycle, "run", manifest.run_id, energy, parent=manifest.world_id)
    if saving:
        ledger.recover(manifest.run_id)
        ledger.allocate_savings(cycle, manifest.world_id, BEINGS, energy)
    else:
        for agent_id in BEINGS:
            owner = f"{manifest.world_id}/{agent_id}"
            ledger.allocate(cycle, "agent", owner, quota(manifest.config), parent=manifest.world_id)
    return ledger


class MixedRecording(ValueError):
    pass


def measures_text(manifest: NaturalManifest, recording: RunStore) -> bool:
    """Run baru menandai bentuk event di manifest. Run tanpa tanda mengikuti bentuk yang sudah terekam."""
    if manifest.measures_text is not None or manifest.rules_version not in MEASURED_RULES:
        return bool(manifest.measures_text)
    shapes = recording.decisions_with("too_long")
    if len(shapes) > 1:
        raise MixedRecording(f"rekaman {manifest.run_id} mencampur dua bentuk event keputusan")
    return shapes == {True}


class NaturalRules:
    last_phase = "close"

    def initial_state(self, manifest: NaturalManifest) -> NaturalState:
        return initial_state(manifest)

    def reduce(self, state: NaturalState, events: list[Event]) -> NaturalState:
        return reduce(state, events)

    def connect(self, engine: Engine, provider: Provider | None, minds: dict[str, Provider | None]) -> Mind:
        from ..providers.natural import NaturalFixtureTransport

        manifest, config = engine.manifest, engine.manifest.config
        if provider is None:
            if config.mode != "fixture":
                raise ValueError("run live hanya dapat dilanjutkan lewat gateway live")
            engine.ledger = natural_ledger(engine.ledger_path, manifest, engine.clock)
            transport = NaturalFixtureTransport(
                manifest.fixture, config.seed, quota(config), config.option_order, manifest.prompt_version
            )
            provider = Gateway(transport, engine.ledger, manifest)
        return Mind(provider, engine.store, measures_text(manifest, getattr(provider, "recording", engine.store)))

    def catch_up(self, engine: Engine) -> None:
        return None

    def process(self, engine: Engine, item: NaturalItem) -> DayContext:
        ctx = DayContext(engine.state.model_copy(deep=True), engine.manifest, item, engine.cortex)
        PHASES[item.phase_name](ctx)
        ctx.emit("item_done", {"item_id": item.item_id})
        check_invariants(ctx.state)
        return ctx


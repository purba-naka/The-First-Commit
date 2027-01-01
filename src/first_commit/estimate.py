from __future__ import annotations

from decimal import Decimal
from typing import Any

from .models import TokenLimits
from .pricing import PriceVersion, max_cost_ae
from .providers.cosmosin import TEMPLATE_OVERHEAD_TOKENS
from .providers.natural import NaturalTransport
from .worlds.natural import NOTES_BESIDE_FILES, SHOWN
from .worlds.natural_land import GOODS, SITES, WIDE_CAPACITY
from .worlds.natural_prompt import NATURAL_MAX_OUTPUT, RULES_OF_PROMPT, TRIED_SHOWN
from .worlds.natural_types import (
    BOX_RULES,
    BOXES,
    GUIDE_LIMIT,
    GUIDE_RULES,
    BoxView,
    BASKET_LIMIT,
    BEINGS,
    BUILD_RULES,
    CARRY_LIMIT,
    FILE_CHANGES,
    FILE_LIMIT,
    FILE_LINES,
    FILE_RULES,
    FOUND_NOTES,
    MAX_TEXT,
    NATURAL_RULES,
    ONLY_FILE_RULES,
    ONE_FILE_LIMIT,
    ONE_FILE_LINES,
    OTHER_FILES,
    OWN_FILE_LIMIT,
    QUERY_LIMIT,
    TEXT_LIMITS,
    PREVIEW,
    SHARE_RULES,
    SPEECH_LIMIT,
    TALK_RULES,
    TIDY_CHANGES,
    TIDY_RULES,
    WARN_RULES,
    USEFUL_RULES,
    WIDE_RULES,
    Combine,
    DeskView,
    Fact,
    FileCard,
    FileLine,
    Give,
    Goal,
    GoalVersion,
    Known,
    Mark,
    Message,
    MoveTo,
    NaturalObservation,
    Note,
    NoteVersion,
    Opened,
    PlanEnd,
    Refusal,
    Request,
    Said,
    Seen,
    Site,
    StandingPlan,
    StepCheck,
    Tool,
)

WIDEST = "\U0001f30a"


def fullest_observation() -> NaturalObservation:
    text, decision, limits = WIDEST * MAX_TEXT, "a10-d9999", TEXT_LIMITS[NATURAL_RULES]
    ended = PlanEnd(plan_id="a10-p9999", day=9999, how="plan_finished", steps_done=7, steps_total=7)
    own, said = WIDEST * limits["own"], WIDEST * limits["say"]
    goal = GoalVersion(revision=999, text=own, status="active", day=9999, origin_decision_id=decision)
    note = NoteVersion(revision=999, text=own, day=9999, origin_decision_id=decision)
    step = {"kind": "move", "direction": -1, "steps": 1}
    names = [f"a10-x{i:06d}" for i in range(max(SHOWN.values()))]
    return NaturalObservation(
        observation_id="a10-d9999-obs",
        day=9999,
        agent_id="a10",
        place_id="l4",
        stock={"water": 99, "fiber": 99},
        capacity={"water": 99, "fiber": 99},
        neighbours={"-1": "l3", "1": "l0"},
        present=[Seen(id=name, resting=False) for name in BEINGS[:-1]],
        marks=[Mark(mark_id=f"tanda-a10-d{i:04d}", author="a10", place_id="l4", day=9999, text=text) for i in range(SHOWN["marks"])],
        messages=[
            Message(message_id=f"pesan-a10-d{i:04d}", sender="a10", recipient="a10", day=9999, text=said)
            for i in range(SHOWN["messages"])
        ],
        carrying={"water": CARRY_LIMIT, "fiber": CARRY_LIMIT},
        energy_ae=9_999_999,
        goals=[Goal(goal_id=name, agent_id="a10", versions=[goal]) for name in names[: SHOWN["goals"]]],
        notes=[Note(note_id=name, agent_id="a10", versions=[note]) for name in names[: SHOWN["notes"]]],
        facts=[
            Fact(event_id=f"d9999-decide-00-{i:03d}", day=9999, action="cancel_plan", status="conflict", reason="penerima_tidak_hadir")
            for i in range(SHOWN["facts"])
        ],
        plan=StandingPlan.model_validate(
            {"plan_id": "a10-p9999", "decision_id": decision, "steps": [step] * 7, "start_day": 9999, "end_day": 9999, "review_on": ["message_received", "local_change"], "review_after": 7}
        ),
        last_plan=ended,
        why_now={
            "your_choice": ["woke", "review_day", "message_received", "local_change"],
            "calendar": ["run_start", "still_waiting", "plan_finished", "no_plan"],
        },
    )


def _fullest_desk(notes: list[Note], tidies: bool) -> DeskView:
    def rows(limit: int) -> list[FileLine]:
        return [FileLine(number=999_999, day=9999, text=WIDEST * (limit // FILE_LINES)) for _ in range(FILE_LINES)]

    looked = [
        Opened(kind="open", what=f"{'x' * 16}.md", lines=rows(FILE_LIMIT)),
        Opened(kind="find", what=WIDEST * QUERY_LIMIT, notes=notes),
    ]
    return DeskView(
        used=OWN_FILE_LIMIT,
        lines=rows(OWN_FILE_LIMIT),
        files=[
            FileCard(name=f"{'x' * 24}.md", used=FILE_LIMIT, changed=9999, **({"opened": 9999, "last": FileLine(number=999_999, day=9999, text=WIDEST * PREVIEW)} if tidies else {}))
        ] * OTHER_FILES,
        opened=max(looked, key=lambda o: len(o.model_dump_json())),
        refused=[Refusal(day=9999, op="tidak_terbaca", reason="hanya_satu_open_atau_find")] * ((TIDY_CHANGES if tidies else FILE_CHANGES) + 1),
        notes_hidden=99_999,
        whole={f"{'x' * 23}{n}.md": rows(FILE_LIMIT) for n in range(OTHER_FILES)} if tidies else None,
    )


def fullest_new(version: str) -> NaturalObservation:
    """Pengamatan terbesar yang mungkin di dunia sejak natural-7. Semua lokasi dikenal dan semua daftar penuh."""
    rules, base = RULES_OF_PROMPT[version], fullest_observation()
    full = {thing: 99 for thing in (GOODS if rules in USEFUL_RULES else ("water", "fiber"))}
    roads = {name: "kering" for name in list(WIDE_CAPACITY)[:3]}
    change: dict[str, Any] = {"stock": full, "capacity": full, "carrying": full}
    fact = Fact(event_id="d9999-act-00-0000", day=9999, action="combine", status="failed", reason="tidak_menghasilkan", what="x" * 45)
    change["facts"] = [fact.model_copy(update={"event_id": f"d9999-act-00-{i:04d}"}) for i in range(SHOWN["facts"])]
    if rules in WIDE_RULES:
        change |= {"place_id": "dako", "neighbours": roads}
        change["known_places"] = [Known(place_id=name, day=9999, stock=full, paths=roads) for name in list(WIDE_CAPACITY)[1:]]
        change["plan"] = base.plan.model_copy(update={"steps": [MoveTo(kind="move", to="dako")] * 7})
    if rules in USEFUL_RULES:
        tool = Tool(tool_id="alat-a10-d9999", kind="tool", made_by="a10", made_day=9999, last_day=9999, holder="a10")
        change |= {"tools": [tool] * BASKET_LIMIT, "tools_here": [tool] * 10 * BASKET_LIMIT, "carry_limit": BASKET_LIMIT}
        change["tried"] = {f"{'x' * 16}+{i:016d}": "basket" for i in range(TRIED_SHOWN)}
        change["plan"] = base.plan.model_copy(update={"steps": [Combine(kind="combine", items=["fiber", "fiber"])] * 7})
    if rules in SHARE_RULES:
        bag = {thing: 2 for thing in GOODS}
        change["present"] = [Seen(id=name, resting=False, carrying=bag, tools=["basket"] * BASKET_LIMIT) for name in BEINGS[:-1]]
        change["requests"] = [
            Request(request_id=f"minta-a10-d{i:04d}", sender="a10", recipient="a10", day=9999, item="x" * 16) for i in range(SHOWN["requests"])
        ]
        change["plan"] = base.plan.model_copy(update={"steps": [Give(kind="give", target_id="a10", item="x" * 16)] * 7})
    if rules in BUILD_RULES:
        kind, needs = SITES["gimo"]
        partly = {item: need - 1 for item, need in needs.items()}
        change["site"] = Site(place_id="gimo", kind=kind, needs=needs, placed=partly, placed_by=dict.fromkeys(BEINGS, 99))
        change["known_places"] = [k.model_copy(update={"site": "workshop, sudah jadi"}) for k in change["known_places"]]
    if rules in FILE_RULES:
        change["notes"] = [] if rules in ONLY_FILE_RULES else base.notes[:NOTES_BESIDE_FILES]
        change["desk"] = _fullest_desk(base.notes[:FOUND_NOTES], rules in TIDY_RULES)
    if rules in WARN_RULES:
        change["plan_check"] = StepCheck(step=7, action="combine", reason="bahan_tidak_dibutuhkan")
        change["why_now"] = {**base.why_now, "calendar": [*base.why_now["calendar"], "step_will_fail"]}
    if rules in TALK_RULES:
        row = FileLine(number=999_999, day=9999, text=WIDEST * (ONE_FILE_LIMIT // ONE_FILE_LINES))
        found = Opened(kind="find", what=WIDEST * QUERY_LIMIT, notes=base.notes[:FOUND_NOTES])
        change["desk"] = change["desk"].model_copy(update={"used": ONE_FILE_LIMIT, "lines": [row] * ONE_FILE_LINES, "files": [], "whole": {}, "opened": found})
        if rules in BOX_RULES:
            share, rows = ONE_FILE_LIMIT // BOXES, [row.model_copy(update={"number": 999_999 - n}) for n in range(ONE_FILE_LINES)]
            boxes = [
                BoxView(name=f"{'x' * 15}{n}", limit=share, when_full="lepas_tertua", used=share, numbers=[line.number for line in rows[n::BOXES]])
                for n in range(BOXES)
            ]
            guide = {"guide": WIDEST * GUIDE_LIMIT, "guide_used": GUIDE_LIMIT, "guide_changed": 9999} if rules in GUIDE_RULES else {}
            change["desk"] = change["desk"].model_copy(update={"lines": rows, "boxes": boxes, **guide})
        change["last_said"] = Said(day=9999, to="a10", status="done", text=WIDEST * SPEECH_LIMIT)
    return base.model_copy(update=change)


def estimate_natural(
    price: PriceVersion, days: int, run_cap_usd: Decimal, max_calls: int, seconds_per_day: float
) -> dict[str, Any]:
    size = len(NaturalTransport(None, price).body(fullest_observation()))
    limits = TokenLimits(max_input_tokens=size + TEMPLATE_OVERHEAD_TOKENS, max_output_tokens=NATURAL_MAX_OUTPUT)
    each, chances = max_cost_ae(price, limits), len(BEINGS) * days
    cap = int(run_cap_usd * 1_000_000)
    return {
        "model": price.model_id,
        "days": days,
        "chances": chances,
        "worst_body_bytes": size,
        "worst_each_ae": each,
        "worst_total_ae": each * chances,
        "run_cap_ae": cap,
        "affordable": cap // len(BEINGS) // each * len(BEINGS),
        "max_calls": max_calls,
        "hours": round(seconds_per_day * days / 3600, 1),
        "seconds_per_call": round(seconds_per_day / len(BEINGS), 1),
    }


def render_estimate(e: dict[str, Any]) -> str:
    reachable = min(e["chances"], e["affordable"], e["max_calls"])
    enough = reachable == e["chances"]
    lines = [
        f"model {e['model']} · 10 individu · {e['days']} hari · tidak ada permintaan yang dikirim",
        f"batas struktural      {e['chances']} permintaan, satu per individu per hari",
        f"permintaan terburuk   {e['worst_body_bytes']} byte masukan, {e['worst_each_ae']} Æ",
        f"biaya terburuk        {e['worst_total_ae']} Æ, setara ${e['worst_total_ae'] / 1_000_000:.4f}",
        f"batas run sekarang    {e['run_cap_ae']} Æ, cukup untuk {e['affordable']} permintaan terburuk",
        f"batas panggilan       {e['max_calls']}",
        f"waktu nyata           {e['hours']} jam, {e['seconds_per_call']} detik per permintaan bila semua bertanya",
        f"terjangkau pasti      {reachable} dari {e['chances']} kesempatan",
    ]
    if not enough:
        lines.append("Pengaturan ini belum menjamin observasi 30 hari yang informatif. Sebagian kesempatan bisa tertunda.")
    lines.append("Biaya nyata biasanya jauh lebih rendah, tetapi batas harus menampung kasus terburuk.")
    return "\n".join(lines)

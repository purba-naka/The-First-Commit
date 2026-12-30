from __future__ import annotations

from decimal import Decimal
from typing import Any

from .models import TokenLimits
from .pricing import PriceVersion, max_cost_ae
from .providers.cosmosin import TEMPLATE_OVERHEAD_TOKENS
from .providers.natural import NaturalTransport
from .worlds.natural import SHOWN
from .worlds.natural_prompt import NATURAL_MAX_OUTPUT
from .worlds.natural_types import (
    BEINGS,
    CARRY_LIMIT,
    MAX_TEXT,
    NATURAL_RULES,
    TEXT_LIMITS,
    Fact,
    Goal,
    GoalVersion,
    Mark,
    Message,
    NaturalObservation,
    Note,
    NoteVersion,
    PlanEnd,
    Seen,
    StandingPlan,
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

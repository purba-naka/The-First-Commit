"""Kontrak natural-6: rencana bertahan saat ada selingan. Rancangan di experiments/rancangan/paket-02-rencana-bertahan.md."""

import json
import re
from collections import Counter

import pytest

from first_commit.chronos import Engine
from first_commit.estimate import fullest_observation
from first_commit.models import TokenLimits
from first_commit.observer import natural_report, render_day, render_summary
from first_commit.pricing import known_prices, max_cost_ae
from first_commit.providers.cosmosin import TEMPLATE_OVERHEAD_TOKENS
from first_commit.providers.natural import NaturalTransport
from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.replay import replay
from first_commit.rng import SplitMix64
from first_commit.store import RunStore
from first_commit.worlds.natural import check_invariants
from first_commit.worlds.natural_prompt import PLAN_PROMPT, _visible, build_natural_messages
from first_commit.worlds.natural_types import ACTION_KINDS, PLAN_ACTION_KINDS, NaturalObservation
from helpers import FakeClock
from natural_helpers import happened, make_natural, reply

NEW = {"prompt": PLAN_PROMPT, "refill": "tabungan", "energy_ae": 6_000_000}
NO_OP, OBSERVE, REST = {"kind": "no_op"}, {"kind": "observe"}, {"kind": "rest", "days": 2}
TAKE, DROP = {"kind": "take", "item": "water"}, {"kind": "drop", "item": "water"}
MOVE = {"kind": "move", "direction": 1, "steps": 1}
SAY, LOST = {"kind": "say", "target_id": "a05", "text": "halo"}, {"kind": "say", "target_id": "a03", "text": "halo"}
GO = {"kind": "continue_plan", "plan_id": "a01-p001"}
CANCEL = {"kind": "cancel_plan", "plan_id": "a01-p001"}


def plan(*steps, **options):
    return {"kind": "set_plan", "steps": list(steps), **options}


def play(*answers, days=8, **config):
    engine = make_natural(*answers, days=days, **{**NEW, **config})
    engine.run_until()
    replay(engine.store)
    return engine


def diary(engine, agent="a01"):
    """Satu baris per hari: sumber dan jenis tindakan, pemicu, lalu cara rencana berakhir."""
    found = {}
    for e in engine.store.events():
        p, row = e.payload, found.setdefault(e.day, ["-", [], None])
        if e.kind == "turns_opened":
            turn = next(t for t in p["turns"] if t["agent_id"] == agent)
            row[1] = turn["agent_triggers"] + turn["protocol_triggers"] if turn["eligible"] else []
        elif p.get("agent_id") == agent and e.kind == "action_done":
            row[0] = f"{p['action_source'].split('_')[0]}:{p['action']['kind']}" + ("" if p["status"] == "done" else "!")
        elif p.get("agent_id") == agent and e.kind == "plan_closed":
            row[2] = p["reason"]
    return found


def acts(engine, agent="a01"):
    return [row[0] for _, row in sorted(diary(engine, agent).items())]


def seen(engine, day, agent="a01"):
    obs = NaturalObservation.model_validate_json(json.dumps(happened(engine, "observation_frozen", day, agent)[0]))
    return _visible(obs, PLAN_PROMPT)


def closings(engine, agent="a01"):
    return [(e.day, e.payload["reason"]) for e in engine.store.events() if e.kind == "plan_closed" and e.payload["agent_id"] == agent]


@pytest.mark.parametrize(
    ("other", "shown"),
    [(SAY, "decision:say"), (NO_OP, "decision:no_op"), (OBSERVE, "decision:observe"), (LOST, "decision:say!"), (DROP, "decision:drop!"), (MOVE, "decision:move")],
)
def test_another_action_only_postpones_the_plan(other, shown):
    ask = {"review_on": ["message_received"]}
    engine = play(reply(1, "a01", plan(OBSERVE, NO_OP, **ask)), reply(1, "a05", {**SAY, "target_id": "a01"}), reply(2, "a01", other), days=5)
    assert acts(engine) == ["decision:set_plan", shown, "standing:observe", "standing:no_op", "decision:no_op"]
    assert closings(engine) == [(4, "plan_finished")]
    [late] = happened(engine, "plan_postponed")
    assert (late["plan_id"], late["decision_id"], late["cause"], late["days"]) == ("a01-p001", "a01-d002", "action", 1)
    assert len(happened(engine, "action_done", agent_id="a01")) == 5
    engine.close()


def test_continuing_runs_exactly_one_step_and_can_finish_the_plan():
    engine = play(reply(1, "a01", plan(OBSERVE, TAKE, MOVE, review_after_days=1)), reply(3, "a01", GO), days=5)
    assert acts(engine)[:4] == ["decision:set_plan", "standing:observe", "continued:take", "standing:move"]
    done = happened(engine, "action_done", 3, "a01")[0]
    assert (done["decision_id"], done["plan_id"], done["step"]) == ("a01-d003", "a01-p001", 1)
    assert happened(engine, "agent_day", 3, "a01")[0]["day_status"] == "continuing_plan"
    assert happened(engine, "plan_postponed") == [] and closings(engine) == [(4, "plan_finished")]
    engine.close()
    last = play(reply(1, "a01", plan(OBSERVE, MOVE, review_after_days=1)), reply(3, "a01", GO), days=4)
    assert acts(last)[2] == "continued:move" and closings(last) == [(3, "plan_finished")] and diary(last)[4][1] == ["plan_finished"]
    last.close()


def test_a_continued_step_that_fails_ends_the_plan():
    engine = play(reply(1, "a01", plan(OBSERVE, DROP, MOVE, review_after_days=1)), reply(3, "a01", GO), days=4)
    assert acts(engine)[2] == "continued:drop!" and closings(engine) == [(3, "plan_failed")] and diary(engine)[4][1] == ["plan_failed"]
    engine.close()


@pytest.mark.parametrize("wrong", ["a01-p002", "a05-p001", "", "a01-p001-x"])
def test_a_wrong_plan_is_an_invalid_answer_and_the_own_step_still_runs(wrong):
    long = plan(*[OBSERVE] * 4, review_after_days=1)
    engine = play(reply(1, "a01", long), reply(1, "a05", long), reply(3, "a01", {**GO, "plan_id": wrong}), days=5)
    made = happened(engine, "decision_made", 3, "a01")[0]
    assert (made["outcome"], made["reason"]) == ("invalid", "rencana_bukan_milik_atau_tidak_aktif")
    assert acts(engine)[2] == "standing:observe" and happened(engine, "plan_postponed", agent_id="a01") == []
    engine.close()


def test_continuing_without_a_plan_is_invalid_and_does_nothing():
    engine = play(reply(1, "a01", GO), days=2)
    assert happened(engine, "decision_made", 1, "a01")[0]["reason"] == "rencana_bukan_milik_atau_tidak_aktif" and acts(engine)[0] == "-"
    engine.close()


def test_a_plan_cannot_contain_itself():
    for step in (GO, CANCEL, plan(OBSERVE), REST, SAY):
        with pytest.raises(DecisionRefused):
            parse_decision(json.dumps({"action": plan(step), "goal_changes": [], "memory_note": None}), "natural-6")


@pytest.mark.parametrize("days", [1, 2, 7])
def test_a_plan_survives_sleep_past_its_old_last_day(days):
    answers = [reply(1, "a01", plan(OBSERVE, TAKE, MOVE, review_after_days=1)), reply(3, "a01", {"kind": "rest", "days": days})]
    awake = 3 + days
    engine = play(*answers, reply(awake, "a01", {**GO}), days=awake + 2)
    lines = acts(engine)
    assert lines[2] == "decision:rest" and lines[3 : awake - 1] == ["-"] * (days - 1)
    assert lines[awake - 1 : awake + 1] == ["continued:take", "standing:move"] and diary(engine)[awake][1] == ["woke"]
    assert happened(engine, "plan_postponed")[0]["days"] == days and closings(engine) == [(awake + 1, "plan_finished")]
    engine.close()


def test_a_plan_can_wait_forever_without_moving():
    asks = {"review_on": ["message_received"]}
    talk = [reply(d, "a05", {**SAY, "target_id": "a01"}) for d in range(1, 31)]
    engine = play(reply(1, "a01", plan(OBSERVE, MOVE, **asks)), *talk, days=30)
    being = engine.state.beings["a01"]
    assert (being.plan.position, being.plan.postponed, closings(engine)) == (0, 29, [])
    assert not [a for a in acts(engine) if a.startswith(("standing", "continued"))]
    engine.close()


@pytest.mark.parametrize("size", range(1, 8))
@pytest.mark.parametrize("after", range(1, 8))
def test_a_review_comes_once_after_that_many_steps_and_never_cuts_the_last_one(size, after):
    engine = play(reply(1, "a01", plan(*[OBSERVE] * size, review_after_days=after)), days=12)
    asked = [d for d, row in diary(engine).items() if "review_due" in row[1]]
    assert asked == ([after + 2] if after < size else [])
    assert closings(engine) == [(size + 1 + (after < size), "plan_finished")]
    assert sum(a == "standing:observe" for a in acts(engine)) == size
    assert happened(engine, "plan_set")[0]["plan"]["review_day"] is None
    engine.close()


def test_a_delay_moves_the_review_with_the_steps():
    asks = {"review_on": ["message_received"], "review_after_days": 2}
    engine = play(reply(1, "a01", plan(*[OBSERVE] * 4, **asks)), reply(1, "a05", {**SAY, "target_id": "a01"}), days=9)
    assert [(d, row[1]) for d, row in diary(engine).items() if row[1]][:3] == [(1, ["run_start"]), (2, ["message_received"]), (5, ["review_due"])]
    engine.close()


def test_a_due_review_is_not_repeated_while_the_plan_waits():
    engine = play(reply(1, "a01", plan(OBSERVE, OBSERVE, OBSERVE, review_after_days=1)), days=7)
    assert [d for d, row in diary(engine).items() if "review_due" in row[1]] == [3]
    assert acts(engine)[:5] == ["decision:set_plan", "standing:observe", "decision:no_op", "standing:observe", "standing:observe"]
    engine.close()


def test_several_reasons_open_one_chance():
    answers = [
        reply(1, "a01", plan(*[OBSERVE] * 4, review_after_days=1, review_on=["message_received", "local_change"])),
        reply(2, "a05", {**SAY, "target_id": "a01"}),
    ]
    engine = play(*answers, days=4)
    triggers = diary(engine)[3][1]
    assert {"review_due", "message_received"} <= set(triggers) and len(happened(engine, "decision_made", 3, "a01")) == 1
    engine.close()


def test_waking_with_a_due_review_asks_once():
    engine = play(
        reply(1, "a01", plan(*[OBSERVE] * 3, review_after_days=1, review_on=["message_received"])),
        reply(1, "a05", {**SAY, "target_id": "a01"}), reply(2, "a01", REST), days=8,
    )
    assert [(d, row[1]) for d, row in diary(engine).items() if row[1]][1:4] == [(2, ["message_received"]), (4, ["woke"]), (6, ["review_due"])]
    engine.close()


@pytest.mark.parametrize("outcome", ["invalid", "refused", "filtered", "local_block", "budget_denied", "rate_limited", "unavailable"])
def test_a_request_without_a_choice_lets_the_step_run_and_blames_nobody(outcome):
    broken = reply(3, "a01", decision="rusak") if outcome == "invalid" else reply(3, "a01", outcome=outcome, decision="x")
    engine = play(reply(1, "a01", plan(OBSERVE, TAKE, MOVE, review_after_days=1)), broken, days=6)
    assert acts(engine)[2] == "standing:take" and happened(engine, "plan_postponed", 3) == []
    assert happened(engine, "agent_day", 3, "a01")[0]["day_status"] == "following_plan"
    waits = outcome in ("budget_denied", "rate_limited", "unavailable")
    assert (diary(engine)[4][1] == ["still_waiting"]) == waits
    assert sum("review_due" in row[1] for row in diary(engine).values()) == 1
    engine.close()


@pytest.mark.parametrize(("choice", "how"), [(plan(MOVE), "replaced"), (CANCEL, "cancelled")])
def test_only_a_new_plan_or_a_cancellation_ends_it_by_choice(choice, how):
    engine = play(reply(1, "a01", plan(OBSERVE, OBSERVE, OBSERVE, review_after_days=1)), reply(3, "a01", choice), days=5)
    assert closings(engine)[0] == (3, how) and happened(engine, "plan_postponed") == []
    assert [e.payload["plan_id"] for e in engine.store.events() if e.kind == "plan_closed"].count("a01-p001") == 1
    engine.close()


def test_the_owner_sees_the_state_of_the_plan():
    engine = play(reply(1, "a01", plan(OBSERVE, TAKE, MOVE, review_after_days=2, review_on=["message_received"])), days=6)
    assert seen(engine, 2)["your_plan"] == {
        "id": "a01-p001", "next_step": OBSERVE, "steps_left": [OBSERVE, TAKE, MOVE], "steps_done": 0, "last_day": 4,
        "ask_me_on": ["message_received"], "ask_me_after_more_steps": 2,
    }
    today = seen(engine, 4)["your_plan"]
    assert (today["next_step"], today["steps_done"], today["last_day"], today["ask_me_after_more_steps"]) == (MOVE, 2, 4, 0)
    after = seen(engine, 5)["your_plan"]
    assert (after["steps_done"], after["last_day"], after["ask_me_after_more_steps"]) == (2, 5, None)
    engine.close()


@pytest.mark.parametrize(
    ("steps", "answer", "expected"),
    [
        ([OBSERVE], None, {"ended_on": 2, "how": "plan_finished", "steps_done": 1, "steps_total": 1}),
        ([DROP, OBSERVE], None, {"ended_on": 2, "how": "plan_failed", "steps_done": 1, "steps_total": 2}),
        ([OBSERVE] * 3, CANCEL, {"ended_on": 3, "how": "cancelled", "steps_done": 1, "steps_total": 3}),
    ],
)
def test_the_end_of_a_plan_is_told_once(steps, answer, expected):
    engine = play(reply(1, "a01", plan(*steps, review_after_days=1)), *([reply(3, "a01", answer)] if answer else []), days=6)
    first = expected["ended_on"] + 1
    assert seen(engine, first)["last_plan"] == {"id": "a01-p001", **expected}
    assert seen(engine, first + 1)["last_plan"] is None and seen(engine, 1)["last_plan"] is None
    engine.close()


def test_the_end_of_a_plan_waits_for_a_request_that_was_answered():
    engine = play(reply(1, "a01", plan(OBSERVE)), reply(3, "a01", outcome="budget_denied"), reply(4, "a01", outcome="unavailable"), days=6)
    assert [bool(seen(engine, d)["last_plan"]) for d in (3, 4, 5, 6)] == [True, True, True, False]
    engine.close()


def test_a_replaced_plan_is_told_beside_the_new_one():
    engine = play(reply(1, "a01", plan(*[OBSERVE] * 3, review_after_days=1)), reply(3, "a01", plan(MOVE, MOVE, review_after_days=1)), days=5)
    view = seen(engine, 5)
    assert view["your_plan"]["id"] == "a01-p003" and view["last_plan"]["how"] == "replaced"
    engine.close()


def test_the_prompt_states_facts_and_gives_no_advice():
    engine = play(days=1)
    obs = NaturalObservation.model_validate_json(json.dumps(happened(engine, "observation_frozen", 1, "a01")[0]))
    engine.close()
    system = build_natural_messages(obs, "undi", PLAN_PROMPT, 47)[0]["content"]
    assert all(f"- {kind}:" in system for kind in PLAN_ACTION_KINDS) and "Keputusan baru mengakhiri rencanamu" not in system
    assert "continue_plan" in system and "setelah sebanyak itu langkah dijalankan" in system and "tetap tersimpan" in system
    advice = r"\b(sebaiknya|usahakan|disarankan agar|harus|selesaikan|konsisten|penting|bagus|jangan|lebih baik)\b"
    new = [line for line in system.splitlines() if "rencana" in line.lower()]
    assert new and not [line for line in new if re.search(advice, line, re.IGNORECASE)]
    assert len(PLAN_ACTION_KINDS) == len(ACTION_KINDS) + 1


@pytest.mark.parametrize("model", ["cx/gpt-6-luna", "deepseek-v4.1-flash-1214"])
def test_the_largest_request_stays_priced(model):
    price = known_prices()[model]
    old, new = (len(NaturalTransport(None, price, "undi", version, 47).body(fullest_observation())) for version in ("alam-id-8", PLAN_PROMPT))
    assert 0 < new - old < 1_600
    if price.tier_max_input_tokens is None or new + TEMPLATE_OVERHEAD_TOKENS <= price.tier_max_input_tokens:
        assert max_cost_ae(price, TokenLimits(max_input_tokens=new + TEMPLATE_OVERHEAD_TOKENS, max_output_tokens=700)) > 0


def test_the_official_report_reads_every_day():
    engine = play(reply(1, "a01", plan(OBSERVE, TAKE, MOVE, review_after_days=1)), reply(3, "a01", GO), days=5)
    report = natural_report(engine.store)
    assert report["summary"]["everyone"]["continued_steps"] == 1 and render_summary(report["summary"])
    events, manifest = engine.store.events(), engine.manifest
    assert "memilih melanjutkan rencananya" in render_day(manifest, events, "a01", 3)
    assert all(render_day(manifest, events, "a01", d) for d in range(1, 6))
    engine.close()


KINDS = ("continue", "continue", "say", "no_op", "observe", "rest", "set", "cancel", "take", "drop", "move", "wrong", "broken", "denied", "down", "refused")


def chaos(seed, days):
    """Jawaban acak yang sah, salah, terlambat dan bertabrakan, untuk setiap agent setiap hari."""
    rng, answers = SplitMix64.from_seed(seed, "kacau"), []
    steps = [OBSERVE, OBSERVE, NO_OP, NO_OP, MOVE, MOVE, {**MOVE, "direction": -1}, {**MOVE, "steps": 2}, TAKE, DROP]

    def some(items):
        return items[rng.next() % len(items)]

    current = {}
    for day in range(1, days + 1):
        for n in range(1, 11):
            who, kind = f"a{n:02d}", some(KINDS) if rng.next() % 6 else "set"
            mine = current.get(who, f"{who}-p001")
            if kind == "set":
                options = {"review_on": [x for x in ("message_received", "local_change") if rng.next() % 4]}
                if rng.next() % 3:
                    options["review_after_days"] = 1 + rng.next() % 4
                action, current[who] = plan(*(some(steps) for _ in range(1 + rng.next() % 7)), **options), f"{who}-p{day:03d}"
            else:
                action = {
                    "continue": {**GO, "plan_id": mine}, "cancel": {**CANCEL, "plan_id": mine}, "wrong": {**GO, "plan_id": "a01-p999"},
                    "say": {**SAY, "target_id": f"a{1 + rng.next() % 10:02d}"}, "rest": {"kind": "rest", "days": 1 + rng.next() % 7},
                    "no_op": NO_OP, "observe": OBSERVE, "take": TAKE, "drop": DROP, "move": MOVE,
                }.get(kind, NO_OP)
            bad = {"broken": {"decision": "{"}, "denied": {"outcome": "budget_denied"}, "down": {"outcome": "unavailable"}, "refused": {"outcome": "refused", "decision": "x"}}
            answers.append(reply(day, who, **bad[kind]) if kind in bad else reply(day, who, action))
    return answers


def audit_plans(events):
    """Menghitung ulang setiap rencana hanya dari event, tanpa memakai state program."""
    plans, active, steps_today, chosen, closed = {}, {}, Counter(), {}, Counter()
    asleep = {}
    for e in events:
        p, who = e.payload, e.payload.get("agent_id")
        if e.kind == "decision_made":
            chosen[who, e.day] = p
        elif e.kind == "plan_set":
            assert who not in active, "dua rencana aktif"
            plans[p["plan"]["plan_id"]] = {"steps": p["plan"]["steps"], "at": 0, "after": p["plan"].get("review_after"), "asked": 0, "late": 0, "set": e.day}
            active[who] = p["plan"]["plan_id"]
        elif e.kind == "turns_opened":
            for t in p["turns"]:
                a = t["agent_id"]
                if "review_due" in t["agent_triggers"]:
                    mine = plans[active[a]]
                    mine["asked"] += 1
                    assert mine["at"] == mine["after"] and mine["asked"] == 1, "tinjauan salah waktu atau berulang"
                if not t["eligible"] and t["not_scheduled"] == "standing_plan":
                    assert a in active
        elif e.kind == "rest_started":
            asleep[who] = p["wake_day"]
        elif e.kind == "agent_woke":
            assert asleep.pop(who) == e.day
        elif e.kind == "plan_postponed":
            assert active[who] == p["plan_id"] and chosen[who, e.day]["valid"]
            plans[p["plan_id"]]["late"] += p["days"]
            assert chosen[who, e.day]["action"]["kind"] not in ("continue_plan", "set_plan", "cancel_plan")
        elif e.kind == "action_done":
            steps_today[who, e.day] += 1
            assert steps_today[who, e.day] == 1, "dua tindakan dalam satu hari"
            assert who not in asleep or p["action"]["kind"] == "rest", "bertindak saat tidur"
            if p["plan_id"]:
                mine = plans[p["plan_id"]]
                assert active[who] == p["plan_id"] and e.day > mine["set"], "langkah milik rencana yang tidak aktif"
                assert p["step"] == mine["at"] and p["action"] == mine["steps"][mine["at"]]
                mine["at"] += 1
                valid = chosen.get((who, e.day), {}).get("valid")
                assert (p["action_source"] == "continued_plan") == bool(valid), "langkah otomatis menimpa pilihan"
                if valid:
                    assert p["decision_id"] == chosen[who, e.day]["decision_id"]
        elif e.kind == "plan_closed":
            name, mine = p["plan_id"], plans[p["plan_id"]]
            assert active.pop(who) == name
            closed[name] += 1
            kind = (chosen.get((who, e.day), {}).get("action") or {}).get("kind")
            assert {"replaced": kind == "set_plan", "cancelled": kind == "cancel_plan", "plan_finished": mine["at"] == len(mine["steps"]), "plan_failed": mine["at"] >= 1}[p["reason"]]
        elif e.kind == "day_closed":
            for a, name in active.items():
                mine = plans[name]
                assert mine["at"] < len(mine["steps"])
                if mine["set"] < e.day:
                    still_to_sleep = max(0, asleep.get(a, 0) - e.day - 1)
                    assert mine["at"] + mine["late"] - still_to_sleep == e.day - mine["set"], "satu hari hilang atau dihitung dua kali"
    assert all(n == 1 for n in closed.values())
    return plans, closed


@pytest.mark.parametrize("seed", range(12))
def test_random_worlds_never_break_the_contract(seed):
    engine = make_natural(*chaos(seed, 60), days=60, seed=seed, **NEW)
    engine.run_until()
    events = engine.store.events()
    plans, closed = audit_plans(events)
    check_invariants(engine.state)
    for start in (0, 1, 23, 59):
        replay(engine.store, from_day=start)
    assert len(plans) > 60 and sum(e.kind == "plan_postponed" for e in events) > 15
    assert sum(e.kind == "action_done" and e.payload["action_source"] == "continued_plan" for e in events) >= 5
    assert natural_report(engine.store)["summary"]["everyone"]["days"] == 300
    engine.close()


def test_stopping_after_any_event_changes_nothing(tmp_path):
    answers = chaos(3, 6)
    straight = make_natural(*answers, days=6, **NEW)
    straight.run_until()
    expected = [e.model_dump(mode="json") for e in straight.store.events()]
    clock, path = FakeClock(), tmp_path / "w.sqlite"
    engine = make_natural(*answers, path=path, clock=clock, days=6, **NEW)
    stops = 0
    while engine.next_event() is not None:
        engine.close()
        engine, stops = Engine(RunStore(path, clock), clock), stops + 1
    assert stops >= 36 and [e.model_dump(mode="json") for e in engine.store.events()] == expected
    assert engine.state == straight.state
    engine.close()
    straight.close()


def test_automatic_steps_cost_nothing_and_every_choice_is_billed_once():
    engine = make_natural(*chaos(5, 30), days=30, **NEW)
    engine.run_until()
    bills = Counter(p["decision_id"] for p in happened(engine, "attempt_recorded"))
    assert bills and set(bills.values()) == {1}
    auto = {(e.payload["agent_id"], e.day) for e in engine.store.events() if e.kind == "action_done" and e.payload["action_source"] == "standing_plan"}
    asked = {(p["agent_id"], p["decision_id"]) for p in happened(engine, "decision_made")}
    quiet = [k for k in auto if (k[0], f"{k[0]}-d{k[1]:03d}") not in asked]
    assert quiet and not [k for k in quiet if f"{k[0]}-d{k[1]:03d}" in bills]
    engine.close()

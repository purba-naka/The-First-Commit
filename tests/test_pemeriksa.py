"""Kontrak natural-16: langkah rencana yang pasti gagal ditanyakan dulu, dan sisa ruang teman terlihat."""

import json
import re

import pytest

from first_commit.worlds.natural_prompt import CHECK_PROMPT, WARN_PROMPT
from natural_helpers import happened, reply
from test_bersama import almost, arrange, build
from test_dunia_luas import NO_OP, OBSERVE, being, drop, go, mix, plan, play, request, take


def says(day, action, who="a01"):
    return reply(day, who, decision={"check": "x", "action": action, "goal_changes": [], "file_changes": []})


def world(*answers, prompt=WARN_PROMPT, **config):
    return play(*answers, prompt=prompt, **config)


def asked(engine, who="a01"):
    return [p["day"] for p in happened(engine, "observation_frozen", None, who) if happened(engine, "decision_made", p["day"], who)]


def done(engine, day, who="a01"):
    found = happened(engine, "action_done", day, who)
    return found and (found[0]["action_source"], found[0]["action"]["kind"], found[0]["status"])


def test_a_step_that_cannot_work_is_asked_about_before_it_runs(monkeypatch):
    arrange(monkeypatch, {"a01": "miru"}, {"a01": {"water": 3}})
    steps = plan(take("fiber"), take("fiber"), OBSERVE)
    engine = world(says(1, steps), says(3, drop("water")), days=6)
    assert asked(engine) == [1, 3, 6] and done(engine, 2) == ("standing_plan", "take", "done")
    assert request(engine, 3)[1]["plan_check"] == {"step": 2, "action": "take", "reason": "bawaan_penuh"}
    turn = next(t for t in happened(engine, "turns_opened", 3)[0]["turns"] if t["agent_id"] == "a01")
    assert turn["protocol_triggers"] == ["step_will_fail"]
    assert done(engine, 3) == ("decision", "drop", "done") and done(engine, 4) == ("standing_plan", "take", "done")
    assert happened(engine, "plan_closed", 5, "a01")[0]["reason"] == "plan_finished"
    engine.close()


def test_the_world_before_runs_the_step_and_loses_the_plan(monkeypatch):
    arrange(monkeypatch, {"a01": "miru"}, {"a01": {"water": 4}})
    engine = world(says(1, plan(take("fiber"), OBSERVE)), prompt=CHECK_PROMPT, days=3)
    assert done(engine, 2) == ("standing_plan", "take", "failed") and "plan_check" not in request(engine, 2)[1]
    assert "plan_check" not in json.dumps([e.model_dump(mode="json") for e in engine.store.events()])
    engine.close()


@pytest.mark.parametrize("choice", ["continue", "cancel", "replace", "ignore"])
def test_the_individual_decides_what_to_do_with_it(monkeypatch, choice):
    arrange(monkeypatch, {"a01": "miru"}, {"a01": {"water": 4}})
    answer = {
        "continue": {"kind": "continue_plan", "plan_id": "a01-p001"}, "cancel": {"kind": "cancel_plan", "plan_id": "a01-p001"},
        "replace": plan(drop("water")), "ignore": NO_OP,
    }[choice]
    engine = world(says(1, plan(take("fiber"), OBSERVE)), says(2, answer), days=3)
    assert happened(engine, "decision_made", 2, "a01")[0]["valid"]
    ended = happened(engine, "plan_closed", 2, "a01")
    assert (ended and ended[0]["reason"]) == {"continue": "plan_failed", "cancel": "cancelled", "replace": "replaced", "ignore": []}[choice]
    if choice == "continue":
        assert done(engine, 2) == ("continued_plan", "take", "failed")
    if choice == "ignore":
        assert being(engine).plan.position == 0 and request(engine, 3)[1]["plan_check"]["step"] == 1
    engine.close()


def test_a_step_that_may_work_runs_without_a_question(monkeypatch):
    arrange(monkeypatch, {"a01": "miru"}, {"a01": {"fiber": 2}})
    engine = world(says(1, plan(mix("fiber", "fiber"), go("dako"), OBSERVE)), days=4)
    assert asked(engine) == [1] and all(request(engine, day)[1]["plan_check"] is None for day in (1, 2, 3, 4))
    engine.close()


def test_the_check_follows_the_world_as_it_is_that_morning(monkeypatch):
    arrange(monkeypatch, {"a01": "miru", "a02": "miru"}, {"a01": {"stone": 1}, "a02": {"stone": 1}}, placed=almost("miru", "stone"))
    engine = world(says(1, plan(OBSERVE, build("stone"))), says(1, build("stone"), "a02"), days=3)
    assert request(engine, 2)[1]["plan_check"] is None
    assert request(engine, 3)[1]["plan_check"] == {"step": 2, "action": "build", "reason": "bangunan_sudah_jadi"}
    engine.close()


def test_the_room_of_others_is_shown(monkeypatch):
    bags = {"a01": {"water": 4}, "a02": {"water": 1}, "a03": {"water": 4, "fiber": 1}}
    arrange(monkeypatch, dict.fromkeys(bags, "miru"), bags, tools=[("basket", "a03", 30)])
    engine, before = world(days=1), world(prompt=CHECK_PROMPT, days=1)
    rooms = {p["id"]: p["room_left"] for p in request(engine, 1)[1]["place"]["present"] if p["id"] in bags}
    assert rooms == {"a02": 3, "a03": 1} and {p["id"]: p["room_left"] for p in request(engine, 1, "a02")[1]["place"]["present"]}["a01"] == 0
    assert all("room_left" not in p for p in request(before, 1)[1]["place"]["present"])
    engine.close()
    before.close()


def test_only_facts_are_added_to_the_rules():
    engine, before = world(days=1), world(prompt=CHECK_PROMPT, days=1)
    system, old = request(engine, 1)[0], request(before, 1)[0]
    engine.close()
    before.close()
    new = [line for line in system.splitlines() if line not in old.splitlines()]
    assert len(new) == 2 and "sisa ruang" in new[0] and "plan_check" in new[1]
    assert not re.search(r"\b(sebaiknya|harus|usahakan|penting|jangan|perbaiki)\b", " ".join(new), re.IGNORECASE)


def test_a_busy_world_never_runs_a_standing_step_it_could_foresee():
    engine = world(generator="demo", days=40, seed=12)
    warned = {(p["agent_id"], p["day"]) for p in happened(engine, "observation_frozen") if p.get("plan_check")}
    for event in engine.store.events():
        p = event.payload
        if event.kind == "action_done" and (p["agent_id"], event.day) in warned:
            assert p["action_source"] != "standing_plan"
            assert p["action_source"] != "continued_plan" or p["status"] != "done"
    assert len(warned) > 5
    engine.close()

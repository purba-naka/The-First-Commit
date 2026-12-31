"""Kontrak natural-10: memberi, meminta, dan melihat bawaan teman. Rancangan di experiments/rancangan/paket-04-memberi-langsung.md."""

import json
import re

import pytest

from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.worlds import natural
from first_commit.worlds.natural_prompt import SHARE_PROMPT
from natural_helpers import happened, reply
from test_dunia_luas import NO_OP, OBSERVE, being, drop, go, mix, plan, play, request, result, sight, start, take

ALL = [f"a{n:02d}" for n in range(1, 11)]
APART = dict(zip(ALL, ["dako", "dako", "dako", "miru", "miru", "selo", "selo", "tavi", "neru", "neru"], strict=True))


def give(to, item):
    return {"kind": "give", "target_id": to, "item": item}


def ask(to, item):
    return {"kind": "ask", "target_id": to, "item": item}


def share(*answers, **config):
    return play(*answers, prompt=SHARE_PROMPT, **config)


def test_a_gift_arrives_the_same_day_and_both_sides_remember_it(monkeypatch):
    start(monkeypatch, APART, {"a01": {"wood": 2}, "a02": {"fiber": 1}})
    engine = share(reply(1, "a01", give("a02", "wood")), reply(2, "a02", mix("fiber", "wood")), days=3)
    assert result(engine, 1) == ("done", None) and being(engine).carrying["wood"] == 1
    assert result(engine, 2, "a02") == ("done", None) and [t.kind for t in natural.held(engine.state, "a02")] == ["raft"]
    mine, theirs = (request(engine, 2, who)[1]["what_happened_to_you"][-1] for who in ("a01", "a02"))
    told = [f for f in request(engine, 2, "a02")[1]["what_happened_to_you"] if f["action"] == "received"]
    assert mine["what"] == "1 wood ke a02" and [f["what"] for f in told] == ["1 wood dari a01"] and theirs
    engine.close()


@pytest.mark.parametrize(
    ("bag", "tools", "to", "item", "expected"),
    [
        ({"fiber": 1}, (), "a02", "wood", ("failed", "tidak_punya_barang")),
        ({"fiber": 1}, (), "a02", "emas", ("failed", "tidak_punya_barang")),
        ({"fiber": 1}, (), "a02", "raft", ("failed", "tidak_punya_barang")),
        ({"fiber": 1}, (), "a04", "fiber", ("failed", "penerima_tidak_hadir")),
        ({"fiber": 1}, (), "a03", "fiber", ("failed", "penerima_penuh")),
        ({}, ("raft",), "a02", "raft", ("done", None)),
    ],
)
def test_a_gift_fails_for_a_plain_reason_and_nothing_is_lost(monkeypatch, bag, tools, to, item, expected):
    start(monkeypatch, APART, {"a01": bag, "a02": {}, "a03": {"stone": 4}}, [(kind, "a01", 30) for kind in tools])
    engine = share(reply(1, "a01", give(to, item)), days=1)
    assert result(engine, 1) == expected
    if expected[0] != "done":
        assert {k: v for k, v in being(engine).carrying.items() if v} == bag
    else:
        assert natural.held(engine.state, "a02")[0].last_day == 30 and not natural.held(engine.state, "a01")
    engine.close()


def test_the_last_free_place_goes_to_only_one_giver(monkeypatch):
    start(monkeypatch, dict.fromkeys(ALL, "dako"), {who: {"wood": 1} for who in ALL} | {"a01": {"water": 3}})
    engine = share(*(reply(1, who, give("a01", "wood")) for who in ALL[1:]), days=1)
    found = sorted(result(engine, 1, who) for who in ALL[1:])
    assert found == [("conflict", "penerima_penuh")] * 8 + [("done", None)]
    assert being(engine).carrying["wood"] == 1 and sum(b.carrying["wood"] for b in engine.state.beings.values()) == 9
    engine.close()


def test_a_friend_who_walks_away_or_falls_asleep_cannot_receive(monkeypatch):
    start(monkeypatch, dict.fromkeys(ALL, "dako"), {who: {"wood": 1} for who in ALL})
    givers = ALL[2:]
    engine = share(
        reply(1, "a01", go("miru")), reply(1, "a02", {"kind": "rest", "days": 3}),
        *(reply(1, who, give("a01", "wood")) for who in givers[:4]), *(reply(1, who, give("a02", "wood")) for who in givers[4:]),
        reply(2, "a10", give("a02", "wood")), days=2,
    )
    assert {result(engine, 1, who) for who in givers[4:]} == {("conflict", "penerima_tidur")}
    assert {result(engine, 1, who) for who in givers[:4]} <= {("conflict", "penerima_sudah_pergi"), ("done", None)}
    assert result(engine, 2, "a10") == ("failed", "penerima_tidur")
    assert sum(b.carrying["wood"] for b in engine.state.beings.values()) == 10
    engine.close()


def test_a_request_is_seen_once_the_next_day_and_binds_nobody(monkeypatch):
    start(monkeypatch, APART, {"a01": {}, "a02": {"wood": 1}})
    engine = share(reply(1, "a01", ask("a02", "wood")), reply(2, "a02", NO_OP), days=4)
    assert result(engine, 1) == ("done", None)
    assert [request(engine, day, "a02")[1]["requests_from_others"] for day in (1, 2, 3)] == [
        [], [{"id": "minta-a01-d001", "from": "a01", "day": 1, "item": "wood"}], [],
    ]
    assert being(engine, "a02").carrying["wood"] == 1 and result(engine, 2, "a02")[0] == "done"
    engine.close()


def test_a_request_waits_while_its_reader_sleeps_or_the_provider_is_down(monkeypatch):
    start(monkeypatch, APART)
    engine = share(
        reply(1, "a02", {"kind": "rest", "days": 3}), reply(1, "a01", ask("a02", "fiber")), reply(4, "a02", outcome="unavailable", decision=NO_OP), days=6
    )
    shown = {day: [r["id"] for r in request(engine, day, "a02")[1]["requests_from_others"]] for day in (4, 5, 6)}
    assert shown == {4: ["minta-a01-d001"], 5: ["minta-a01-d001"], 6: []}
    engine.close()


def test_more_requests_than_fit_wait_their_turn(monkeypatch):
    start(monkeypatch, dict.fromkeys(ALL, "dako"))
    engine = share(*(reply(1, who, ask("a01", "water")) for who in ALL[1:]), days=4)
    counts = [len(request(engine, day)[1]["requests_from_others"]) for day in (2, 3, 4)]
    assert counts == [5, 4, 0] and len([n for n in sight(engine, 2).left_out if n.startswith("minta-")]) == 4
    engine.close()


def test_a_request_can_wake_a_plan_that_asked_for_messages(monkeypatch):
    start(monkeypatch, APART, {"a02": {"wood": 1}})
    waiting = plan(OBSERVE, OBSERVE, OBSERVE, OBSERVE, review_on=["message_received"])
    engine = share(reply(1, "a02", waiting), reply(2, "a01", ask("a02", "wood")), reply(3, "a02", give("a01", "wood")), days=4)
    turns = [t for t in happened(engine, "turns_opened", 3)[0]["turns"] if t["agent_id"] == "a02"]
    assert turns[0]["agent_triggers"] == ["message_received"] and result(engine, 3, "a02") == ("done", None)
    assert being(engine).carrying["wood"] == 1 and being(engine, "a02").plan is not None
    engine.close()


def test_giving_can_be_a_step_but_asking_cannot(monkeypatch):
    start(monkeypatch, APART, {"a01": {}, "a02": {}})
    engine = share(reply(1, "a01", plan(take("fiber"), give("a02", "fiber"))), days=4)
    assert happened(engine, "plan_closed", 3, "a01")[0]["reason"] == "plan_finished" and being(engine, "a02").carrying["fiber"] == 1
    engine.close()
    body = {"goal_changes": [], "memory_note": None}
    assert parse_decision(json.dumps({**body, "action": plan(give("a02", "fiber"))}), "natural-10")
    with pytest.raises(DecisionRefused):
        parse_decision(json.dumps({**body, "action": plan(ask("a02", "fiber"))}), "natural-10")


@pytest.mark.parametrize("action", [give("a01", "water"), ask("a01", "water"), give("a99", "water"), ask("a99", "water")])
def test_nobody_gives_to_themselves_or_to_a_stranger(action):
    engine = share(reply(1, "a01", action), days=1)
    assert happened(engine, "decision_made", 1, "a01")[0]["reason"] == "penerima_tidak_dikenal"
    engine.close()


@pytest.mark.parametrize("rules", [f"natural-{n}" for n in range(1, 10)])
@pytest.mark.parametrize("action", [give("a02", "water"), ask("a02", "water")])
def test_older_worlds_do_not_know_sharing(rules, action):
    with pytest.raises(DecisionRefused, match="union_tag_invalid"):
        parse_decision(json.dumps({"action": action, "goal_changes": [], "memory_note": None}), rules)


def test_friends_see_the_bag_as_it_was_that_morning(monkeypatch):
    start(monkeypatch, APART, {"a01": {"wood": 2}, "a02": {"clay": 1}}, [("jar", "a02", 30)])
    engine = share(reply(1, "a02", drop("clay")), days=2)
    friends = [{s["id"]: s for s in request(engine, day)[1]["place"]["present"]} for day in (1, 2)]
    assert set(friends[0]) == {"a02", "a03"}
    assert friends[0]["a02"] == {"id": "a02", "resting": False, "carrying": {"clay": 1}, "tools": ["jar"]}
    assert friends[1]["a02"]["carrying"] == {}
    engine.close()


def test_the_rules_only_state_facts_about_sharing():
    engine = share(days=1)
    system = request(engine, 1)[0]
    engine.close()
    lines = [line for line in system.splitlines() if line.startswith(("- give:", "- ask:", "- present"))]
    assert len(lines) == 3 and "boleh mengabaikannya" in system
    advice = r"(sebaiknya|bantu|membantu|tolong|menolong|baik|teman|penting|adil|membalas|harus)"
    assert not re.search(advice, " ".join(lines), re.IGNORECASE)

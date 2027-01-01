import pytest

from first_commit.chronos import Engine
from first_commit.replay import replay
from first_commit.store import RunStore
from first_commit.worlds.natural import InvariantError, check_invariants, place_beings
from first_commit.worlds.natural_types import CAPACITY, PLACES, THINGS, NaturalConfig
from helpers import FakeClock
from natural_helpers import happened, housemates, make_natural, reply

TAKE_WATER = {"kind": "take", "item": "water"}
DROP_WATER = {"kind": "drop", "item": "water"}
NO_OP = {"kind": "no_op"}


def move(direction, steps=1):
    return {"kind": "move", "direction": direction, "steps": steps}


def say(target, text="halo"):
    return {"kind": "say", "target_id": target, "text": text}


def plan(*steps, **options):
    return {"kind": "set_plan", "steps": list(steps), **options}


def play(*answers, until=None, **config):
    engine = make_natural(*answers, **{"days": 10, **config})
    engine.run_until(until)
    replay(engine.store)
    return engine


def action(engine, day, agent_id):
    return happened(engine, "action_done", day, agent_id)[0]


def seen(engine, day, agent_id):
    return happened(engine, "observation_frozen", day, agent_id)[0]


def test_opening_is_two_neutral_beings_per_place_with_full_stock():
    engine = make_natural(days=1)
    state = engine.state
    assert sorted(len(names) for names in housemates(engine).values()) == [2] * 5
    assert list(state.beings) == [f"a{i:02d}" for i in range(1, 11)]
    for index, place_id in enumerate(PLACES):
        assert state.places[place_id].stock == {thing: CAPACITY[thing][index] for thing in THINGS}
    for being in state.beings.values():
        assert being.carrying == {"water": 1, "fiber": 1}
        assert (being.goals, being.notes, being.inbox, being.plan) == ({}, {}, [], None)
    homes = [place_beings(NaturalConfig(seed=seed)) for seed in (42, 42, 43)]
    assert homes[0] == homes[1] != homes[2]
    engine.close()


def test_the_last_unit_goes_to_one_taker_and_the_loser_pays_nothing():
    engine = play(*(reply(day, who, TAKE_WATER) for day in (1, 2) for who in ("a04", "a07")), until=3)
    assert seen(engine, 2, "a04")["stock"]["water"] == seen(engine, 2, "a07")["stock"]["water"] == 1
    results = {who: action(engine, 2, who) for who in ("a04", "a07")}
    assert sorted(r["status"] for r in results.values()) == ["conflict", "done"]
    loser = next(who for who, r in results.items() if r["status"] == "conflict")
    assert (results[loser]["reason"], results[loser]["changes"]["carrying"]) == ("keduluan", {})
    assert seen(engine, 3, loser)["carrying"]["water"] == 2
    assert happened(engine, "decision_made", 2, loser)[0]["valid"]
    first = next(who for who in happened(engine, "action_order", 2)[0]["order"] if who in results)
    assert first != loser
    engine.close()


def test_conflict_draw_is_separate_from_the_turn_draw_and_changes_daily():
    engine = play(days=6)
    turns = [p["order"] for p in happened(engine, "turn_order")]
    acts = [p["order"] for p in happened(engine, "action_order")]
    assert all(sorted(a) == sorted(b) for a, b in zip(turns, acts))
    assert all(a != b for a, b in zip(turns, acts))
    assert len({tuple(order) for order in acts}) == 6
    engine.close()


def test_dropped_goods_reach_others_only_the_next_day_and_are_counted_once():
    engine = play(reply(1, "a04", TAKE_WATER), reply(1, "a07", TAKE_WATER), reply(2, "a04", DROP_WATER), until=3)
    assert happened(engine, "drop_released", 2) == []
    assert happened(engine, "drop_released", 3) == [{"place_id": "l3", "item": "water", "qty": 1}]
    assert (seen(engine, 2, "a07")["stock"]["water"], seen(engine, 3, "a07")["stock"]["water"]) == (1, 2)
    assert not any(p["place_id"] == "l3" and p["item"] == "water" for p in happened(engine, "regrown", 3))
    engine.close()


def test_a_full_place_refuses_goods_and_one_free_slot_takes_one():
    full = play(reply(1, "a04", DROP_WATER), until=1)
    assert (action(full, 1, "a04")["status"], action(full, 1, "a04")["reason"]) == ("failed", "lokasi_penuh")
    assert full.state.beings["a04"].carrying["water"] == 1
    full.close()
    takes = [reply(1, who, TAKE_WATER) for who in ("a04", "a07")]
    engine = play(*takes, *(reply(2, who, DROP_WATER) for who in ("a04", "a07")), until=2)
    assert sorted(action(engine, 2, who)["status"] for who in ("a04", "a07")) == ["conflict", "done"]
    assert engine.state.places["l3"].waiting["water"] == 1
    engine.close()


def test_hands_hold_four_units_and_an_empty_place_gives_nothing():
    engine = play(*(reply(day, "a03", TAKE_WATER) for day in (1, 2, 3)), until=3)
    assert (action(engine, 3, "a03")["status"], action(engine, 3, "a03")["reason"]) == ("failed", "bawaan_penuh")
    assert sum(engine.state.beings["a03"].carrying.values()) == 4
    engine.close()


def test_moving_wraps_around_and_only_two_steps_cost_water():
    engine = play(
        reply(1, "a03", move(1)), reply(2, "a03", move(-1, 2)), reply(3, "a03", move(1, 2)), reply(4, "a03", move(-1)), until=5
    )
    assert [seen(engine, day, "a03")["place_id"] for day in range(1, 6)] == ["l4", "l0", "l3", "l3", "l2"]
    assert [seen(engine, day, "a03")["carrying"]["water"] for day in (2, 3, 4)] == [1, 0, 0]
    assert (action(engine, 3, "a03")["status"], action(engine, 3, "a03")["reason"]) == ("failed", "butuh_satu_water")
    assert happened(engine, "day_closed", 2)[0]["flow"]["water"]["used"] == 1
    engine.close()


def test_a_mark_is_seen_for_seven_days_starting_tomorrow():
    engine = play(reply(1, "a01", {"kind": "leave_mark", "text": "jejak"}))
    days = [day for day in range(1, 11) if seen(engine, day, "a05")["marks"]]
    assert days == [2, 3, 4, 5, 6, 7, 8]
    assert seen(engine, 2, "a05")["marks"][0]["text"] == "jejak"
    assert engine.state.beings["a01"].carrying["fiber"] == 0
    assert not any(seen(engine, day, "a02")["marks"] for day in range(1, 11))
    assert engine.state.marks == {}
    engine.close()


def test_a_mark_without_fiber_leaves_nothing():
    mark = {"kind": "leave_mark", "text": "jejak"}
    engine = play(reply(1, "a01", mark), reply(2, "a01", mark), until=2)
    assert (action(engine, 2, "a01")["status"], action(engine, 2, "a01")["reason"]) == ("failed", "butuh_satu_fiber")
    assert len(happened(engine, "mark_left")) == 1
    engine.close()


def test_a_message_follows_its_reader_and_never_arrives_the_same_day():
    engine = play(reply(1, "a01", say("a05", "sampai besok")), reply(1, "a05", move(1)), until=3)
    assert [len(seen(engine, day, "a05")["messages"]) for day in (1, 2, 3)] == [0, 1, 0]
    message = seen(engine, 2, "a05")["messages"][0]
    assert (message["sender"], message["text"], message["day"]) == ("a01", "sampai besok", 1)
    assert seen(engine, 2, "a05")["place_id"] == "l1"
    engine.close()


@pytest.mark.parametrize("target", ["a02", "a01", "a99"])
def test_only_someone_present_can_be_addressed(target):
    engine = play(reply(1, "a01", say(target)), until=2)
    decision = happened(engine, "decision_made", 1, "a01")[0]
    if target == "a02":
        assert decision["valid"] and action(engine, 1, "a01")["reason"] == "penerima_tidak_hadir"
    else:
        assert (decision["outcome"], decision["reason"]) == ("invalid", "penerima_tidak_dikenal")
        assert happened(engine, "action_done", 1, "a01") == []
    assert happened(engine, "message_sent") == []
    engine.close()


def test_sleep_ends_on_the_chosen_morning_and_messages_wait():
    engine = play(reply(2, "a03", {"kind": "rest", "days": 2}), reply(2, "a10", say("a03")), until=5)
    states = [happened(engine, "agent_day", day, "a03")[0] for day in range(1, 6)]
    assert [s["day_status"] for s in states] == ["decided", "decided", "resting", "decided", "decided"]
    assert [s["eligible"] for s in states] == [True, True, False, True, True]
    assert (states[2]["prior_decision_id"], states[2]["wake_day"], states[2]["decision_id"]) == ("a03-d002", 4, None)
    assert happened(engine, "observation_frozen", 3, "a03") == []
    assert triggers(engine, 4, "a03") == (["woke"], [], None)
    assert [m["sender"] for m in seen(engine, 4, "a03")["messages"]] == ["a10"]
    sleeper = next(s for s in seen(engine, 3, "a10")["present"] if s["id"] == "a03")
    assert sleeper["resting"]
    engine.close()


def triggers(engine, day, agent_id):
    turn = next(t for t in happened(engine, "turns_opened", day)[0]["turns"] if t["agent_id"] == agent_id)
    return turn["agent_triggers"], turn["protocol_triggers"], turn["not_scheduled"]


def test_a_plan_runs_one_step_a_day_from_tomorrow_without_new_requests():
    engine = play(reply(1, "a01", plan({"kind": "observe"}, move(1), TAKE_WATER)), until=5)
    assert action(engine, 1, "a01")["action"]["kind"] == "set_plan"
    steps = [action(engine, day, "a01") for day in (2, 3, 4)]
    assert [(s["action_source"], s["step"], s["decision_id"]) for s in steps] == [
        ("standing_plan", index, "a01-d001") for index in range(3)
    ]
    assert [d["decision_id"] for d in happened(engine, "decision_made", agent_id="a01")] == ["a01-d001", "a01-d005"]
    assert triggers(engine, 3, "a01") == ([], [], "standing_plan")
    assert triggers(engine, 5, "a01") == ([], ["plan_finished"], None)
    assert happened(engine, "agent_day", 3, "a01")[0]["day_status"] == "following_plan"
    engine.close()


def test_a_failed_step_ends_the_plan_and_asks_only_tomorrow():
    engine = play(reply(1, "a01", plan(DROP_WATER, NO_OP, NO_OP)), until=4)
    assert (action(engine, 2, "a01")["status"], action(engine, 2, "a01")["reason"]) == ("failed", "lokasi_penuh")
    assert happened(engine, "decision_made", 2, "a01") == []
    assert triggers(engine, 3, "a01") == ([], ["plan_failed"], None)
    assert triggers(engine, 4, "a01") == ([], ["no_plan"], None)
    engine.close()


@pytest.mark.parametrize(
    ("options", "day", "expected"),
    [
        ({}, None, []),
        ({"review_on": ["message_received"]}, 3, ["message_received"]),
        ({"review_on": ["local_change"]}, 3, ["local_change"]),
        ({"review_after_days": 3}, 4, ["review_day"]),
    ],
)
def test_only_reviews_chosen_by_the_owner_interrupt_a_plan(options, day, expected):
    steps = [NO_OP] * 5
    engine = play(
        reply(1, "a01", plan(*steps, **options)), reply(2, "a05", say("a01")), reply(2, "a08", move(-1)), until=5
    )
    asked = [d for d in range(2, 6) if triggers(engine, d, "a01")[2] is None]
    assert asked[:1] == ([day] if day else [])
    if day:
        assert triggers(engine, day, "a01")[:2] == (expected, [])
        assert happened(engine, "plan_closed", day, "a01")[0]["reason"] == "replaced"
    engine.close()


def test_a_plan_can_be_cancelled_by_its_owner_only():
    long, stop = plan(*[NO_OP] * 5, review_after_days=1), {"kind": "cancel_plan"}
    mine = play(reply(1, "a01", long), reply(2, "a01", {**stop, "plan_id": "a01-p001"}), until=3)
    assert happened(mine, "plan_closed", 2, "a01")[0]["reason"] == "cancelled"
    assert triggers(mine, 3, "a01")[1] == ["no_plan"]
    mine.close()
    other = play(reply(1, "a01", long), reply(1, "a05", long), reply(2, "a01", {**stop, "plan_id": "a05-p001"}), until=2)
    decision = happened(other, "decision_made", 2, "a01")[0]
    assert (decision["outcome"], decision["reason"]) == ("invalid", "rencana_bukan_milik_atau_tidak_aktif")
    assert action(other, 2, "a01")["action_source"] == "standing_plan"
    assert happened(other, "plan_closed", 2, "a05")[0]["decision_id"] == "a05-d002"
    assert other.state.beings["a01"].plan.plan_id == "a01-p001"
    other.close()


def test_whoever_waited_longest_goes_first_even_after_a_restart(tmp_path):
    denied = [reply(day, "a09", outcome="budget_denied") for day in (1, 2, 3)]
    denied += [reply(3, "a02", outcome="budget_denied")]
    path = tmp_path / "world.sqlite"
    engine = make_natural(*denied, path=path, days=6)
    engine.run_until(3)
    engine.close()
    engine = Engine(RunStore(path, FakeClock()), FakeClock())
    engine.run_until(5)
    order = happened(engine, "turn_order", 4)[0]
    assert order["order"][:2] == ["a09", "a02"]
    assert (order["waited_days"]["a09"], order["waited_days"]["a02"], order["waited_days"]["a01"]) == (3, 1, 0)
    assert triggers(engine, 4, "a09")[1] == ["still_waiting"]
    assert engine.state.beings["a09"].waiting_since is None
    assert set(happened(engine, "turn_order", 5)[0]["waited_days"].values()) == {0}
    engine.close()


def test_every_being_gets_the_same_chance_over_many_draws():
    engine = play(days=60)
    places = {f"a{i:02d}": [] for i in range(1, 11)}
    for p in happened(engine, "turn_order"):
        for index, who in enumerate(p["order"]):
            places[who].append(index)
    assert all(3 < sum(found) / len(found) < 6 for found in places.values())
    engine.close()


@pytest.mark.parametrize("seed", range(1, 9))
def test_goods_are_conserved_in_busy_worlds(seed):
    engine = make_natural(seed=seed, days=30, generator="demo")
    start = {thing: sum(CAPACITY[thing]) + 10 for thing in THINGS}
    engine.run_until()
    kinds = {p["action"]["kind"] for p in happened(engine, "action_done")}
    assert len(kinds) >= 8
    for thing in THINGS:
        regrown = sum(p["qty"] for p in happened(engine, "regrown") if p["item"] == thing)
        used = sum(p["changes"]["used"].get(thing, 0) for p in happened(engine, "action_done"))
        placed = sum(p.stock[thing] + p.waiting[thing] for p in engine.state.places.values())
        held = sum(b.carrying[thing] for b in engine.state.beings.values())
        assert start[thing] + regrown - used == placed + held
    engine.close()


def test_a_missing_unit_stops_the_world():
    engine = make_natural(days=2)
    engine.run_until(1)
    engine.state.places["l0"].stock["water"] -= 1
    with pytest.raises(InvariantError, match="water"):
        check_invariants(engine.state)
    engine.close()


def test_pace_changes_nothing_but_the_wall_clock():
    clocks, worlds = [FakeClock(), FakeClock()], []
    for clock, pace in zip(clocks, (0, 600)):
        engine = make_natural(clock=clock, demo=True, days=30, seconds_per_day=pace)
        engine.run_until()
        worlds.append((engine.manifest.world_id, engine.store.events(), engine.state))
        engine.close()
    assert worlds[0] == worlds[1]
    assert clocks[0].elapsed == 0 and clocks[1].elapsed == 600 * 29


def test_pause_in_the_middle_of_a_day_changes_nothing(tmp_path):
    whole = make_natural(demo=True, days=6)
    whole.run_until()
    path = tmp_path / "world.sqlite"
    engine = make_natural(demo=True, days=6, path=path)
    engine.run_until(2)
    for _ in range(3):
        engine.next_event()
    engine.store.paused = True
    assert engine.run_until() == "paused"
    assert engine.state.queue[0].phase_name == "decide"
    engine.close()
    engine = Engine(RunStore(path, FakeClock()), FakeClock())
    engine.store.paused = False
    assert engine.run_until() == "finished"
    assert engine.store.events() == whole.store.events() and engine.state == whole.state
    engine.close()
    whole.close()


def test_step_day_and_run_until_agree():
    stepped, whole = make_natural(demo=True, days=5), make_natural(demo=True, days=5)
    while not stepped.finished:
        stepped.step_day()
    whole.run_until()
    assert stepped.store.events() == whole.store.events()
    stepped.close()
    whole.close()


def test_a_refused_note_keeps_the_count_of_goal_changes_but_changes_nothing():
    goal = {"op": "create", "text": "melihat seberang"}
    answer = reply(1, "a01", {"kind": "no_op"}, goals=[goal], note={"op": "correct", "note_id": "tidak-ada", "text": "x"})
    engine = make_natural(answer, days=1)
    engine.run_until()
    made = happened(engine, "decision_made", 1, "a01")[0]
    assert (made["valid"], made["outcome"], made["goal_changes"], made["note_change"]) == (False, "invalid", 1, False)
    assert not happened(engine, "goal_changed") and not engine.state.beings["a01"].goals
    engine.close()

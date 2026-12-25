import json

import pytest

from first_commit import netguard
from first_commit.chronos import LEDGER_NAME, Engine
from first_commit.providers.replay import MissingDecisionTrace
from first_commit.reducer import EventGap, ReducerError
from first_commit.replay import ReplayMismatch, replay
from first_commit.store import RunStore
from first_commit.worlds.natural import reduce
from helpers import FakeClock
from natural_helpers import happened, make_natural, reply


def reopened(path):
    clock = FakeClock()
    return Engine(RunStore(path, clock), clock)


@pytest.fixture(scope="module")
def whole():
    engine = make_natural(demo=True, days=30, seed=42)
    engine.run_until()
    yield engine
    engine.close()


def test_t10_twelve_and_eighteen_days_equal_thirty(whole, tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_natural(demo=True, days=30, seed=42, path=path)
    engine.run_until(12)
    engine.close()
    engine = reopened(path)
    engine.run_until()
    assert engine.store.events() == whole.store.events() and engine.state == whole.state
    assert engine.ledger.statement()["cycles"][0]["final_ae"] == whole.ledger.statement()["cycles"][0]["final_ae"]
    for day in (0, 1, 12, 29):
        found = replay(engine.store, from_day=day)
        assert (found.from_day, found.to_day, found.score) == (day, 30, None)
    engine.close()


def test_replay_opens_no_connection_and_writes_no_attempt(whole, tmp_path, monkeypatch):
    path = tmp_path / "world.sqlite"
    engine = make_natural(demo=True, days=8, path=path)
    engine.run_until()
    engine.close()
    before = {p.name: p.read_bytes() for p in tmp_path.glob("billing*")}

    def refuse():
        raise AssertionError("replay membuka jaringan")

    monkeypatch.setattr(netguard, "online", refuse)
    store = RunStore(path, FakeClock())
    replay(store)
    store.close()
    assert {p.name: p.read_bytes() for p in tmp_path.glob("billing*")} == before
    assert LEDGER_NAME in before


@pytest.mark.parametrize("stop", range(1, 13))
def test_restart_after_any_phase_changes_nothing(stop, tmp_path):
    whole = make_natural(demo=True, days=4)
    whole.run_until()
    path = tmp_path / "world.sqlite"
    engine = make_natural(demo=True, days=4, path=path)
    engine.run_until(1)
    for _ in range(stop):
        engine.next_event()
    engine.close()
    engine = reopened(path)
    engine.run_until()
    assert engine.store.events() == whole.store.events() and engine.state == whole.state
    engine.close()
    whole.close()


@pytest.mark.parametrize("phase", ["open", "observe", "turns", "decide", "act", "close"])
def test_crash_before_a_commit_repeats_the_phase_without_paying_twice(phase, tmp_path, monkeypatch):
    whole = make_natural(demo=True, days=4)
    whole.run_until()
    path = tmp_path / "world.sqlite"
    engine = make_natural(demo=True, days=4, path=path)
    engine.run_until(1)
    append = type(engine.store).append

    def crash(store, events, checkpoint=None):
        if events[-1].phase == phase:
            raise KeyboardInterrupt
        return append(store, events, checkpoint)

    monkeypatch.setattr(type(engine.store), "append", crash)
    with pytest.raises(KeyboardInterrupt):
        engine.run_until()
    engine.close()
    monkeypatch.undo()
    engine = reopened(path)
    engine.run_until()
    assert engine.store.events() == whole.store.events()
    attempts = [a["decision_id"] for a in engine.ledger.statement()["attempts"]]
    assert len(attempts) == len(set(attempts)) == len(whole.ledger.statement()["attempts"])
    engine.close()
    whole.close()


def test_a_decision_opened_but_never_answered_is_not_asked_again(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_natural(days=3, path=path)
    engine.run_until(1)
    engine.store.journal_open("a04-d002", "fixture")
    engine.run_until()
    lost = happened(engine, "decision_made", 2, "a04")[0]
    assert (lost["outcome"], lost["action"]) == ("unknown", None)
    assert not any(a["decision_id"] == "a04-d002" for a in engine.ledger.statement()["attempts"])
    replay(engine.store)
    engine.close()


def test_events_already_applied_have_no_second_effect(whole):
    events = whole.store.events()
    opening = whole.store.opening()
    once = reduce(opening, events)
    assert once == whole.state
    assert reduce(once, events[-50:]) == once
    with pytest.raises(EventGap):
        reduce(opening, events[1:])


def damage(kind, change, day=5):
    engine = make_natural(
        reply(4, "a01", {"kind": "observe"}, [{"op": "create", "text": "asal"}]), demo=False, generator="demo", days=8
    )
    engine.run_until()
    event = next(e for e in engine.store.events() if e.kind == kind and e.day >= day)
    broken = event.model_copy(update={"payload": change(json.loads(json.dumps(event.payload)))})
    engine.store._db.execute("UPDATE events SET body = ? WHERE seq = ?", (broken.model_dump_json(), event.seq))
    return engine, event


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("action_done", lambda p: {**p, "reason": "diubah"}),
        ("turn_order", lambda p: {**p, "order": p["order"][::-1]}),
        ("decision_made", lambda p: {**p, "cost_ae": p["cost_ae"] + 1}),
        ("agent_day", lambda p: {**p, "day_status": "idle"}),
        ("observation_frozen", lambda p: {**p, "energy_ae": p["energy_ae"] + 1}),
    ],
)
def test_one_damaged_event_is_named(kind, change):
    engine, event = damage(kind, change)
    with pytest.raises((ReplayMismatch, ReducerError), match=event.event_id):
        replay(engine.store)
    engine.close()


def test_a_missing_decision_stops_at_the_first_gap():
    engine = make_natural(days=4)
    engine.run_until()
    order = [p["decision_id"] for p in happened(engine, "decision_made", 3)]
    for decision_id in (order[6], order[2]):
        engine.store._db.execute("DELETE FROM journal WHERE decision_id = ?", (decision_id,))
    with pytest.raises(MissingDecisionTrace) as stop:
        replay(engine.store)
    assert stop.value.decision_id == order[2]
    assert replay(engine.store, from_day=3).from_day == 3
    engine.close()


def test_a_removed_event_is_found():
    engine = make_natural(days=4)
    engine.run_until()
    victim = engine.store.events()[60]
    engine.store._db.execute("DELETE FROM events WHERE seq = ?", (victim.seq,))
    with pytest.raises(EventGap):
        replay(engine.store)
    engine.close()


def test_a_goal_revision_survives_replay():
    engine = make_natural(
        reply(1, "a01", {"kind": "no_op"}, [{"op": "create", "text": "satu"}]),
        reply(2, "a01", {"kind": "no_op"}, [{"op": "revise", "goal_id": "a01-g001", "revision": 1, "text": "dua"}]),
        days=4,
    )
    engine.run_until()
    for day in (0, 1, 2):
        replay(engine.store, from_day=day)
    rebuilt = reduce(engine.store.opening(), engine.store.events())
    assert [v.text for v in rebuilt.beings["a01"].goals["a01-g001"].versions] == ["satu", "dua"]
    engine.close()


def test_denied_budget_is_replayed_from_the_record_not_from_todays_ledger(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_natural(days=20, energy_ae=20_000, path=path)
    engine.run_until()
    denied = [p for p in happened(engine, "decision_made") if p["outcome"] == "budget_denied"]
    assert denied and all(p["reason"] for p in denied)
    engine.close()
    for file in tmp_path.glob("billing*"):
        file.unlink()
    store = RunStore(path, FakeClock())
    replay(store)
    store.close()
    assert not list(tmp_path.glob("billing*"))

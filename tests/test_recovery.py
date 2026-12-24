import subprocess
import sys
from pathlib import Path

import pytest

from first_commit.models import FixtureResponse
from first_commit.providers.replay import MissingDecisionTrace
from first_commit.reducer import EventGap
from first_commit.replay import replay
from first_commit.store import EventConflict, RunStore
from helpers import make_engine, reopen

REFUSED = FixtureResponse(day=1, agent_id="h01", outcome="refused", decision={"rahasia": "potongan"})


class Crash(Exception):
    pass


def crash_on(store, phase):
    original = store.append

    def append(events, checkpoint=None):
        if events[0].phase != phase:
            return original(events, checkpoint)

        def fail():
            raise Crash

        store._commit = fail
        return original(events, checkpoint)

    store.append = append


def test_t00_3_crash_inside_transaction_leaves_no_partial_effect(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_engine(path)
    engine.run_until(4)
    crash_on(engine.store, "decision")
    with pytest.raises(Crash):
        engine.run_until(5)
    engine.store.close()

    resumed = reopen(path)
    assert resumed.state.day == 5
    assert resumed.state.queue[0].phase_name == "decision"
    assert not [e for e in resumed.store.events() if e.day == 5 and e.phase == "decision"]
    resumed.run_until()
    whole = make_engine()
    whole.run_until()
    assert resumed.store.events() == whole.store.events()
    assert resumed.state == whole.state


def test_t00_3_killed_process_resumes_identically(tmp_path):
    path = tmp_path / "world.sqlite"
    script = (
        "import os, sys\n"
        "from helpers import make_engine\n"
        "engine = make_engine(sys.argv[1])\n"
        "calls = 0\n"
        "original = engine.store._commit\n"
        "def commit():\n"
        "    global calls\n"
        "    calls += 1\n"
        "    if calls == 60:\n"
        "        os._exit(9)\n"
        "    original()\n"
        "engine.store._commit = commit\n"
        "engine.run_until()\n"
    )
    done = subprocess.run([sys.executable, "-c", script, str(path)], cwd=Path(__file__).parent)
    assert done.returncode == 9
    resumed = reopen(path)
    assert 0 < resumed.state.day < 30
    resumed.run_until()
    whole = make_engine()
    whole.run_until()
    assert resumed.store.events() == whole.store.events()


def test_t00_3_duplicate_event_applies_once_and_conflict_is_rejected():
    engine = make_engine()
    engine.run_until(2)
    events = engine.store.events()
    engine.store.append([events[3]])
    assert engine.store.events() == events
    forged = events[3].model_copy(update={"payload": {"palsu": 1}})
    with pytest.raises(EventConflict, match=events[3].event_id):
        engine.store.append([forged])


def test_t00_3_replay_names_missing_trace_and_missing_event():
    engine = make_engine(fixtures=[REFUSED])
    engine.run_until()
    engine.store._db.execute("DELETE FROM journal WHERE decision_id = 'h01-k0001'")
    with pytest.raises(MissingDecisionTrace, match="h01-k0001"):
        replay(engine.store)
    engine.store._db.execute("DELETE FROM events WHERE seq = 40")
    with pytest.raises(EventGap, match="40"):
        replay(engine.store)


def test_replay_can_start_from_any_checkpoint():
    engine = make_engine()
    engine.run_until()
    result = replay(engine.store, from_day=10)
    assert (result.from_day, result.to_day) == (10, 30)
    assert all(e.day > 10 for e in engine.store.events(after=engine.store.checkpoint(10).log_seq))


def test_t00_4_refusal_stays_closed_across_restart_and_replay(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_engine(path, fixtures=[REFUSED])
    calls = []
    provider = engine.cortex.provider
    original = provider.decide
    provider.decide = lambda decision_id, obs: calls.append(decision_id) or original(decision_id, obs)
    crash_on(engine.store, "decision")
    with pytest.raises(Crash):
        engine.run_until(1)
    engine.store.close()
    assert calls == ["h01-k0001"]

    resumed = reopen(path)
    resumed.cortex.provider.decide = lambda *_: pytest.fail("permintaan tertutup dikirim ulang")
    resumed.run_until()
    made = next(e for e in resumed.store.events() if e.payload.get("decision_id") == "h01-k0001")
    assert made.payload["outcome"] == "refused"
    assert made.payload["applied_action"] == "fallback"
    assert resumed.state.closed == {"h01-k0001": "refused"}

    whole = make_engine(fixtures=[REFUSED], seconds_per_day=600.0)
    whole.run_until()
    assert whole.store.events() == resumed.store.events()
    replay(resumed.store)


def test_interrupted_request_becomes_unknown_without_resend(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_engine(path, fixtures=[REFUSED])

    def die(decision_id, obs):
        raise Crash

    engine.cortex.provider.decide = die
    with pytest.raises(Crash):
        engine.run_until(1)
    engine.store.close()

    resumed = reopen(path)
    resumed.cortex.provider.decide = lambda *_: pytest.fail("permintaan tertunda dikirim ulang")
    resumed.run_until()
    assert resumed.state.closed == {"h01-k0001": "unknown"}
    replay(resumed.store)


def test_blocked_text_is_never_stored(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_engine(path, fixtures=[REFUSED])
    engine.run_until()
    rows = engine.store._db.execute("SELECT result FROM journal").fetchall()
    assert rows and all("rahasia" not in row[0] for row in rows)
    assert all("rahasia" not in e.model_dump_json() for e in engine.store.events())
    assert isinstance(engine.store, RunStore)

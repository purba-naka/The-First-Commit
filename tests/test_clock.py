import socket

import pytest

from first_commit.netguard import NetworkBlocked, offline
from first_commit.replay import replay
from helpers import FakeClock, make_engine, reopen


def test_t00_1_restart_matches_uninterrupted_run(tmp_path):
    whole = make_engine()
    assert whole.run_until() == "finished"

    first = make_engine(tmp_path / "world.sqlite")
    assert first.run_until(12) == "reached"
    first.store.close()
    second = reopen(tmp_path / "world.sqlite")
    assert second.state.day == 12
    assert second.run_until() == "finished"

    assert second.state == whole.state
    assert second.store.events() == whole.store.events()
    ids = [e.event_id for e in whole.store.events()]
    assert len(ids) == len(set(ids))


def test_t00_2_pacing_does_not_change_events():
    slow_clock = FakeClock()
    slow = make_engine(clock=slow_clock, seconds_per_day=600.0)
    fast = make_engine()
    slow.run_until()
    fast.run_until()
    assert slow.store.events() == fast.store.events()
    assert slow_clock.elapsed == pytest.approx(600 * 29)


def test_t00_2_pause_freezes_world_age(tmp_path):
    clock = FakeClock()
    engine = make_engine(tmp_path / "world.sqlite", clock=clock, seconds_per_day=600.0)

    def pause_during_day_five(c):
        if c.elapsed >= 4 * 600 + 10:
            engine.store.paused = True

    clock.on_sleep = pause_during_day_five
    assert engine.run_until() == "paused"
    frozen = engine.state.model_copy(deep=True)
    assert frozen.day == 5
    clock.on_sleep = None
    clock.elapsed += 100_000
    assert engine.run_until() == "paused"
    assert engine.state == frozen
    assert engine.store.events()[-1].seq == frozen.log_seq

    engine.store.paused = False
    engine.run_until()
    whole = make_engine()
    whole.run_until()
    assert engine.store.events() == whole.store.events()


def test_step_controls_advance_in_order():
    engine = make_engine()
    assert engine.next_event().phase_name == "supply"
    assert engine.next_event().phase_name == "production"
    assert engine.step_day() == 1
    assert engine.step_day() == 2
    engine.run_until()
    assert engine.next_event() is None
    assert engine.step_day() == 30


def test_offline_mode_blocks_network():
    with offline(), pytest.raises(NetworkBlocked):
        socket.create_connection(("127.0.0.1", 9), timeout=0.1)
    with offline(), pytest.raises(NetworkBlocked):
        socket.getaddrinfo("example.com", 443)


def test_replay_reproduces_every_event():
    engine = make_engine()
    engine.run_until()
    result = replay(engine.store)
    assert result.events == engine.state.log_seq
    assert result.to_day == 30

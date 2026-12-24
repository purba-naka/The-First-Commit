import pytest

from first_commit.models import PHASES, Event, RunConfig, WorldState
from first_commit.reducer import EventGap, ReducerError, initial_state, reduce
from first_commit.rng import SplitMix64
from first_commit.scenario import build_manifest, load_scenario


@pytest.fixture
def state():
    manifest = build_manifest(load_scenario("pasar_fajar"), RunConfig(), "2026-01-01T00:00:00Z")
    return initial_state(manifest)


def event(state, seq, kind, payload):
    return Event(
        event_id=f"e{seq}", world_id=state.world_id, seq=seq, day=1, phase="supply", kind=kind, payload=payload
    )


def opened(state, seq=1):
    return event(state, seq, "day_opened", {"market_seed": "0a", "rng": {"market": "0b"}})


def test_initial_queue_follows_phase_order(state):
    assert [q.phase_name for q in state.queue] == list(PHASES)
    assert sum(a.credits for a in state.agents.values()) == 1000


def test_reduce_is_pure_and_ignores_duplicates(state):
    before = state.model_dump_json()
    e = opened(state)
    once = reduce(state, [e])
    twice = reduce(once, [e, e])
    assert state.model_dump_json() == before
    assert once.day == 1
    assert twice == once


def test_gap_and_foreign_world_are_rejected(state):
    with pytest.raises(EventGap, match="urutan 1"):
        reduce(state, [opened(state, seq=2)])
    foreign = opened(state).model_copy(update={"world_id": "lain"})
    with pytest.raises(ReducerError, match="lain"):
        reduce(state, [foreign])


def test_item_done_must_match_queue_head(state):
    with pytest.raises(ReducerError, match="kepala antrean"):
        reduce(state, [event(state, 1, "item_done", {"item_id": "d0001-trade-00"})])


def test_state_survives_json_round_trip(state):
    assert WorldState.model_validate_json(state.model_dump_json()) == state


def test_rng_resumes_from_saved_state():
    a = SplitMix64.from_seed(42, "market")
    a.next()
    b = SplitMix64.from_hex(a.hex)
    assert [a.next() for _ in range(5)] == [b.next() for _ in range(5)]
    assert SplitMix64.from_seed(42, "market").next() != SplitMix64.from_seed(42, "agent").next()


def test_world_id_ignores_pacing():
    scenario = load_scenario("pasar_fajar")
    fast = build_manifest(scenario, RunConfig(), "x")
    slow = build_manifest(scenario, RunConfig(seconds_per_day=600.0), "y")
    other = build_manifest(scenario, RunConfig(seed=43), "x")
    assert fast.world_id == slow.world_id != other.world_id

from collections import Counter

import pytest

from first_commit.reducer import ReducerError
from first_commit.models import Event
from first_commit.psyche import text_violations
from first_commit.replay import replay
from first_commit.worlds.natural import DECAY_PAIRS, DayContext, apply_in_place, day_schedule, decay_pick, initial_state
from first_commit.worlds.natural_prompt import BOTH_PROMPT, DECAY_PROMPT, GUIDED_PROMPT, NATURAL_PROMPT, SAVINGS_PROMPT
from natural_helpers import happened, make_natural, natural_manifest, reply

DECAYING = {"prompt": DECAY_PROMPT, "refill": "tabungan", "energy_ae": 6_000_000}


def opened(manifest, state, day):
    ctx = DayContext(state, manifest, day_schedule(day)[0], None)
    from first_commit.worlds.natural import PHASES

    PHASES["open"](ctx)
    return ctx


def test_the_draw_covers_every_place_and_thing_evenly_and_never_changes():
    picks = Counter(decay_pick(46, day) for day in range(1, 1001))
    assert set(picks) == set(DECAY_PAIRS) and all(60 <= n <= 140 for n in picks.values())
    assert [decay_pick(46, day) for day in range(1, 6)] == [decay_pick(46, day) for day in range(1, 6)]
    assert [decay_pick(46, d) for d in range(1, 20)] != [decay_pick(47, d) for d in range(1, 20)]


def test_one_old_unit_goes_after_regrowth_and_before_anyone_looks():
    engine = make_natural(days=40, **DECAYING)
    engine.run_until()
    decays = [(e.day, e.payload) for e in engine.store.events() if e.kind == "decayed"]
    assert [day for day, _ in decays] == list(range(1, 41))
    assert all(p["qty"] == 1 and p["kept"] >= 1 for _, p in decays)
    kinds = [e.kind for e in engine.store.events() if e.day == 5 and e.phase == "open"]
    assert kinds.index("decayed") > max(i for i, k in enumerate(kinds) if k in ("regrown", "drop_released", "day_opened"))
    watched = []
    for day, payload in decays:
        capacity = engine.state.places[payload["place_id"]].capacity[payload["item"]]
        seen = [o for o in happened(engine, "observation_frozen", day) if o["place_id"] == payload["place_id"]]
        watched += [o["stock"][payload["item"]] == capacity - 1 for o in seen]
    assert len(watched) >= 10 and all(watched)
    flows = [e.payload["flow"] for e in engine.store.events() if e.kind == "day_closed"]
    assert all(sum(f[t]["decayed"] for t in f) == 1 for f in flows)
    for start in (0, 10, 39):
        assert replay(engine.store, from_day=start).to_day == 40
    engine.close()


def test_fresh_drops_regrowth_and_carried_goods_are_protected():
    manifest = natural_manifest(**DECAYING)
    day = 3
    place_id, thing = decay_pick(manifest.config.seed, day)
    state = initial_state(manifest)
    state.places[place_id].stock[thing] = 0
    state.places[place_id].waiting[thing] = 1
    carried = {a: dict(b.carrying) for a, b in state.beings.items()}
    ctx = opened(manifest, state, day)
    decayed = [e.payload for e in ctx.events if e.kind == "decayed"]
    assert decayed == [{"place_id": place_id, "item": thing, "qty": 0, "kept": 0}]
    assert ctx.state.places[place_id].stock[thing] == 2
    assert {a: dict(b.carrying) for a, b in ctx.state.beings.items()} == carried


def test_an_old_unit_in_a_full_place_leaves_room_that_morning():
    manifest = natural_manifest(**DECAYING)
    day = 3
    place_id, thing = decay_pick(manifest.config.seed, day)
    state = initial_state(manifest)
    full = state.places[place_id].capacity[thing]
    ctx = opened(manifest, state, day)
    assert [e.payload for e in ctx.events if e.kind == "decayed"] == [
        {"place_id": place_id, "item": thing, "qty": 1, "kept": full}
    ]
    assert ctx.state.places[place_id].stock[thing] == full - 1


@pytest.mark.parametrize("prompt", [None, SAVINGS_PROMPT, GUIDED_PROMPT])
def test_worlds_without_decay_keep_their_events_and_flow(prompt):
    options = {} if prompt is None else {"prompt": prompt, "refill": "tabungan"}
    engine = make_natural(days=5, **options)
    engine.run_until()
    assert happened(engine, "decayed") == []
    flows = [e.payload["flow"] for e in engine.store.events() if e.kind == "day_closed"]
    assert all(set(f[t]) == {"start", "regrown", "used"} for f in flows for t in f)
    engine.close()


def test_a_decay_that_takes_more_than_was_kept_is_refused():
    manifest = natural_manifest(**DECAYING)
    state = initial_state(manifest)
    ctx = opened(manifest, state, 1)
    wrong = Event(
        event_id="palsu", world_id=state.world_id, seq=ctx.state.log_seq + 1, day=1, phase="open", kind="decayed",
        cause_id=None, payload={"place_id": "l0", "item": "water", "qty": 1, "kept": 0},
    )
    with pytest.raises(ReducerError, match="pelapukan"):
        apply_in_place(ctx.state.model_copy(deep=True), wrong)


def test_too_long_texts_are_measured_without_keeping_the_words():
    words = "k" * 300
    say = {"kind": "say", "target_id": "a02", "text": words}
    engine = make_natural(
        reply(1, "a01", say, note={"op": "write", "text": "n" * 330}), days=1, prompt=BOTH_PROMPT, refill="tabungan", energy_ae=6_000_000
    )
    engine.run_until()
    (made,) = happened(engine, "decision_made", 1, "a01")
    assert made["outcome"] == "invalid" and made["too_long"] == [
        {"field": "action.text", "length": 300, "limit": 240},
        {"field": "memory_note.text", "length": 330, "limit": 320},
    ]
    assert words not in str(made)
    others = [p for p in happened(engine, "decision_made", 1) if p["agent_id"] != "a01"]
    assert all(p["too_long"] == [] for p in others)
    engine.close()
    old = make_natural(reply(1, "a01", say), days=1, prompt=NATURAL_PROMPT)
    old.run_until()
    assert "too_long" not in happened(old, "decision_made", 1, "a01")[0]
    old.close()


def test_violations_cover_marks_inside_plans_and_goals():
    body = {
        "action": {"kind": "set_plan", "steps": [{"kind": "observe"}, {"kind": "leave_mark", "text": "m" * 161}]},
        "goal_changes": [{"op": "create", "text": "g" * 321}],
        "memory_note": None,
    }
    assert text_violations(body, "natural-5") == [
        {"field": "action.steps[1].text", "length": 161, "limit": 160},
        {"field": "goal_changes[0].text", "length": 321, "limit": 320},
    ]
    assert text_violations("bukan json", "natural-5") == []

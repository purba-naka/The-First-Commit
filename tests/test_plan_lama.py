"""Perilaku natural-1 sampai natural-5 yang tidak boleh berubah saat aturan rencana baru ditambahkan."""

import hashlib
import json

import pytest

from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.replay import replay
from first_commit.worlds.natural_prompt import BOTH_PROMPT, RULES_OF_PROMPT, build_natural_messages
from first_commit.worlds.natural_types import NaturalObservation
from natural_helpers import happened, make_natural, reply

NO_OP, OBSERVE = {"kind": "no_op"}, {"kind": "observe"}
OLD_PROMPTS = tuple(f"alam-id-{n}" for n in range(1, 9))
SAVINGS = {"prompt": BOTH_PROMPT, "refill": "tabungan", "energy_ae": 6_000_000}
SEALS = {
    "alam-id-1": "d22db61c5a17098b7ba4eea9",
    "alam-id-2": "652f8b6ef11a3f2b7ad7ab6b",
    "alam-id-3": "946bfb18b878a5094dd8e14c",
    "alam-id-4": "273f16f42d8799770b295572",
    "alam-id-5": "0461737de3855dcd02e8bb78",
    "alam-id-6": "d938e8bdeea915f49cd93cc8",
    "alam-id-7": "7b237baf4c9b9a17d602ac0c",
    "alam-id-8": "f4b6df968048ddff61c7f422",
}
EVENTS = {"biasa": "92c51aabe72f205272981013", "tabungan": "4ef90b1fb9bb9398761ff811"}


def plan(*steps, **options):
    return {"kind": "set_plan", "steps": list(steps), **options}


def busy_world(**config):
    engine = make_natural(
        reply(1, "a01", plan(OBSERVE, OBSERVE, NO_OP, review_after_days=3, review_on=["message_received", "local_change"])),
        reply(1, "a05", plan(OBSERVE, OBSERVE, review_after_days=2)),
        demo=False, generator="demo", days=20, **config,
    )
    engine.run_until()
    return engine


def seal(body):
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode()).hexdigest()[:24]


def shown():
    engine = busy_world(**SAVINGS)
    found = [NaturalObservation.model_validate_json(json.dumps(p)) for p in happened(engine, "observation_frozen")]
    engine.close()
    return found


def test_every_old_prompt_is_byte_for_byte_the_same():
    views = shown()
    assert any(v.plan for v in views)
    found = {v: seal([build_natural_messages(o, order, v, 47) for o in views for order in ("undi", "baku", "terbalik")]) for v in OLD_PROMPTS}
    assert found == SEALS


@pytest.mark.parametrize(("name", "config"), [("biasa", {}), ("tabungan", SAVINGS)])
def test_every_old_event_keeps_its_shape(name, config):
    engine = busy_world(**config)
    assert seal([e.model_dump(mode="json") for e in engine.store.events()]) == EVENTS[name]
    replay(engine.store)
    engine.close()


@pytest.mark.parametrize("config", [{}, SAVINGS])
def test_an_old_decision_still_ends_the_plan_and_an_equal_review_still_cuts_the_last_step(config):
    engine = make_natural(reply(1, "a01", plan(OBSERVE, OBSERVE, OBSERVE, review_after_days=3)), days=5, **config)
    engine.run_until()
    assert happened(engine, "plan_closed", 4, "a01")[0]["reason"] == "replaced"
    assert [happened(engine, "action_done", d, "a01")[0]["action_source"] for d in (2, 3, 4)] == ["standing_plan", "standing_plan", "decision"]
    engine.close()


@pytest.mark.parametrize("rules", sorted(set(RULES_OF_PROMPT[p] for p in OLD_PROMPTS)))
@pytest.mark.parametrize(
    ("note", "reason"),
    [(None, "union_tag_invalid"), ({"op": "write", "text": "x" * 400}, "string_too_long,union_tag_invalid")],
)
def test_old_worlds_refuse_the_new_action_for_the_old_reason(rules, note, reason):
    body = {"action": {"kind": "continue_plan", "plan_id": "a01-p001"}, "goal_changes": [], "memory_note": note}
    with pytest.raises(DecisionRefused) as refused:
        parse_decision(json.dumps(body), rules)
    assert str(refused.value) == reason

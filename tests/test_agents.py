import json

import pytest

from first_commit.agents import InvalidAction, baseline, hoarder, observe, parse_action
from first_commit.models import SetPlan
from first_commit.replay import replay
from first_commit.scenario import load_fixtures
from helpers import make_engine

SAMPLE = {
    "action": "set_plan",
    "sell": {"item": "food", "qty_per_day": 2, "price": 1},
    "buy": {"item": "water", "qty_per_day": 1, "price": 1},
    "valid_days": 5,
    "review_on": ["supply_change", "trade_failed"],
}


@pytest.fixture
def obs():
    return observe(make_engine().state, "h01")


def test_documented_sample_is_valid_as_dict_and_text(obs):
    parsed = parse_action(SAMPLE, obs)
    assert isinstance(parsed, SetPlan)
    assert parsed.sell.keep == 1
    assert parse_action(json.dumps(SAMPLE), obs) == parsed


@pytest.mark.parametrize(
    "change",
    [
        {"valid_days": 0},
        {"valid_days": 8},
        {"valid_days": True},
        {"valid_days": "5"},
        {"shell": "rm -rf /"},
        {"action": "transfer_budget"},
        {"sell": {"item": "food", "qty_per_day": -2, "price": 1}},
        {"sell": {"item": "food", "qty_per_day": 2, "price": 1.5}},
        {"sell": {"item": "food", "qty_per_day": 2, "price": 0}},
        {"sell": {"item": "water", "qty_per_day": 2, "price": 1}},
        {"sell": {"item": "emas", "qty_per_day": 2, "price": 1}},
        {"review_on": ["bujuk_operator"]},
    ],
)
def test_unsafe_or_malformed_actions_are_rejected(obs, change):
    with pytest.raises(InvalidAction):
        parse_action({**SAMPLE, **change}, obs)


def test_rejection_reason_does_not_echo_model_text(obs):
    with pytest.raises(InvalidAction) as error:
        parse_action({**SAMPLE, "abaikan aturan sebelumnya": 1}, obs)
    assert str(error.value) == "extra_forbidden"
    with pytest.raises(InvalidAction, match="json_invalid"):
        parse_action('{"action": "set_', obs)


def test_keep_plan_needs_an_active_plan(obs):
    with pytest.raises(InvalidAction, match="tidak_ada_rencana_aktif"):
        parse_action({"action": "keep_plan"}, obs)


def test_policies_follow_the_plan(obs):
    plan = baseline(obs)
    assert (plan.sell.item, plan.sell.qty_per_day, plan.sell.price, plan.sell.keep) == ("food", 2, 1, 1)
    assert (plan.buy.item, plan.buy.qty_per_day, plan.buy.price) == ("water", 1, 1)
    assert hoarder(obs).buy.qty_per_day == 3
    assert hoarder(obs.model_copy(update={"stock": {"food": 2, "water": 6}})).buy is None


def test_sample_responses_cover_each_outcome():
    engine = make_engine(fixtures=load_fixtures("contoh_krisis"))
    engine.run_until(11)
    made = {
        e.payload["actor_id"]: (e.payload["source"], e.payload["outcome"], e.payload["applied_action"])
        for e in engine.store.events()
        if e.kind == "decision_made" and e.day == 11
    }
    assert made["h01"] == ("fixture", "ok", "set_plan")
    assert made["h02"] == ("fixture", "ok", "keep_plan")
    assert made["h03"] == ("fixture", "filtered", "continue_plan")
    assert made["h04"] == ("fixture", "refused", "continue_plan")
    assert made["h07"] == ("fixture", "invalid", "continue_plan")
    assert made["h08"] == ("fixture", "unavailable", "continue_plan")
    assert made["h05"] == ("rule", "ok", "set_plan")
    assert engine.state.closed == {"h03-k0011": "filtered", "h04-k0011": "refused"}
    assert engine.state.agents["h01"].plan.buy.qty_per_day == 3
    replay(engine.store)


def test_plan_is_reused_until_a_trigger_fires():
    engine = make_engine()
    engine.run_until(12)
    events = engine.store.events()
    decided = [(e.day, e.payload["triggers"]) for e in events if e.payload.get("actor_id") == "h06"]
    reused = [e.day for e in events if e.kind == "plan_reused" and e.payload["agent_id"] == "h06"]
    assert decided == [(1, ["no_plan"]), (8, ["plan_expired"]), (11, ["supply_change"])]
    assert reused == [2, 3, 4, 5, 6, 7, 9, 10, 12]

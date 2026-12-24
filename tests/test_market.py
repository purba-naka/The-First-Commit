import random

import pytest

from first_commit.market import Order, match
from first_commit.models import FixtureResponse, SupplyWindow
from first_commit.reducer import ReducerError, reduce
from first_commit.scenario import load_scenario
from helpers import make_engine

SEEDS = range(42, 47)
SEED_HEX = "00000000000000ff"


def of_kind(engine, kind, **match):
    return [
        e for e in engine.store.events() if e.kind == kind and all(e.payload.get(k) == v for k, v in match.items())
    ]


def production_total(engine, item, day):
    return sum(e.payload["qty"] for e in of_kind(engine, "produced", item=item) if e.day == day)


def test_t01_1_water_production_follows_the_crisis():
    engine = make_engine()
    engine.run_until()
    assert [production_total(engine, "water", d) for d in (10, 11, 15, 16)] == [15, 5, 5, 15]
    assert all(production_total(engine, "food", d) == 15 for d in range(1, 31))


def test_t01_1_tight_scenario_extends_the_crisis():
    engine = make_engine(scenario="pasar_fajar_ketat")
    engine.run_until()
    assert [production_total(engine, "water", d) for d in (10, 11, 20, 21)] == [15, 5, 5, 15]
    assert max(max(a.stock.values()) for a in engine.state.agents.values()) <= 5


def test_observations_do_not_leak_the_future():
    scenario = load_scenario("pasar_fajar")
    late = scenario.model_copy(
        update={"supply_windows": [SupplyWindow(item="water", from_day=20, to_day=25, per_producer=0)]}
    )
    seen = []
    for variant in (scenario, late):
        engine = make_engine(scenario=variant)
        engine.run_until(11)
        seen.append([e.payload for e in of_kind(engine, "observation_frozen")])
    before = [[o for o in run if o["day"] <= 10] for run in seen]
    assert before[0] == before[1]
    day_11 = [o for o in seen[0] if o["day"] == 11]
    assert all(
        o["announcements"] == [{"kind": "supply_change", "item": "water", "per_producer": 1, "previous": 3}]
        for o in day_11
    )


@pytest.mark.parametrize("name", ["pasar_fajar", "pasar_fajar_ketat"])
def test_scenarios_match_the_agreed_setup(name):
    scenario = load_scenario(name)
    assert [h.produces for h in scenario.households].count("food") == 5
    assert [h.produces for h in scenario.households].count("water") == 5
    assert scenario.initial_stock == {"food": 2, "water": 2}
    assert scenario.initial_credits * len(scenario.households) == 1000


def sell(agent, qty, price, item="water"):
    return Order(agent, "sell", item, qty, qty, price)


def buy(agent, qty, price, item="water"):
    return Order(agent, "buy", item, qty, qty, price)


def rows(trades):
    return [(t.seller, t.buyer, t.qty, t.price) for t in trades]


def test_t01_3_manual_match_uses_cheapest_seller_and_highest_bidder():
    orders = [sell("s1", 2, 3), sell("s2", 1, 1), buy("b1", 2, 3), buy("b2", 2, 4), buy("b3", 1, 2)]
    trades = match(orders, {"s1": 0, "s2": 0, "b1": 100, "b2": 100, "b3": 100}, SEED_HEX, 1)
    assert rows(trades) == [("s2", "b2", 1, 1), ("s1", "b2", 1, 3), ("s1", "b1", 1, 3)]
    reasons = {o.agent_id: (o.filled, o.reason) for o in orders}
    assert reasons == {
        "s1": (2, None),
        "s2": (1, None),
        "b1": (1, "no_offer"),
        "b2": (2, None),
        "b3": (0, "no_offer"),
    }


def test_unfilled_orders_explain_themselves():
    orders = [sell("s1", 5, 3), buy("b1", 1, 2), buy("b2", 4, 3)]
    trades = match(orders, {"s1": 0, "b1": 100, "b2": 7}, SEED_HEX, 1)
    assert rows(trades) == [("s1", "b2", 2, 3)]
    assert [o.reason for o in orders] == ["price_above_bid", "price_above_bid", "insufficient_credits"]


def test_agents_never_trade_with_themselves():
    orders = [sell("a", 2, 1), buy("a", 2, 5), sell("b", 1, 2)]
    assert rows(match(orders, {"a": 10, "b": 0}, SEED_HEX, 1)) == [("b", "a", 1, 2)]


def test_t01_3_arrival_order_does_not_change_the_market():
    def orders():
        sells = [sell(f"s{i}", 2, 1 + i % 2) for i in range(6)]
        return sells + [buy(f"b{i}", 2, 1 + i % 3) for i in range(6)]

    credits = {f"{side}{i}": 5 for side in "sb" for i in range(6)}
    expected = match(orders(), credits, SEED_HEX, 1)
    for attempt in range(20):
        shuffled = orders()
        random.Random(attempt).shuffle(shuffled)
        assert match(shuffled, credits, SEED_HEX, 1) == expected
    assert match(orders(), credits, "0000000000000001", 1) != expected


@pytest.mark.parametrize("name", ["pasar_fajar", "pasar_fajar_ketat"])
@pytest.mark.parametrize("policy", ["baseline", "hoarder"])
def test_t01_2_money_and_stock_are_conserved_every_event(name, policy):
    engine = make_engine(scenario=name, policy=policy)
    state = engine.state
    engine.run_until()
    for event in engine.store.events():
        state = reduce(state, [event])
        assert sum(a.credits for a in state.agents.values()) == 1000
        assert min(min(a.stock.values()) for a in state.agents.values()) >= 0
    assert state.score == sum(a.days_met for a in state.agents.values()) <= 300


def test_t01_2_invalid_trade_moves_nothing():
    engine = make_engine()
    engine.run_until(3)
    trade = of_kind(engine, "trade_executed")[0]
    seq = engine.state.log_seq + 1
    before = engine.state.model_dump_json()
    for change in ({"qty": 99}, {"price": 10_000}, {"buyer": trade.payload["seller"]}, {"qty": 0}):
        bad = trade.model_copy(update={"seq": seq, "event_id": "palsu", "payload": {**trade.payload, **change}})
        with pytest.raises(ReducerError):
            reduce(engine.state, [bad])
    assert engine.state.model_dump_json() == before


def test_original_scenario_is_saturated_and_tight_one_rewards_reserves():
    def scores(name, policy):
        out = []
        for seed in SEEDS:
            engine = make_engine(scenario=name, policy=policy, seed=seed)
            engine.run_until()
            out.append(engine.state.score)
        return out

    assert scores("pasar_fajar", "baseline") == [300] * 5
    base, hoard = scores("pasar_fajar_ketat", "baseline"), scores("pasar_fajar_ketat", "hoarder")
    assert base == [285] * 5
    assert all(h > b for h, b in zip(hoard, base, strict=True))


def test_t01_4_filtered_agent_places_none_of_its_orders():
    blocked = FixtureResponse(
        day=11,
        agent_id="h03",
        outcome="filtered",
        decision={"action": "set_plan", "buy": {"item": "water", "qty_per_day": 50, "price": 99}, "valid_days": 7},
    )
    control, engine = make_engine(), make_engine(fixtures=[blocked])
    control.run_until()
    engine.run_until()
    made = of_kind(engine, "decision_made", decision_id="h03-k0011")[0].payload
    assert (made["outcome"], made["applied_action"], made["closed"]) == ("filtered", "continue_plan", True)
    assert all(e.payload["price"] == 1 for e in of_kind(engine, "order_settled", agent_id="h03"))
    trades = [[e.payload for e in of_kind(run, "trade_executed") if e.day == 11] for run in (control, engine)]
    assert trades[0] == trades[1] and trades[0]


def test_one_decision_changes_the_market_outcome():
    bold = FixtureResponse(
        day=11,
        agent_id="h01",
        outcome="ok",
        decision={"action": "set_plan", "buy": {"item": "water", "qty_per_day": 3, "price": 2}, "valid_days": 7},
    )
    control, engine = make_engine(), make_engine(fixtures=[bold])
    control.run_until(11)
    engine.run_until(11)
    assert engine.state.agents["h01"].stock["water"] == control.state.agents["h01"].stock["water"] + 2

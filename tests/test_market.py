import pytest

from first_commit.models import SupplyWindow
from first_commit.scenario import load_scenario
from helpers import make_engine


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

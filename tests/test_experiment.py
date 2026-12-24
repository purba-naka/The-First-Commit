import csv
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion, failure
from first_commit.aether import Ledger
from first_commit.experiment import (
    Arm,
    ExperimentStopped,
    create_design,
    load_design,
    measure,
    paired,
    render_decision,
    run_experiment,
    verdict,
)
from first_commit.live import LiveAccess
from first_commit.models import RunConfig
from first_commit.replay import replay
from first_commit.runs import create_run, open_store
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from helpers import FakeClock, make_engine

STEADY = {
    "action": "set_plan",
    "sell": None,
    "buy": None,
    "valid_days": 7,
    "review_on": [],
}


def quiet(_):
    pass


def design(tmp_path, scenarios=("pasar_fajar_ketat",), seeds=(42,), cap=200_000, **options):
    return create_design(tmp_path / "experiments", list(scenarios), list(seeds), FakeClock(), cap, 0, **options)


def payloads(engine, kind, **match):
    return [
        e.payload
        for e in engine.store.events()
        if e.kind == kind and all(e.payload.get(k) == v for k, v in match.items())
    ]


def test_groups_share_market_randomness_and_differ_only_in_when_they_ask():
    a = make_engine(scenario="pasar_fajar_ketat")
    b = make_engine(scenario="pasar_fajar_ketat", strategy="daily", fixture_policy="planner", energy_ae=200_000)
    c = make_engine(scenario="pasar_fajar_ketat", strategy="planned", fixture_policy="planner", energy_ae=200_000)
    for engine in (a, b, c):
        engine.run_until()
    seeds = [[p["market_seed"] for p in payloads(engine, "day_opened")] for engine in (a, b, c)]
    assert seeds[0] == seeds[1] == seeds[2]
    assert len(payloads(b, "decision_made", source="fixture")) == 300
    asked = payloads(c, "decision_made", source="fixture")
    assert len(asked) < 150
    assert all(p["triggers"] for p in asked)
    crisis_day = [p for p in asked if p["decision_id"].endswith("0011")]
    assert len(crisis_day) == 10 and all("supply_change" in p["triggers"] for p in crisis_day)
    first = [[o for o in payloads(engine, "observation_frozen", day=1)] for engine in (b, c)]
    assert first[0] == first[1]


def test_planned_strategy_reviews_even_if_the_plan_does_not_ask_for_it():
    engine = make_engine(strategy="planned", fixture_policy="planner")
    engine.cortex.provider.transport._policy = lambda obs: experiment_plan()
    engine.run_until(12)
    assert any("supply_change" in p["triggers"] for p in payloads(engine, "decision_made"))


def experiment_plan():
    from first_commit.models import SetPlan

    return SetPlan.model_validate(STEADY)


def test_shifted_crisis_is_invisible_until_it_happens():
    seen = []
    for name in ("pasar_fajar_ketat", "pasar_fajar_geser"):
        engine = make_engine(scenario=name, strategy="planned", fixture_policy="planner")
        engine.run_until(6)
        seen.append(payloads(engine, "observation_frozen"))
    assert [o for o in seen[0] if o["day"] < 6] == [o for o in seen[1] if o["day"] < 6]
    assert seen[0] != seen[1]


def test_offline_experiment_writes_auditable_results(tmp_path):
    path, plan = design(tmp_path, seeds=(42, 43))
    assert load_design(path) == plan
    assert sorted(a.name for a in plan.order) != [a.name for a in plan.order]
    rows = run_experiment(path, FakeClock(), log=quiet)
    assert len(rows) == 6
    table = list(csv.DictReader((path / "comparisons.csv").open(encoding="utf-8")))
    assert [(r["seed"], r["group"]) for r in table] == [(s, g) for s in ("42", "43") for g in "ABC"]
    assert {r["source"] for r in table} == {"aturan", "fixture"}
    assert all(int(r["cost_ae"]) == 385 * int(r["calls"]) for r in table)
    text = (path / "decision.md").read_text(encoding="utf-8")
    assert "Jangan menyimpulkan mutu model" in text and "Lima seed adalah eksplorasi" in text
    for run in (path / "runs").iterdir():
        store = open_store(run, FakeClock())
        replay(store)
        store.close()


def test_interrupted_experiment_resumes_to_the_same_result(tmp_path, monkeypatch):
    path, plan = design(tmp_path)
    whole = run_experiment(path, FakeClock(), log=quiet)

    other = tmp_path / "ulang" / plan.experiment_id
    other.mkdir(parents=True)
    (other / "experiment.json").write_text((path / "experiment.json").read_text(encoding="utf-8"), encoding="utf-8")
    from first_commit.chronos import Engine

    original, calls = Engine.next_event, []

    def crash_later(self):
        calls.append(1)
        if len(calls) == 300:
            raise KeyboardInterrupt
        return original(self)

    monkeypatch.setattr(Engine, "next_event", crash_later)
    with pytest.raises(KeyboardInterrupt):
        run_experiment(other, FakeClock(), log=quiet)
    monkeypatch.setattr(Engine, "next_event", original)
    assert run_experiment(other, FakeClock(), log=quiet) == whole


def test_t04_2_equal_budgets_that_run_out_are_compared_at_fixed_cost(tmp_path):
    path, plan = design(tmp_path, cap=20_000)
    rows = run_experiment(path, FakeClock(), log=quiet)
    asking = [r for r in rows if r["group"] != "A"]
    assert all(r["delayed"] > 0 and r["cost_ae"] <= 20_000 for r in asking)
    assert "mentok anggaran" in verdict(plan, paired(rows, "pasar_fajar_ketat"))
    assert "biaya tetap" in render_decision(plan, sorted(rows, key=lambda r: r["group"]))


def row(group, seed=42, score=290, worst=28, cost=1000, delayed=0, **extra):
    base = {
        "scenario": "uji",
        "seed": seed,
        "group": group,
        "source": "live",
        "score": score,
        "max_score": 300,
        "worst_household": worst,
        "days_to_recover": 1,
        "cost_ae": cost,
        "held_ae": 0,
        "calls": 5,
        "refused": 0,
        "filtered": 0,
        "local_blocks": 0,
        "invalid": 0,
        "technical_failures": 0,
        "delayed": delayed,
        "replaced_decisions": 0,
        "decisions_requested": 5,
        "fallback_plans": 0,
        "run_id": "r",
    }
    return {**base, **extra}


@pytest.mark.parametrize(
    ("b", "c", "expected"),
    [
        ({}, {"cost": 750, "score": 284}, "didukung untuk sampel ini"),
        ({}, {"cost": 751, "score": 284}, "tidak didukung"),
        ({}, {"cost": 500, "score": 283}, "tidak didukung"),
        ({}, {"cost": 500, "worst": 27}, "tidak didukung"),
        ({"cost": 0}, {"cost": 0}, "tidak terdefinisi"),
        ({"delayed": 1}, {"delayed": 1}, "mentok anggaran"),
    ],
)
def test_t04_1_thresholds_are_fixed_before_the_run(tmp_path, b, c, expected):
    _, plan = design(tmp_path)
    assert expected in verdict(plan, paired([row("B", **b), row("C", **c)], "uji"))


def test_negative_result_is_reported_plainly(tmp_path):
    _, plan = design(tmp_path)
    text = render_decision(plan, [row("A", score=295, cost=0, calls=0, decisions_requested=0), row("B"), row("C")])
    assert "Pertahankan aturan" in text and "Tidak didukung" in text


@pytest.fixture
def server():
    fake = FakeCosmosin()
    yield fake
    fake.close()


def live_access(tmp_path, server):
    settings = Settings(model=MODEL, live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr(KEY))
    return LiveAccess(settings, server.client(), tmp_path / "private" / "billing.sqlite")


def test_t04_4_blocked_share_counts_only_sent_attempts(tmp_path, server):
    server.replies = [completion(refusal="maaf"), completion(finish="content_filter")]
    access = live_access(tmp_path, server)
    config = RunConfig(
        mode="live", model_id=MODEL, api_agents=[f"h{i:02d}" for i in range(1, 11)], strategy="planned", days=1
    )
    access = LiveAccess(
        access.settings.model_copy(update={"run_cap_calls": 10}), access.client, access.ledger_path
    )
    path, engine = create_run(tmp_path / "runs", load_scenario("pasar_fajar"), config, [], FakeClock(), access)
    engine.run_until()
    engine.close()
    _, plan = design(tmp_path, model_id=MODEL)
    result = measure(plan, Arm(scenario="pasar_fajar", seed=42, group="C"), path, access, FakeClock())
    assert (result["refused"] + result["filtered"], result["calls"], result["local_blocks"]) == (2, 10, 0)
    assert result["cost_ae"] == 10 * 101
    text = render_decision(plan, [{**row(g), **result, "group": g, "scenario": "uji"} for g in "ABC"])
    assert "terfilter 4/20" in text


def test_live_experiment_uses_research_money_and_respects_its_total_cap(tmp_path, server):
    access = live_access(tmp_path, server)
    path, plan = create_design(
        tmp_path / "experiments", ["pasar_fajar"], [42], FakeClock(), 20_000, 25_000, 300, MODEL
    )
    with pytest.raises(ExperimentStopped, match="hampir tercapai"):
        run_experiment(path, FakeClock(), access, quiet)
    ledger = Ledger(access.ledger_path, "live", FakeClock())
    attempts = ledger.statement()["attempts"]
    assert {a["pool"] for a in attempts} == {"research"}
    assert sum(a["actual_ae"] for a in attempts) <= 25_000
    assert ledger.audit() == []
    ledger.close()
    assert not (path / "decision.md").exists()


def test_live_experiment_pauses_on_provider_trouble_and_can_continue(tmp_path, server):
    access = live_access(tmp_path, server)
    path, plan = create_design(
        tmp_path / "experiments", ["pasar_fajar"], [42], FakeClock(), 45_000, 200_000, 300, MODEL
    )
    server.replies = [failure(503, "model_unavailable")] * 60
    with pytest.raises(ExperimentStopped, match="gangguan teknis"):
        run_experiment(path, FakeClock(), access, quiet)
    server.replies = []
    before = len(server.posts)
    rows = run_experiment(path, FakeClock(), access, quiet)
    assert len(rows) == 3 and len(server.posts) > before
    ids = [headers["Idempotency-Key"] for headers, _, _ in server.posts]
    assert len(ids) == len(set(ids))
    assert "gangguan teknis 60" in (path / "decision.md").read_text(encoding="utf-8")


def test_experiment_refuses_to_mix_models(tmp_path, server):
    path, _ = create_design(tmp_path / "e", ["pasar_fajar"], [42], FakeClock(), 20_000, 50_000, 300, "gpt-6-luna")
    with pytest.raises(ExperimentStopped, match="gpt-6-luna"):
        run_experiment(path, FakeClock(), live_access(tmp_path, server), quiet)
    assert server.posts == []

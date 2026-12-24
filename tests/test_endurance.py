from decimal import Decimal

import pytest
from pydantic import SecretStr, ValidationError

from fake_cosmosin import KEY, MODEL, FakeCosmosin
from first_commit.chronicle import read_archive, write_chronicle
from first_commit.cli import main
from first_commit.endurance import (
    CITIES,
    breakdown_day,
    create_endurance_design,
    daily_service,
    last_ai_plan_day,
    measure_season,
    recovery_day,
    run_endurance,
)
from first_commit.fork import ForkRejected, create_fork, origin_from_archive, origin_from_run
from first_commit.live import LiveAccess, LiveNotReady
from first_commit.models import (
    ConsultantSpec,
    FixtureResponse,
    GenesisSpec,
    Intervention,
    RunConfig,
    SenateSpec,
    SpeechSpec,
    SunSpec,
)
from first_commit.replay import replay
from first_commit.runs import create_run, open_store, reopen
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from first_commit.timelines import compare_worlds
from helpers import FakeClock

SUN = SunSpec(daily_ae=90, start_ae=1_000)
PLANNER = {"strategy": "planned", "fixture_policy": "planner", "sun": SUN, "energy_ae": 60_000}
TALKING = {"policy": "idle", "speech": SpeechSpec(cost="mahal"), "sun": SunSpec(daily_ae=70, start_ae=1_000), "energy_ae": 60_000}


def grow(runs, name="induk", days=30, until=None, fixtures=(), **options):
    config = RunConfig(seed=47, days=days, **options)
    path, engine = create_run(runs, load_scenario("pasar_fajar_ketat"), config, list(fixtures), FakeClock(), run_id=name)
    engine.run_until(until)
    engine.close()
    return path


def shock(kind, day, **options):
    spec = Intervention(intervention_id=f"{kind}-{day}", author="penguji", kind=kind, from_day=day, **options)
    return {"interventions": [spec.model_dump(mode="json")]}


def branch(runs, parent, day, changes, name="cabang", until=None):
    path, engine = create_fork(runs, origin_from_run(parent, day, FakeClock()), changes, FakeClock(), run_id=name)
    engine.run_until(until)
    return path, engine


def of(engine, kind):
    return [e for e in engine.store.events() if e.kind == kind]


def test_sun_releases_daily_energy_and_the_ledger_agrees(tmp_path):
    engine = reopen(grow(tmp_path, **PLANNER), FakeClock())
    released = sum(sum(e.payload["payments"].values()) for e in of(engine, "energy_released"))
    assert released == 90 * 10 * 30 and engine.state.sun_ae == 60_000 - 10_000 - released
    world = engine.manifest.world_id
    for agent in engine.state.agents.values():
        assert engine.ledger.available("agent", f"{world}/{agent.agent_id}") == agent.energy_ae
    assert engine.ledger.available("agent", f"{world}/matahari") == engine.state.sun_ae
    replay(engine.store)
    engine.close()


def test_consultants_pay_for_the_thoughts_they_sell(tmp_path):
    hired = {"hiring": "trust", "consultants": {"h06": ConsultantSpec(ask=3, policy="planner")}}
    engine = reopen(grow(tmp_path, **PLANNER, **hired), FakeClock())
    paid = [e.payload for e in of(engine, "attempt_recorded") if "payer_id" in e.payload]
    assert paid and {p["payer_id"] for p in paid} == {"h06"}
    world = engine.manifest.world_id
    for agent in engine.state.agents.values():
        assert engine.ledger.available("agent", f"{world}/{agent.agent_id}") == agent.energy_ae
    engine.close()


def test_interventions_only_run_in_branches_and_leave_the_parent_alone(tmp_path):
    with pytest.raises(ValueError, match="hanya boleh dijalankan di cabang"):
        grow(tmp_path, **PLANNER, interventions=[Intervention(intervention_id="padam", author="x", kind="matahari_padam", from_day=3)])
    parent = grow(tmp_path, **PLANNER)
    store = open_store(parent, FakeClock())
    before = store.events()
    store.close()
    _, engine = branch(tmp_path, parent, 10, shock("krisis_energi", 11, days=5, percent=80))
    started, ended = of(engine, "intervention_started"), of(engine, "intervention_ended")
    assert (started[0].day, ended[0].day, ended[0].payload["reason"]) == (11, 16, "durasi selesai")
    assert started[0].payload["author"] == "penguji"
    shares = {e.day: next(iter(e.payload["payments"].values())) for e in of(engine, "energy_released")}
    assert {shares[d] for d in range(11, 16)} == {18} and shares[16] == 90
    replay(engine.store)
    engine.close()
    store = open_store(parent, FakeClock())
    assert store.events() == before
    store.close()
    with pytest.raises(ForkRejected, match="setelah hari cabang"):
        branch(tmp_path, parent, 10, shock("hening", 10, days=5), name="telat")
    twice = {"interventions": 2 * shock("hening", 12, days=5)["interventions"]}
    with pytest.raises(ForkRejected, match="ID sendiri"):
        branch(tmp_path, parent, 10, twice, name="kembar")


@pytest.mark.parametrize(
    "options",
    [
        {"kind": "hening"},
        {"kind": "matahari_padam", "days": 3},
        {"kind": "naikkan_batas"},
        {"kind": "krisis_energi", "percent": 0},
        {"kind": "krisis_energi", "batas_usd": 5},
    ],
)
def test_interventions_cannot_touch_money_or_lack_limits(options):
    with pytest.raises(ValidationError):
        Intervention(intervention_id="uji", author="x", from_day=1, **options)


def test_t13_1_silence_ends_without_a_flood_of_stale_requests(tmp_path):
    parent = grow(tmp_path, **PLANNER)
    _, engine = branch(tmp_path, parent, 8, shock("hening", 9, days=12))
    attempts = of(engine, "attempt_recorded")
    assert not [e for e in attempts if 9 <= e.day <= 20]
    denied = [e.payload for e in of(engine, "decision_made") if 9 <= e.day <= 20 and e.payload["source"] == "fixture"]
    assert denied and {(p["outcome"], p["reason"]) for p in denied} == {("budget_denied", "intervensi:hening-9")}
    first = [e for e in attempts if e.day == 21]
    assert 0 < len(first) <= len(engine.state.agents)
    assert all(e.payload["decision_id"].endswith("0021") for e in first)
    asked = {a["decision_id"] for a in engine.ledger.statement()["attempts"]}
    assert not {d for d in asked if 9 <= int(d[-4:]) <= 20}
    replay(engine.store)
    engine.close()


EVERYTHING = {
    "strategy": "planned",
    "fixture_policy": "planner",
    "hiring": "trust",
    "consultants": {"h06": ConsultantSpec(ask=3, policy="planner")},
    "memory": True,
    "storytelling": True,
    "portraits": True,
    "genesis": GenesisSpec(),
    "senate": SenateSpec(),
    "speech": SpeechSpec(),
    "sun": SUN,
    "energy_ae": 200_000,
}


def test_t13_3_permanent_darkness_stops_every_mind_and_reports_what_remains(tmp_path):
    parent = grow(tmp_path, days=60, **EVERYTHING)
    _, engine = branch(tmp_path, parent, 8, shock("matahari_padam", 9))
    events = engine.store.events()
    kinds = {e.kind for e in events}
    assert {"tender_opened", "words_spoken", "civic_answer", "portrait_written"} <= kinds
    assert not of(engine, "attempt_recorded") and not of(engine, "energy_released")
    assert not engine.ledger.statement()["attempts"]
    store = open_store(parent, FakeClock())
    whole = [e for e in store.events() if e.day <= 8] + events
    store.close()
    last = last_ai_plan_day(whole)
    assert last is not None and 8 <= last < 18
    dark = measure_season(whole, 8, 60)
    assert dark["attempts"] == dark["energy_ae"] == dark["contracts_paid"] == 0
    assert dark["market_trades"] > 0 and dark["memories"] > 0 and dark["score"] > 0
    replay(engine.store)
    engine.close()


REFUSED = FixtureResponse(day=12, agent_id="h01", outcome="refused", decision={"rahasia": "potongan"})


def test_t13_4_closed_decisions_stay_closed_through_darkness_and_return(tmp_path):
    parent = grow(tmp_path, policy="hoarder", fixtures=[REFUSED])
    path, engine = branch(tmp_path, parent, 8, shock("hening", 10, days=8))
    engine.close()
    made = {}
    for name, opened in {"padam": path, "arsip": None}.items():
        if opened is None:
            root = tmp_path / "sejarah"
            head = write_chronicle(path, root, FakeClock(), lambda line: None)
            _, engine = create_fork(
                tmp_path, origin_from_archive(read_archive(root, head.world_id), 9), {"interventions": []}, FakeClock()
            )
            engine.cortex.provider.decide = lambda *_: pytest.fail("keputusan tertutup diaktifkan lagi")
            engine.run_until()
        else:
            engine = reopen(opened, FakeClock())
        made[name] = next(e.payload for e in of(engine, "decision_made") if e.payload["decision_id"] == "h01-k0012")
        replay(engine.store)
        engine.close()
    assert {p["outcome"] for p in made.values()} == {"refused"} and {p["cost_ae"] for p in made.values()} == {0}


def test_stop_condition_ends_a_destructive_run_early(tmp_path):
    parent = grow(tmp_path, **TALKING)
    _, engine = branch(tmp_path, parent, 8, shock("matahari_padam", 9, stop_below_percent=60))
    ended = of(engine, "intervention_ended")
    assert len(ended) == 1 and "kondisi berhenti: layanan di bawah 60%" in ended[0].payload["reason"]
    service = daily_service(engine.store.events())
    assert all(service[ended[0].day - back] < 6 for back in (1, 2, 3))
    assert any(e.day > ended[0].day for e in of(engine, "attempt_recorded"))
    engine.close()


def test_single_variable_branches_change_one_thing(tmp_path):
    talking = grow(tmp_path, **TALKING)
    _, engine = branch(tmp_path, talking, 10, shock("lupa", 11, percent=50), name="lupa")
    lost = of(engine, "memories_lost")[0].payload
    assert 0 < len(lost["phrases"]) < 80 and not engine.state.shocks
    replay(engine.store)
    engine.close()
    planning = grow(tmp_path, "rencana", **PLANNER)
    for name, changes in {"harga": {"token_price_percent": 300}, "model": {"fixture_policy": "bidder"}}.items():
        path, engine = branch(tmp_path, planning, 10, changes, name=name)
        costs = {e.payload["cost_ae"] for e in of(engine, "attempt_recorded")}
        assert costs == ({1155} if name == "harga" else {385})
        engine.close()
        assert list(compare_worlds(planning, path, FakeClock())["rules"]) == list(changes)


def test_dropping_an_active_shock_in_a_new_branch_ends_it(tmp_path):
    parent = grow(tmp_path, **PLANNER)
    dark, engine = branch(tmp_path, parent, 8, shock("matahari_padam", 9))
    engine.close()
    _, engine = branch(tmp_path, dark, 15, {"interventions": []}, name="terang")
    assert not engine.state.shocks and of(engine, "attempt_recorded")
    engine.close()


def test_breakdown_needs_three_days_and_handles_an_empty_control():
    control = {day: 10 for day in range(1, 11)}
    dip = {**control, 3: 7, 4: 7, 6: 7, 7: 7, 8: 7}
    assert breakdown_day(control, dip, 10, 0) == 6
    assert breakdown_day(control, {**control, 3: 8, 4: 8, 5: 8}, 10, 0) is None
    assert recovery_day(control, {**dip, 9: 8, 10: 9}, 10, 7) is None
    assert recovery_day(control, dip, 10, 8) is None
    assert recovery_day(control, {**control, 1: 0, 2: 0}, 10, 0) == 3
    nothing = dict.fromkeys(range(1, 6), 0)
    assert breakdown_day(nothing, nothing, 10, 0) is None


def test_live_world_can_be_silenced_but_not_given_a_sun(tmp_path):
    server = FakeCosmosin()
    try:
        settings = Settings(model=MODEL, live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr(KEY))
        access = LiveAccess(settings, server.client(), tmp_path / "private" / "billing.sqlite")
        config = RunConfig(mode="live", model_id=MODEL, api_agents=["h01"])
        clock, scenario = FakeClock(), load_scenario("pasar_fajar_ketat")
        path, engine = create_run(tmp_path, scenario, config, [], clock, access, "asli")
        engine.run_until(1)
        engine.close()
        sent = len(server.posts)
        origin = origin_from_run(path, 1, clock)
        _, engine = create_fork(tmp_path, origin, shock("matahari_padam", 2), clock, access, "gelap")
        engine.run_until()
        denied = [e.payload for e in of(engine, "decision_made") if e.payload["reason"] == "intervensi:matahari_padam-2"]
        assert len(server.posts) == sent and denied and {p["source"] for p in denied} == {"api"}
        replay(engine.store)
        engine.close()
        with pytest.raises(LiveNotReady, match="hanya untuk contoh"):
            create_run(tmp_path, scenario, config.model_copy(update={"sun": SUN}), [], clock, access, "surya")
    finally:
        server.close()


def test_endurance_experiment_and_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    path, design = create_endurance_design(tmp_path / "experiments", [47], FakeClock())
    assert set(design.cities) == set(CITIES)
    rows = run_endurance(path, FakeClock(), lambda line: None)
    assert len(rows) == 12 and {r["changed"] for r in rows if r["treatment"] == "kontrol"} == {""}
    assert all(len(r["changed"].split()) == 1 for r in rows if r["treatment"] != "kontrol")
    dark = [r for r in rows if r["treatment"] == "matahari padam"]
    assert {r["perlakuan_attempts"] + r["pemulihan_attempts"] for r in dark} == {0}
    text = (path / "decision.md").read_text(encoding="utf-8")
    assert "Kiriman baru sejak hari 31: 0 di 2 dunia." in text and "| pasar | transaksi pasar |" in text

    assert main(["run", "--days", "12", "--daily-ae", "50", "--until", "4"]) == 0
    assert main(["fork", "--day", "4", "--shock", "krisis_energi:5:3:80", "--shock", "lupa:6::50", "--author", "ggnpg"]) == 0
    assert "interventions" in capsys.readouterr().out
    assert main(["fork", "--day", "4", "--shock", "hening"]) == 1
    assert "JENIS:HARI" in capsys.readouterr().err

import threading
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit import cli as cli_module
from first_commit import live as live_module
from first_commit.agents import pending_triggers, split_triggers
from first_commit.cli import main
from first_commit.live import LiveAccess
from first_commit.models import Observation, RunConfig
from first_commit.prompts import PromptUnfit, build_messages, resolve_prompt
from first_commit.replay import replay
from first_commit.report import build_report, render_case
from first_commit.routing import (
    EVALUATION_VERSION,
    Grant,
    Right,
    RoutingState,
    consider_promotion,
    review_window,
    revoke_stale,
)
from first_commit.runs import reopen
from first_commit.scenario import load_scenario
from first_commit.selfhood import conclusions, create_selfhood_design, render_selfhood
from first_commit.settings import Settings
from first_commit.trials import Candidate, claim_rights, load_state, save_state
from helpers import FakeClock, make_engine
from test_routing import evidence

PRO = "deepseek-v4-pro"
PREMIUM, CHEAP = f"{PRO}@pasar-id-2", f"{MODEL}@pasar-id-1"


def right(**changes):
    proof = {
        "candidate": PREMIUM,
        "version": Candidate.parse(PREMIUM).version,
        "mode": "live",
        "category": "crisis",
        "comparator": CHEAP,
        "comparator_version": Candidate.parse(CHEAP).version,
        "evaluation_version": EVALUATION_VERSION,
        "trial_id": "uji",
        **changes,
    }
    crisis = Right(default=CHEAP, grant=Grant(**proof))
    return RoutingState(mode="live", rights={"routine": Right(default="aturan"), "crisis": crisis})


class Desk:
    def __init__(self, root):
        self.root, self.server = root, FakeCosmosin()
        self.server.by_model = {PRO: completion(cost=0.001608)}
        self.state, self.ledger_path = root / "routing" / "live.json", root / "private" / "billing.sqlite"

    def access(self):
        settings = Settings(
            model=MODEL, live=True, cycle_cap_usd=Decimal(1), run_cap_usd=Decimal("0.2"), run_cap_calls=100,
            api_key=SecretStr(KEY),
        )
        return LiveAccess(settings, self.server.client(), self.ledger_path)

    def run(self, *extra):
        everyone = ",".join(f"h{i:02d}" for i in range(1, 11))
        return main(["run", "--mode", "live", "--use-routing", "--scenario", "pasar_fajar_ketat", "--days", "14",
                     "--api-agents", everyone, *extra])

    def models(self):
        return [body["model"] for _, body, _ in self.server.posts]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    found = Desk(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "live_access", found.access)
    yield found
    found.server.close()


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"version": "tarif-lama+pasar-id-2"}, "versi atau tarif"),
        ({"comparator_version": "tarif-lama+pasar-id-1"}, "pembanding"),
        ({"evaluation_version": "uji-1"}, "aturan evaluasi berubah"),
        ({"evaluation_version": None}, "tidak lengkap"),
        ({"mode": "fixture"}, "bukti fixture"),
        ({"category": "routine"}, "tugas routine"),
        ({"candidate": "model-hilang@pasar-id-2"}, "versi atau tarif"),
    ],
)
def test_unproven_rights_are_revoked_before_any_decision(desk, capsys, changes, reason):
    save_state(desk.state, right(**changes))
    assert desk.run() == 0
    assert desk.models() and PRO not in desk.models()
    state = load_state(desk.state, "live")
    assert state.rights["crisis"].grant is None
    assert reason in next(c.detail for c in state.history if c.action == "dicabut")
    assert "hak crisis dicabut" in capsys.readouterr().out


def test_a_proven_right_is_used_five_times_by_one_run_only(desk):
    save_state(desk.state, right())
    assert desk.run("--until", "11") == 0
    assert desk.models() == [PRO] * 5 + [MODEL] * 5
    assert load_state(desk.state, "live").rights["crisis"].grant is None
    assert main(["resume"]) == 0
    assert desk.models().count(PRO) == 5
    assert desk.run() == 0
    assert desk.models().count(PRO) == 5


@pytest.mark.parametrize("change", [{"mode": "fixture"}, {"category": "routine"}])
def test_l2_a_refused_promotion_never_reaches_a_run_or_its_resume(desk, change):
    proof = {
        "comparator": CHEAP, "candidate": PREMIUM, "mode": "live",
        "versions": {name: Candidate.parse(name).version for name in (CHEAP, PREMIUM)},
    }
    pilot, confirm = evidence(10, 20, **proof), evidence(10, 20, 2, **{**proof, **change})
    save_state(desk.state, consider_promotion(RoutingState(mode="live"), pilot, confirm, "kini"))
    assert desk.run("--until", "11") == 0 and main(["resume"]) == 0
    assert desk.models() and PRO not in desk.models()
    assert load_state(desk.state, "live").rights["crisis"].grant is None


def test_two_processes_cannot_claim_the_same_right(tmp_path):
    path, winners, gate = tmp_path / "live.json", [], threading.Barrier(6)
    save_state(path, right())

    def claim(index):
        gate.wait()
        claimed, _ = claim_rights(path, "live", f"run-{index}", "kini")
        if claimed.rights["crisis"].grant:
            winners.append(index)

    threads = [threading.Thread(target=claim, args=(i,)) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(winners) == 1 and not list(tmp_path.glob("*.lock"))
    assert [c.action for c in load_state(path, "live").history] == ["dialihkan"]


def test_a_run_that_never_starts_gives_the_right_back(desk, capsys):
    save_state(desk.state, right())
    assert desk.run("--memory") == 1
    assert "tidak memuat memori" in capsys.readouterr().err and not desk.server.posts
    state = load_state(desk.state, "live")
    assert state.rights["crisis"].grant.remaining == 5
    assert [c.action for c in state.history] == ["dialihkan", "dikembalikan"]


def test_right_that_expired_between_restarts_never_returns(desk, monkeypatch):
    save_state(desk.state, right())
    assert desk.run("--until", "10") == 0 and not desk.server.posts
    path = next((desk.root / "runs").iterdir())
    original = live_module.load_catalog

    def newer():
        catalog = original()
        return {**catalog, PRO: catalog[PRO].model_copy(update={"pricing_version": "tarif-baru"})}

    monkeypatch.setattr(live_module, "load_catalog", newer)
    engine = reopen(path, FakeClock(), desk.access())
    assert "tarif-baru" in engine.cortex.provider.revoked["crisis"]
    engine.close()
    monkeypatch.setattr(live_module, "load_catalog", original)
    engine = reopen(path, FakeClock(), desk.access())
    engine.run_until()
    assert PRO not in desk.models() and engine.cortex.provider.revoked
    replay(engine.store)
    engine.close()


def cheaper(**costs):
    return evidence(19, 20, comparator="mahal", candidate="murah",
                    **{"comparator_cost_ae": 1000, "candidate_cost_ae": 100, **costs})


@pytest.mark.parametrize(
    ("costs", "enough"),
    [
        ({}, True),
        ({"candidate_cost_ae": 1200}, False),
        ({"candidate_unsettled": 1}, False),
        ({"comparator_unsettled": 1}, False),
        ({"comparator_success": 20, "candidate_success": 20, "candidate_cost_ae": 1000}, False),
    ],
)
def test_demotion_needs_proof_that_the_candidate_really_costs_less(costs, enough):
    state = review_window(RoutingState(mode="fixture"), cheaper(**costs), "kini")
    assert state.rights["crisis"].streak == int(enough)
    assert enough or "bukti biaya belum cukup" in state.history[-1].detail


def test_revocation_leaves_defaults_and_finished_decisions_alone():
    state = revoke_stale(right(version="lama"), {PREMIUM: "baru", CHEAP: Candidate.parse(CHEAP).version}, "kini")
    assert state.rights["crisis"].default == CHEAP and state.rights["routine"].default == "aturan"


def failed_buyer(strategy, review_on):
    engine = make_engine(scenario="pasar_fajar_ketat", strategy=strategy)
    engine.run_until(1)
    agent = engine.state.agents["h01"]
    agent.plan = agent.plan.model_copy(update={"review_on": review_on, "valid_days": 7})
    agent.triggers = ["trade_failed", "supply_change", "contract_failed"]
    engine.state.day = 2
    return pending_triggers(engine.state, "h01", strategy), agent.plan


@pytest.mark.parametrize(
    ("strategy", "review_on", "agent", "protocol"),
    [
        (None, [], [], ["contract_failed"]),
        ("chosen", [], [], ["contract_failed"]),
        ("chosen", ["trade_failed"], ["trade_failed"], ["contract_failed"]),
        ("planned", [], [], ["trade_failed", "supply_change", "contract_failed"]),
        ("planned", ["trade_failed"], ["trade_failed"], ["supply_change", "contract_failed"]),
        ("daily", [], [], ["trade_failed", "supply_change", "contract_failed", "daily"]),
    ],
)
def test_triggers_say_who_asked_to_be_woken(strategy, review_on, agent, protocol):
    triggers, plan = failed_buyer(strategy, review_on)
    assert split_triggers(plan, triggers) == {"agent_triggers": agent, "protocol_triggers": protocol}


def test_chosen_strategy_keeps_the_promise_the_prompt_makes():
    assert resolve_prompt(RunConfig(mode="live", strategy="chosen")) == "pasar-id-5"
    with pytest.raises(PromptUnfit, match="pemicu pilihan"):
        resolve_prompt(RunConfig(mode="live", strategy="chosen", prompt_version="pasar-id-2"))
    engine = make_engine(scenario="pasar_fajar_ketat", strategy="planned")
    engine.run_until(3)
    scenario = load_scenario("pasar_fajar_ketat")
    seen = next(e for e in engine.store.events() if e.kind == "observation_frozen")
    obs = Observation.model_validate(seen.payload)
    texts = {s: build_messages(obs, scenario, "pasar-id-5", s)[0]["content"] for s in ("chosen", "planned", "daily")}
    assert "kamu pilih untuk membangunkanmu" in texts["chosen"]
    assert "walau tidak kamu pilih" in texts["planned"] and "ditanya setiap hari" in texts["daily"]
    assert "yang membangunkanmu lebih awal" in build_messages(obs, scenario, "pasar-id-4", "planned")[0]["content"]


def test_reports_separate_choice_from_protocol():
    engine = make_engine(scenario="pasar_fajar_ketat", strategy="planned", fixture_policy="planner")
    engine.run_until()
    report = build_report(engine.manifest, engine.store.events())["summary"]["triggers"]
    assert report["protocol_triggers"]["no_plan"] == 10 and report["agent_triggers"]["plan_expired"] > 0
    text = render_case(engine.manifest, engine.store.events(), "h01", 1)
    assert "dibangunkan aturan kota no_plan" in text


def pair_rows(base, change, drop=0):
    def row(group, variety, score):
        return {
            "seed": 42, "group": group, "score": score, "worst_household": 25, "crisis_days_met": 80,
            "plan_variety": variety, "cost_ae": 100, "held_ae": 0, "mean_bid": 1, "mean_buy": 1, "keep_plan_percent": 0,
            "calls": 40, "blocked": 1, "invalid": 2, "technical_failures": 3, "delayed": 4,
        }

    return [row("tanpa", base, 280), row("jati_diri", base + change, 280 - drop)]


@pytest.mark.parametrize(
    ("base", "change", "status"), [(98.9, 0.3, "inconclusive"), (60.0, 3.0, "tidak"), (60.0, 15.0, "ya")]
)
def test_a_measure_at_its_ceiling_cannot_deny_an_effect(tmp_path, base, change, status):
    _, design = create_selfhood_design(tmp_path, [42], FakeClock(), 1000, 10, 0)
    rows = pair_rows(base, change)
    assert conclusions(design, rows)["berpengaruh"][0] == status
    text = render_selfhood(design, rows, [])
    assert f"Berpengaruh: {status}" in text and "Pasangan lengkap** — 1 dari 1" in text
    assert "| 42 | menulis jati diri | 40 | 1 | 2 | 3 | 4 |" in text
    assert ("mentok" in text) == (status == "inconclusive")

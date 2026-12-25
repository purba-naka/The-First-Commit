import csv
import hashlib
import json
import shutil
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, PLAN, FakeCosmosin, completion
from first_commit.aether import Ledger
from first_commit.agents import category_of
from first_commit.experiment import create_design, run_experiment
from first_commit.live import LiveAccess
from first_commit.models import RouteGrant, RunConfig
from first_commit.providers import NotSent
from first_commit.replay import replay
from first_commit.routing import RoutingState, effective
from first_commit.runs import create_run, open_store, reopen
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from first_commit.shadow import Sample, state_at_decision
from first_commit.trials import (
    Candidate,
    TrialPostponed,
    _Desk,
    create_trial,
    load_state,
    run_trial,
    save_state,
)
from helpers import FakeClock

PRO = "deepseek-v4-pro"
CHEAP = f"{MODEL}@pasar-id-1"
PRO_VERSION = Candidate.parse(f"{PRO}@pasar-id-2").version


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    root = tmp_path_factory.mktemp("sumber")
    path, _ = create_design(root, ["pasar_fajar_ketat", "pasar_fajar_geser"], [42, 43], FakeClock(), 200_000, 0)
    run_experiment(path, FakeClock(), log=lambda _: None)
    return path


@pytest.fixture
def server():
    fake = FakeCosmosin()
    yield fake
    fake.close()


def access_for(tmp_path, server, calls=300):
    settings = Settings(
        model=MODEL, live=True, cycle_cap_usd=Decimal(1), run_cap_calls=calls, api_key=SecretStr(KEY)
    )
    return LiveAccess(settings, server.client(), tmp_path / "private" / "billing.sqlite")


def fingerprint(source):
    digest = hashlib.sha256()
    for run in sorted((source / "runs").iterdir()):
        store = open_store(run, FakeClock())
        for event in store.events():
            digest.update(event.model_dump_json().encode())
        store.close()
    return digest.hexdigest()


def trial(tmp_path, source, category, comparator, candidate, state=None, access=None, **options):
    path, design = create_trial(tmp_path / "trials", source, category, comparator, candidate, FakeClock(), **options)
    return path, run_trial(path, FakeClock(), state or RoutingState(mode=design.mode), access)


def test_t05_2_promotion_trace_leaves_the_market_untouched(tmp_path, source):
    before = fingerprint(source)
    path, (evidence, state, rows) = trial(tmp_path, source, "crisis", "contoh:idle", "contoh:bidder")
    assert fingerprint(source) == before
    assert not set(evidence[0].sample_ids) & set(evidence[1].sample_ids)
    assert all(e.complete == 20 for e in evidence)
    assert effective(state, "crisis") == "contoh:bidder"
    assert effective(state, "routine") == "aturan"
    ledger = Ledger(path / "runs" / "billing-fixture.sqlite", "fixture", FakeClock())
    attempts = ledger.statement()["attempts"]
    assert {a["pool"] for a in attempts} == {"research"} and len(attempts) == 80
    assert sum(a["actual_ae"] for a in attempts) == sum(e.comparator_cost_ae + e.candidate_cost_ae for e in evidence)
    ledger.close()
    card = (path / "card.md").read_text(encoding="utf-8")
    assert "promosi: contoh:bidder boleh dipakai 5 keputusan" in card and "bukan bukti mutu model" in card
    assert len(list(csv.DictReader((path / "pairs.csv").open(encoding="utf-8")))) == len(rows)

    again = run_trial(path, FakeClock(), RoutingState(mode="fixture"))
    assert again[0] == evidence and again[2] == rows
    ledger = Ledger(path / "runs" / "billing-fixture.sqlite", "fixture", FakeClock())
    assert len(ledger.statement()["attempts"]) == 80
    ledger.close()


def test_demotion_trace_and_state_file(tmp_path, source):
    _, (_, state, _) = trial(tmp_path, source, "routine", "contoh:bidder", "aturan")
    assert effective(state, "routine") == "aturan"
    assert [c.action for c in state.history] == ["jendela_dicatat", "demosi"]
    save_state(tmp_path / "routing" / "fixture.json", state)
    assert load_state(tmp_path / "routing" / "fixture.json", "fixture") == state


def test_t05_2_trial_waits_when_research_money_is_short(tmp_path, source):
    with pytest.raises(TrialPostponed, match="jatah riset"):
        trial(tmp_path, source, "crisis", "contoh:idle", "contoh:bidder", cap_ae=20_000)


def test_paid_trial_needs_permission_and_room_to_win(tmp_path, source, server):
    access = access_for(tmp_path, server)
    with pytest.raises(TrialPostponed, match="ruang perbaikan"):
        trial(tmp_path, source, "routine", "aturan", PRO, access=access, allow_paid=True, cap_ae=400_000)
    with pytest.raises(TrialPostponed, match="--allow-paid"):
        trial(tmp_path, source, "crisis", CHEAP, PRO)
    assert server.posts == []


def test_t05_4_refusal_drops_the_pair_and_cancels_the_other_side(tmp_path, source, server):
    access = access_for(tmp_path, server)
    server.by_model = {MODEL: completion(refusal="maaf")}
    path, (evidence, state, rows) = trial(
        tmp_path, source, "crisis", CHEAP, PRO, access=access, allow_paid=True, cap_ae=200_000
    )
    assert {body["model"] for _, body, _ in server.posts} == {MODEL}
    assert all(e.complete == 0 and e.dropped["refused"] >= 20 for e in evidence)
    assert {r["candidate_outcome"] for r in rows} == {"dibatalkan"}
    assert {r["comparator_cause"] for r in rows} == {"kebijakan"}
    assert state.rights["crisis"].default == CHEAP and state.rights["crisis"].grant is None
    assert state.history[-1].action == "promosi_ditolak"


def test_paid_trial_compares_models_on_identical_observations(tmp_path, source, server):
    access = access_for(tmp_path, server)
    server.by_model = {
        MODEL: completion(content={**PLAN, "buy": None}),
        PRO: completion(content={**PLAN, "buy": {"item": "water", "qty_per_day": 3, "price": 5}}, cost=0.001608),
    }
    path, (evidence, state, rows) = trial(
        tmp_path, source, "crisis", CHEAP, PRO, access=access, allow_paid=True, cap_ae=400_000, pairs=5
    )
    asked = [(body["model"], body["messages"][1]["content"]) for _, body, _ in server.posts]
    assert len(asked) == 20
    assert all(asked[i][1] == asked[i + 1][1] and asked[i][0] != asked[i + 1][0] for i in range(0, 20, 2))
    assert state.history[-1].action == "promosi_ditolak" and "5 pasangan" in state.history[-1].detail
    ledger = Ledger(access.ledger_path, "live", FakeClock())
    assert ledger.stop_reason is None and ledger.audit() == []
    ledger.close()


def routed(tmp_path, server, uses=2):
    config = RunConfig(
        mode="live",
        model_id=MODEL,
        api_agents=[f"h{i:02d}" for i in range(1, 11)],
        strategy="planned",
        routes={"routine": "aturan", "crisis": CHEAP},
        grants={"crisis": RouteGrant(candidate=f"{PRO}@pasar-id-2", uses=uses, version=PRO_VERSION)},
        days=14,
    )
    server.by_model = {PRO: completion(cost=0.001608)}
    access = access_for(tmp_path, server)
    access = LiveAccess(access.settings.model_copy(update={"run_cap_usd": Decimal("0.2")}), access.client, access.ledger_path, "research")
    path, engine = create_run(tmp_path / "runs", load_scenario("pasar_fajar_ketat"), config, [], FakeClock(), access)
    return path, engine, access


def test_rights_follow_evidence_per_task_and_survive_restart(tmp_path, server):
    path, engine, access = routed(tmp_path, server)
    engine.run_until(10)
    assert server.posts == []
    engine.run_until(11)
    models = [body["model"] for _, body, _ in server.posts]
    assert models == [PRO] * 2 + [MODEL] * 8
    engine.close()
    engine = reopen(path, FakeClock(), access)
    engine.run_until()
    assert [body["model"] for _, body, _ in server.posts].count(PRO) == 2
    assert engine.ledger.audit() == [] and engine.ledger.stop_reason is None
    replay(engine.store)
    engine.close()


def test_t05_3_only_a_request_that_never_left_may_use_the_other_model(tmp_path, server):
    _, engine, _ = routed(tmp_path, server, uses=5)
    premium = engine.cortex.provider.premium["crisis"].transport

    def never_left(*_):
        raise NotSent

    premium.send = never_left
    engine.run_until(11)
    assert [body["model"] for _, body, _ in server.posts] == [MODEL] * 10
    engine.close()


def test_t05_4_refusal_by_the_premium_model_is_not_retried_elsewhere(tmp_path, server):
    _, engine, _ = routed(tmp_path, server, uses=5)
    server.by_model = {PRO: completion(refusal="maaf", cost=0.001608)}
    engine.run_until(11)
    models = [body["model"] for _, body, _ in server.posts]
    assert models == [PRO] * 5 + [MODEL] * 5
    refused = [
        e.payload for e in engine.store.events() if e.kind == "decision_made" and e.payload["outcome"] == "refused"
    ]
    assert len(refused) == 5 and all(p["closed"] and p["applied_action"] == "continue_plan" for p in refused)
    engine.close()


def test_all_rule_routes_do_not_open_live_mode(tmp_path, server):
    config = RunConfig(mode="live", model_id=MODEL, api_agents=["h01"], routes={"routine": "aturan", "crisis": "aturan"})
    with pytest.raises(ValueError, match="tidak perlu mode live"):
        create_run(tmp_path / "runs", load_scenario("pasar_fajar"), config, [], FakeClock(), access_for(tmp_path, server))
    assert server.posts == []


V1, V2 = f"{MODEL}@pasar-id-1", f"{MODEL}@pasar-id-2"


@pytest.fixture(scope="module")
def recorded(tmp_path_factory):
    server, root = FakeCosmosin(), tmp_path_factory.mktemp("rekaman")
    access = access_for(root, server)
    settings = access.settings.model_copy(update={"run_cap_usd": Decimal("0.2")})
    access = LiveAccess(settings, access.client, access.ledger_path, "research")
    config = RunConfig(
        mode="live", model_id=MODEL, api_agents=[f"h{i:02d}" for i in range(1, 11)], strategy="planned", days=20,
        routes={"routine": V1, "crisis": V2},
    )
    scenario = load_scenario("pasar_fajar_ketat")
    path, engine = create_run(root / "sumber" / "runs", scenario, config, [], FakeClock(), access)
    engine.run_until()
    assert engine.manifest.prompt_version == "pasar-id-2"
    used = {
        (category_of(e.payload["triggers"]), e.payload["context"]["prompt_version"])
        for e in engine.store.events()
        if e.kind == "decision_made" and e.payload.get("context")
    }
    assert used == {("routine", "pasar-id-1"), ("crisis", "pasar-id-2")}
    engine.close()
    server.close()
    return root / "sumber"


@pytest.fixture
def copied(tmp_path, recorded):
    shutil.copytree(recorded, tmp_path / "sumber")
    return tmp_path / "sumber"


def judge(tmp_path, source, category, comparator, server, allow_paid=True, candidate="aturan"):
    access = access_for(tmp_path, server)
    try:
        path, (evidence, _, rows) = trial(
            tmp_path, source, category, comparator, candidate, access=access, pairs=5, cap_ae=200_000, allow_paid=allow_paid
        )
        return evidence, rows, path
    finally:
        assert server.posts == []


@pytest.mark.parametrize("allow_paid", [False, True])
def test_l1_a_recording_keeps_the_label_of_the_prompt_really_used(tmp_path, recorded, server, allow_paid):
    with pytest.raises(TrialPostponed, match="hanya 0 sampel layak dari 10.*prompt_berbeda 10"):
        judge(tmp_path, recorded, "routine", V2, server, allow_paid)
    listed = json.loads(next((tmp_path / "trials").glob("*/excluded.json")).read_text(encoding="utf-8"))
    assert len(listed) == 10 and set(listed.values()) == {"prompt_berbeda"}
    for category, name in (("crisis", V2), ("routine", V1)):
        evidence, rows, _ = judge(tmp_path / category, recorded, category, name, server, allow_paid)
        assert [e.complete for e in evidence] == [5, 5]
        assert {(r["comparator_origin"], r["comparator_cost_ae"]) for r in rows} == {("rekaman", 101)}


def journal(source, change):
    path = next((source / "runs").iterdir())
    store = open_store(path, FakeClock())
    for decision_id, body in store._db.execute("SELECT decision_id, result FROM journal").fetchall():
        changed = change(json.loads(body))
        store._db.execute("UPDATE journal SET result = ? WHERE decision_id = ?", (json.dumps(changed), decision_id))
    store.close()


def in_context(**changes):
    return lambda body: {**body, "context": {**body["context"], **changes}}


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda body: {**body, "context": None}, "metadata_hilang"),
        (lambda body: {**body, "model_version": None}, "metadata_hilang"),
        (in_context(pricing_version=None), "metadata_hilang"),
        (in_context(processed=None), "metadata_hilang"),
        (lambda body: {**body, "source": "fixture"}, "sumber_berbeda"),
        (lambda body: {**body, "model_version": PRO}, "model_berbeda"),
        (in_context(prompt_version="pasar-id-3"), "prompt_berbeda"),
        (in_context(pricing_version="tarif-lama"), "tarif_berbeda"),
        (in_context(body_sha256="0" * 64), "konteks_berbeda"),
        (in_context(delivery="tidak_dikirim", processed="tidak"), "tidak_terbukti_diproses"),
        (in_context(delivery="tidak_pasti", processed="tidak_pasti"), "tidak_terbukti_diproses"),
    ],
)
def test_l1_one_wrong_or_missing_fact_removes_the_pair(tmp_path, copied, server, change, reason):
    journal(copied, change)
    with pytest.raises(TrialPostponed, match=f"{reason} 10"):
        judge(tmp_path, copied, "crisis", V2, server)


def test_l1_the_run_mode_must_match_the_design(tmp_path, copied, server):
    store = open_store(next((copied / "runs").iterdir()), FakeClock())
    manifest = store.manifest()
    body = manifest.model_copy(update={"config": manifest.config.model_copy(update={"mode": "fixture"})})
    store._db.execute("UPDATE meta SET value = ? WHERE key = 'manifest'", (body.model_dump_json(),))
    store.close()
    with pytest.raises(TrialPostponed, match="mode_berbeda 10"):
        judge(tmp_path, copied, "crisis", V2, server)


def test_l1_reading_the_journal_repeats_the_check(tmp_path, recorded):
    path, design = create_trial(
        tmp_path / "trials", recorded, "routine", V2, "aturan", FakeClock(), 5, 200_000, allow_paid=True
    )
    desk = _Desk(path, design, FakeClock(), None)
    run = next((recorded / "runs").iterdir())
    store = open_store(run, FakeClock())
    sample = Sample(run=run.name, day=1, agent_id="h01", category="routine")
    answer = desk.ask(design.comparator, sample, store, state_at_decision(store, 1).observations["h01"])
    assert (answer.outcome, answer.reason, answer.valid, answer.cost_ae) == (
        "rekaman_tidak_cocok", "prompt_berbeda", False, 0,
    )
    assert desk.ledger is None
    store.close()
    desk.close()


def test_l1_a_matching_side_may_still_be_compared_with_a_paid_one(tmp_path, recorded, server):
    server.by_model = {PRO: completion(cost=0.001608)}
    access = access_for(tmp_path, server)
    _, (evidence, _, rows) = trial(
        tmp_path, recorded, "crisis", V2, PRO, access=access, pairs=5, cap_ae=200_000, allow_paid=True
    )
    assert {body["model"] for _, body, _ in server.posts} == {PRO} and len(server.posts) == 10
    assert {(r["comparator_origin"], r["candidate_origin"]) for r in rows} == {("rekaman", "baru")}
    assert [e.complete for e in evidence] == [5, 5]

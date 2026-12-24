from decimal import Decimal

import pytest
from pydantic import SecretStr

from first_commit.cli import main
from first_commit.contracts import choose, personal_trust, public_record, snapshot_hash
from first_commit.hiring import create_hiring_design, render_contract, render_tenders, render_trust, run_hiring
from first_commit.live import LiveAccess, LiveNotReady
from first_commit.models import ConsultantSpec, Observation, RunConfig, Tally, Usage
from first_commit.providers import DeliveryTimeout, Reply
from first_commit.reducer import ReducerError, initial_state, reduce
from first_commit.replay import replay
from first_commit.report import build_report
from first_commit.runs import create_run
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from helpers import FakeClock, make_engine, reopen

GOOD = ConsultantSpec(ask=3, policy="planner")


def world(path=":memory:", hiring="trust", **consultants):
    return make_engine(
        path,
        scenario="pasar_fajar_ketat",
        hiring=hiring,
        consultants=consultants or {"h06": GOOD},
        strategy="planned",
        energy_ae=1_500_000,
    )


def of(engine, kind, **match):
    return [
        e
        for e in engine.store.events()
        if e.kind == kind and all(e.payload.get(k) == v for k, v in match.items())
    ]


def results(engine):
    return [e.payload["result"] for e in of(engine, "contract_settled")]


def test_contract_walks_through_every_step_and_pays_after_proof():
    engine = world()
    engine.run_until(13)
    tender = of(engine, "tender_opened", employer="h01")[0]
    contract_id = tender.payload["contract_id"]
    seen = of(engine, "observation_frozen", agent_id="h01", day=11)[0]
    assert tender.payload["snapshot_hash"] == snapshot_hash(Observation.model_validate(seen.payload))
    steps = [e for e in engine.store.events() if e.payload.get("contract_id") == contract_id]
    kinds = [e.kind for e in steps if e.kind != "decision_made"]
    assert kinds == ["tender_opened", "bid_placed", "contract_accepted", "contract_delivered", "contract_settled"]
    settled = steps[-1]
    assert (settled.day, settled.payload["result"], settled.payload["days_met"]) == (13, "paid", 3)
    adopted = of(engine, "decision_made", contract_id=contract_id)[0].payload
    assert (adopted["advisor_id"], adopted["source"], adopted["applied_action"]) == ("h06", "fixture", "set_plan")
    text = render_contract(engine.manifest, engine.store.events(), contract_id)
    assert "3 ₡ dikunci" in text and "dibayar, 3 ₡ ke Tirta" in text


def test_t06_3_credits_and_escrow_are_conserved_and_never_become_energy():
    engine = world(h06=GOOD, h07=ConsultantSpec(ask=1, policy="baseline"))
    engine.run_until()
    state, locked = initial_state(engine.manifest), 0
    for event in engine.store.events():
        state = reduce(state, [event])
        escrow = sum(c.escrow for c in state.contracts.values())
        locked = max(locked, escrow)
        assert sum(a.credits for a in state.agents.values()) + escrow == 1000
    assert locked > 0 and "paid" in results(engine)
    report = build_report(engine.manifest, engine.store.events())
    assert {a["agent_id"]: a["credits"] for a in report["agents"]} == {
        k: a.credits for k, a in engine.state.agents.items()
    }
    attempts = engine.ledger.statement()["attempts"]
    owners = {a["owner_id"].split("/")[1] for a in attempts}
    assert owners <= {"h06", "h07"}
    assert engine.ledger.available("run", "run") == 1_500_000 - sum(a["actual_ae"] for a in attempts)


def test_t06_1_silent_consultant_expires_and_refunds_exactly_once(tmp_path):
    engine = world(tmp_path / "world.sqlite", h06=ConsultantSpec(ask=3, policy="planner", delivers=False))
    engine.run_until(11)
    waiting = engine.state.contracts["h01-c0011"]
    assert (waiting.status, waiting.escrow, waiting.consultant) == ("accepted", 3, "h06")
    engine.close()
    engine = reopen(tmp_path / "world.sqlite")
    engine.run_until(12)
    settled = of(engine, "contract_settled", employer="h01")
    assert [(e.day, e.payload["result"], e.payload["paid_to"], e.payload["amount"]) for e in settled] == [
        (12, "expired", "h01", 3)
    ]
    assert engine.ledger.statement()["attempts"] == []
    record = public_record(engine.state, "h06", "crisis")
    assert record["timeliness"] < 0.5 and record["n"] == 0
    again = settled[0].model_copy(update={"seq": engine.state.log_seq + 1, "event_id": "ganda"})
    with pytest.raises(ReducerError, match="tidak berstatus"):
        reduce(engine.state, [again])
    engine.close()


def test_t06_1_duplicate_delivery_or_unproven_payment_is_rejected():
    engine = world()
    engine.run_until(11)
    delivered = of(engine, "contract_delivered")[0]
    seq = engine.state.log_seq + 1
    with pytest.raises(ReducerError, match="tidak berstatus accepted"):
        reduce(engine.state, [delivered.model_copy(update={"seq": seq, "event_id": "ganda"})])
    contract = engine.state.contracts[delivered.payload["contract_id"]]
    fake = delivered.model_copy(
        update={
            "seq": seq,
            "event_id": "palsu",
            "kind": "contract_settled",
            "payload": {
                "contract_id": contract.contract_id,
                "result": "paid",
                "amount": contract.escrow,
                "paid_to": contract.consultant,
            },
        }
    )
    with pytest.raises(ReducerError, match="tanpa bukti"):
        reduce(engine.state, [fake])


def test_t06_2_promises_do_not_move_the_public_record():
    loud = ConsultantSpec(ask=3, policy="planner", claim="Saya konsultan terbaik! Percayalah! " * 20)
    quiet, noisy = world(h06=GOOD), world(h06=loud)
    for engine in (quiet, noisy):
        engine.run_until()
    assert public_record(quiet.state, "h06", "crisis") == public_record(noisy.state, "h06", "crisis")
    state = initial_state(noisy.manifest)
    for event in noisy.store.events():
        before = state.trust
        state = reduce(state, [event])
        if event.kind == "bid_placed":
            assert state.trust == before


def remembered(**clients):
    state = world().state
    state.trust = {"h07": {"crisis": {k: Tally(**v) for k, v in clients.items()}}}
    return state


def perfect(n):
    return {"verified": n, "success": n, "due": n, "on_time": n}


def test_t06_2_newcomer_can_win_a_small_tender_against_a_veteran():
    state = remembered(h02=perfect(3), h03=perfect(3))
    winner, detail = choose(state, "h01", "crisis", {"h06": 1, "h07": 18}, "trust")
    assert winner == "h06" and detail["appraisals"]["h06"]["n"] == 0
    assert choose(state, "h01", "crisis", {"h06": 3, "h07": 3}, "trust")[0] == "h07"


def test_repeated_deals_with_one_partner_have_limited_weight():
    friend = public_record(remembered(h02=perfect(50)), "h07", "crisis")
    market = public_record(remembered(h02=perfect(3), h03=perfect(3)), "h07", "crisis")
    assert friend["competence"] == pytest.approx(4 / 5)
    assert market["competence"] == pytest.approx(7 / 8)
    assert (friend["n"], friend["clients"]) == (50, 1)


def test_personal_trust_can_differ_from_the_public_record():
    state = remembered(h01={"verified": 3, "due": 3, "on_time": 3}, h02=perfect(3), h03=perfect(3))
    assert personal_trust(state, "h01", "h07", "crisis") == (pytest.approx(1 / 5), 3)
    assert personal_trust(state, "h02", "h07", "crisis") == (pytest.approx(4 / 5), 3)
    assert choose(state, "h01", "crisis", {"h06": 3, "h07": 3}, "trust")[0] == "h06"
    assert choose(state, "h04", "crisis", {"h06": 3, "h07": 3}, "trust")[0] == "h07"
    assert choose(state, "h01", "crisis", {"h06": 3, "h07": 2}, "cheapest")[0] == "h07"


@pytest.mark.parametrize(
    ("outcome", "closed"), [("refused", True), ("filtered", True), ("unavailable", False)]
)
def test_t06_4_provider_refusal_or_outage_never_hurts_reputation(outcome, closed):
    engine = world(h06=GOOD, h07=ConsultantSpec(ask=4, policy="planner"))
    asked = []

    def answer(attempt_id, obs):
        asked.append(attempt_id)
        if outcome == "unavailable":
            raise DeliveryTimeout
        return Reply(outcome=outcome, usage=Usage(input_tokens=800))

    engine.cortex.advisors["h06"].provider.transport.send = answer
    engine.cortex.advisors["h07"].provider.transport.send = lambda *_: pytest.fail("dialihkan ke konsultan lain")
    engine.run_until(11)
    settled = of(engine, "contract_settled")
    assert {e.payload["result"] for e in settled} == {"void"}
    assert all(e.payload["paid_to"] == e.payload["employer"] for e in settled)
    assert engine.state.trust == {} and engine.state.contracts == {}
    assert len(asked) == len(settled) == len(set(asked))
    decision = of(engine, "decision_made", decision_id="h01-k0011")[0].payload
    assert (decision["outcome"], decision["closed"]) == (outcome, closed)
    assert decision["applied_action"] in ("continue_plan", "fallback")


def test_answer_for_another_snapshot_is_a_breach_and_is_not_used():
    engine = world(h06=ConsultantSpec(ask=3, policy="planner", honest=False))
    engine.run_until(11)
    assert set(results(engine)) == {"breach"}
    decision = of(engine, "decision_made", decision_id="h01-k0011")[0].payload
    assert (decision["outcome"], decision["reason"]) == ("invalid", "snapshot_tidak_cocok")
    assert decision["plan"]["origin"] != "fixture"
    record = public_record(engine.state, "h06", "crisis")
    assert record["integrity"] < 0.5 and record["n"] == 0
    replay(engine.store)


def test_failed_contract_is_refunded_and_the_plan_is_reviewed():
    engine = world(h06=ConsultantSpec(ask=3, policy="idle"))
    engine.run_until()
    failed = of(engine, "contract_settled", result="refunded")[0]
    client = failed.payload["employer"]
    review = of(engine, "decision_made", actor_id=client, decision_id=f"{client}-k{failed.day + 1:04d}")
    assert "contract_failed" in review[0].payload["triggers"]


def test_tender_without_affordable_bids_falls_back_to_own_decision():
    engine = world(h06=ConsultantSpec(ask=99, policy="planner"))
    engine.run_until(11)
    assert set(results(engine)) == {"no_bid"}
    assert of(engine, "decision_made", decision_id="h01-k0011")[0].payload["source"] == "rule"


def test_contract_worlds_replay_and_survive_restart(tmp_path):
    whole = world(h06=GOOD, h07=ConsultantSpec(ask=1, policy="baseline"))
    whole.run_until()
    replay(whole.store)
    replay(whole.store, from_day=12)
    part = world(tmp_path / "world.sqlite", h06=GOOD, h07=ConsultantSpec(ask=1, policy="baseline"))
    part.run_until(12)
    part.close()
    part = reopen(tmp_path / "world.sqlite")
    part.run_until()
    assert part.store.events() == whole.store.events()
    part.close()
    graph = render_trust(whole.manifest, whole.state)
    assert "flowchart LR" in graph and "-->" in graph
    assert "Kepercayaan" in render_tenders(whole.manifest, whole.store.events())


def test_live_mode_does_not_offer_consultants_yet(tmp_path):
    settings = Settings(
        model="gpt-6-luna", live=True, cycle_cap_usd=Decimal(1), api_key=SecretStr("sk-cos-uji")
    )
    config = RunConfig(
        mode="live", model_id="gpt-6-luna", api_agents=["h01"], hiring="trust", consultants={"h06": GOOD}
    )
    access = LiveAccess(settings, None, tmp_path / "private" / "billing.sqlite")
    with pytest.raises(LiveNotReady, match="konsultan"):
        create_run(tmp_path / "runs", load_scenario("pasar_fajar"), config, [], FakeClock(), access)


def test_comparison_writes_history_and_directed_trust(tmp_path, capsys, monkeypatch):
    path, _ = create_hiring_design(tmp_path / "experiments", ["pasar_fajar_ketat"], [42], FakeClock())
    rows = run_hiring(path, FakeClock(), log=lambda _: None)
    assert [r["way"] for r in rows] == ["mandiri", "jasa", "termurah"]
    assert rows[0]["cost_ae"] == rows[0]["contracts"] == 0
    assert rows[1]["credits_paid"] > rows[2]["credits_paid"] > 0
    tender = (path / "tender.md").read_text(encoding="utf-8")
    assert "Satu kontrak yang dibayar" in tender and "Alasan: nilai harapan" in tender
    assert "bukan mutu model" in (path / "decision.md").read_text(encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    runs = path / "runs"
    name = next(p.name for p in runs.iterdir() if p.name.endswith("jasa"))
    assert main(["contracts", "--runs-dir", str(runs), "--run", name]) == 0
    assert "dibayar" in capsys.readouterr().out
    assert main(["contracts", "--runs-dir", str(runs), "--run", name, "--id", "h01-c0011"]) == 0
    assert "membuka tender" in capsys.readouterr().out

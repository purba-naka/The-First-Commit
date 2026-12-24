import re
import shutil
from pathlib import Path

import pytest

import first_commit
from first_commit.aether import Ledger
from first_commit.gateway import Gateway
from first_commit.models import FixtureResponse, Usage
from first_commit.providers.fixture import FixtureTransport
from first_commit.replay import replay
from helpers import make_engine, reopen

PLAN = {"action": "set_plan", "valid_days": 7, "buy": {"item": "water", "qty_per_day": 1, "price": 1}}


def response(day=1, agent="h01", outcome="ok", **extra):
    return FixtureResponse(day=day, agent_id=agent, outcome=outcome, decision=PLAN, **extra)


def record(engine, decision_id):
    found = {}
    for e in engine.store.events():
        if e.payload.get("decision_id") == decision_id and e.kind in ("decision_made", "attempt_recorded"):
            found[e.kind] = e.payload
    return found["decision_made"], found.get("attempt_recorded")


def test_refused_decision_costs_80_of_500_and_is_not_resent():
    engine = make_engine(fixtures=[response(outcome="refused", usage=Usage(input_tokens=800))])
    engine.run_until()
    made, attempt = record(engine, "h01-k0001")
    assert (made["outcome"], made["applied_action"], made["cost_ae"]) == ("refused", "fallback", 80)
    assert (attempt["reserved_ae"], attempt["cost_ae"], attempt["billing_status"]) == (500, 80, "settled")
    assert engine.ledger.available("run", "run") == 41_666 - 80
    assert len(engine.ledger.statement()["attempts"]) == 1
    assert engine.ledger.audit() == []
    replay(engine.store)


@pytest.mark.parametrize(
    ("extra", "status", "cost", "available", "stopped"),
    [
        ({"outcome": "unavailable"}, "unknown", None, 41_166, None),
        ({"outcome": "unavailable", "sent": False}, "released", 0, 41_666, None),
        ({"outcome": "rate_limited"}, "settled", 0, 41_666, None),
        ({"outcome": "ok", "usage": None}, "unknown", None, 41_166, "anomali metering_missing"),
        ({"outcome": "unknown", "usage": None}, "unknown", None, 41_166, None),
        ({"outcome": "filtered"}, "settled", 385, 41_281, None),
    ],
)
def test_each_failure_leaves_a_reconcilable_ledger(extra, status, cost, available, stopped):
    engine = make_engine(fixtures=[response(**extra)])
    engine.run_until(3)
    _, attempt = record(engine, "h01-k0001")
    assert (attempt["billing_status"], attempt["cost_ae"]) == (status, cost)
    assert engine.ledger.available("run", "run") == available
    assert engine.ledger.stop_reason == stopped
    assert engine.ledger.audit() == []


def test_local_block_never_reaches_the_ledger():
    engine = make_engine(fixtures=[response(outcome="local_block")])
    engine.run_until(1)
    made, attempt = record(engine, "h01-k0001")
    assert made["outcome"] == "local_block" and made["closed"] and attempt is None
    assert engine.ledger.statement()["attempts"] == []


def test_anomaly_stops_paid_decisions_but_the_market_continues():
    fixtures = [response(outcome="ok", usage=Usage(input_tokens=1000, output_tokens=600)), response(day=11, agent="h02")]
    engine = make_engine(fixtures=fixtures)
    assert engine.run_until() == "finished"
    made, attempt = record(engine, "h02-k0011")
    assert (made["outcome"], made["reason"], made["closed"]) == ("budget_denied", "stop_paid", False)
    assert attempt is None
    assert engine.state.score == 300


def test_longest_waiting_agent_is_served_first_when_energy_is_scarce():
    everyone = [response(day=day, agent=f"h{i:02d}") for day in (1, 2) for i in range(1, 11)]
    engine = make_engine(fixtures=everyone, energy_ae=5000)
    engine.ledger.stop_paid("uji")
    engine.run_until(1)
    assert {a.waiting_since for a in engine.state.agents.values()} == {1}
    engine.state.agents["h07"].waiting_since = None
    engine.state.agents["h03"].waiting_since = 2
    engine.ledger.allow_paid()
    engine.run_until(2)
    order = [a["decision_id"][:3] for a in engine.ledger.statement()["attempts"]]
    assert order == ["h01", "h02", "h04", "h05", "h06", "h08", "h09", "h10", "h03", "h07"]
    assert {a.waiting_since for a in engine.state.agents.values()} == {None}


def test_energy_limit_denies_without_sending():
    engine = make_engine(fixtures=[response()], energy_ae=4990)
    engine.run_until(1)
    made, _ = record(engine, "h01-k0001")
    assert (made["outcome"], made["reason"], made["applied_action"]) == ("budget_denied", "saldo_agent", "fallback")
    assert engine.ledger.statement()["attempts"] == []


def test_restored_world_snapshot_does_not_refund_or_resend(tmp_path):
    path = tmp_path / "world.sqlite"
    engine = make_engine(path, fixtures=[response(day=11)])
    engine.run_until(10)
    engine.store.close()
    shutil.copy(path, tmp_path / "lama.sqlite")
    engine = reopen(path)
    engine.run_until(11)
    assert engine.ledger.available("run", "run") == 41_666 - 385
    engine.close()

    shutil.copy(tmp_path / "lama.sqlite", path)
    restored = reopen(path)
    restored.cortex.provider.transport.send = lambda *_: pytest.fail("attempt lama dikirim ulang")
    assert restored.state.day == 10
    restored.run_until(11)
    made, attempt = record(restored, "h01-k0011")
    assert (made["outcome"], attempt["billing_status"], attempt["cost_ae"]) == ("unknown", "settled", 385)
    assert restored.ledger.available("run", "run") == 41_666 - 385
    restored.close()


def test_speed_does_not_create_energy():
    results = []
    for pace in (0.0, 600.0, 6.0):
        engine = make_engine(fixtures=[response(day=11, agent=f"h{i:02d}") for i in range(1, 11)], seconds_per_day=pace)
        engine.run_until()
        results.append((engine.ledger.available("run", "run"), engine.store.events()))
    assert results[0] == results[1] == results[2]


def test_request_is_marked_sent_before_it_leaves():
    engine = make_engine(fixtures=[response()])
    transport = engine.cortex.provider.transport
    original, seen = transport.send, []

    def spy(attempt_id, obs):
        seen.append(engine.ledger.attempt(attempt_id)["status"])
        return original(attempt_id, obs)

    transport.send = spy
    engine.run_until(1)
    assert seen == ["sent"]


def test_gateway_is_the_only_sender_and_rejects_mixed_books():
    root = Path(first_commit.__file__).parent
    senders = [p.name for p in root.rglob("*.py") if re.search(r"\.send\(", p.read_text(encoding="utf-8"))]
    assert senders == ["gateway.py"]
    live = Ledger(":memory:", "live")
    with pytest.raises(ValueError, match="tidak boleh memakai ledger live"):
        Gateway(FixtureTransport([]), live, make_engine().manifest)

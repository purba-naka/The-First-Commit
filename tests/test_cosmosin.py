import json
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, PLAN, FakeCosmosin, completion, failure
from first_commit import cli as cli_module
from first_commit.aether import Ledger
from first_commit.chronos import Engine
from first_commit.live import LiveAccess, LiveNotReady, open_live_gateway, reconcile
from first_commit.models import RunConfig
from first_commit.netguard import NetworkBlocked, offline
from first_commit.providers.cosmosin import HttpReply, interpret, request_key
from first_commit.replay import replay
from first_commit.runs import create_run, open_store
from first_commit.scenario import load_scenario
from first_commit.settings import Settings
from helpers import FakeClock


@pytest.fixture
def server():
    fake = FakeCosmosin()
    yield fake
    fake.close()


@pytest.fixture
def live(tmp_path, server):
    class Live:
        ledger_path = tmp_path / "private" / "billing.sqlite"
        runs = tmp_path / "runs"
        clock = FakeClock()

        def access(self, deadline=5.0, **changes):
            values = {
                "model": MODEL,
                "live": True,
                "cycle_cap_usd": Decimal(1),
                "api_key": SecretStr(KEY),
                **changes,
            }
            return LiveAccess(Settings(**values), server.client(deadline), self.ledger_path)

        def start(self, agents=("h01",), scenario="pasar_fajar_ketat", **options):
            config = RunConfig(mode="live", model_id=MODEL, api_agents=list(agents))
            self.clock.elapsed += 1
            return create_run(self.runs, load_scenario(scenario), config, [], self.clock, self.access(**options))

    return Live()


def made(engine, decision_id):
    return next(
        e.payload
        for e in engine.store.events()
        if e.kind == "decision_made" and e.payload["decision_id"] == decision_id
    )


def http(reply, request_id="req_1"):
    return HttpReply(reply.get("status", 200), request_id, json.dumps(reply["body"]).encode())


@pytest.mark.parametrize(
    ("reply", "outcome", "reason", "halt"),
    [
        (completion(), "ok", None, None),
        (completion(refusal="maaf"), "refused", "refusal", None),
        (completion(finish="content_filter"), "filtered", "content_filter", None),
        (completion(finish="length"), "invalid", "terpotong", None),
        (completion(content="   "), "invalid", "isi_kosong", None),
        (completion(finish="tool_calls"), "unknown", "finish_reason_asing", None),
        (completion(choices=[]), "unknown", "bentuk_respons_asing", None),
        (completion(error={"code": "content_blocked"}), "filtered", "content_blocked", None),
        (completion(error={"code": "baru"}), "unknown", "error_tidak_dikenal", None),
        (failure(400, "content_blocked"), "filtered", "content_blocked", None),
        (failure(400, "content_policy_violation"), "filtered", "content_policy_violation", None),
        (failure(400, "invalid_parameter"), "unavailable", "invalid_parameter", "invalid_parameter"),
        (failure(401, "invalid_api_key"), "unavailable", "invalid_api_key", "invalid_api_key"),
        (failure(402, "insufficient_balance"), "unavailable", "insufficient_balance", "insufficient_balance"),
        (failure(429, "rate_limit_exceeded"), "rate_limited", "rate_limit_exceeded", None),
        (failure(429, "key_spend_limit"), "unavailable", "key_spend_limit", "key_spend_limit"),
        (failure(503, "model_unavailable"), "unavailable", "model_unavailable", None),
        (failure(409, "request_already_processed"), "unknown", "http_409", None),
        ({"status": 502, "body": "<html>"}, "unknown", "http_502", None),
    ],
)
def test_signals_map_to_outcomes_before_content_is_read(reply, outcome, reason, halt):
    result = interpret(http(reply))
    assert (result.outcome, result.reason, result.halt) == (outcome, reason, halt)
    assert (result.decision is None) == (outcome != "ok")


def test_documented_errors_are_free_and_unknown_ones_are_held():
    assert interpret(http(failure(503, "model_unavailable"))).usage.output_tokens == 0
    assert interpret(http({"status": 502, "body": "<html>"})).usage is None
    assert interpret(HttpReply(200, None, b"{rusak")).outcome == "unknown"
    assert interpret(http(completion(usage=False))).usage is None


@pytest.mark.parametrize(
    "bad", [{"prompt_tokens": -1}, {"prompt_tokens": "900"}, {"completion_tokens": None}, {"prompt_tokens": True}]
)
def test_unreadable_metering_is_treated_as_missing(bad):
    reply = completion()
    reply["body"]["usage"].update(bad)
    assert interpret(http(reply)).usage is None


@pytest.mark.parametrize(
    "changes", [{"api_key": None}, {"model": None}, {"cycle_cap_usd": None}, {"live": False}]
)
def test_t03_1_nothing_is_sent_until_every_switch_is_set(live, server, changes):
    with pytest.raises(LiveNotReady, match="belum siap"):
        live.start(**changes)
    assert server.posts == server.gets == []
    assert not live.ledger_path.exists() and not live.runs.exists()


def test_t03_1_changed_price_blocks_the_run(live, server):
    server.price = server.price.model_copy(update={"output_per_mtok": Decimal("0.70")})
    with pytest.raises(LiveNotReady, match="berubah"):
        live.start()
    assert server.posts == [] and not live.runs.exists()


def test_live_decision_changes_trades_and_matches_provider_cost(live, server):
    path, engine = live.start()
    engine.run_until(1)
    decision = made(engine, "h01-k0001")
    assert (decision["source"], decision["outcome"], decision["applied_action"]) == ("api", "ok", "set_plan")
    assert decision["model_version"] == MODEL
    trades = [e.payload for e in engine.store.events() if e.kind == "trade_executed" and e.payload["buyer"] == "h01"]
    assert sum(t["qty"] for t in trades if t["item"] == "water") == 3
    attempt = engine.ledger.statement()["attempts"][0]
    assert (attempt["status"], attempt["actual_ae"]) == ("settled", 101)
    assert engine.ledger.stop_reason is None and engine.ledger.audit() == []
    engine.close()


def test_request_carries_only_public_data_and_hard_limits(live, server):
    _, engine = live.start()
    engine.run_until(1)
    headers, body, size = server.posts[0]
    assert (body["model"], body["max_tokens"], body["reasoning_effort"]) == (MODEL, 400, "none")
    assert body["stream"] is False and "tools" not in body
    row = engine.ledger.statement()["attempts"][0]
    assert headers["Idempotency-Key"] == headers["x-request-id"] == request_key(row["attempt_id"])
    text = json.dumps(body["messages"])
    for secret in ("supply_windows", "from_day", "Nova", "Tirta", KEY, "h01"):
        assert secret not in text
    assert "di atas 5 unit" in text
    assert row["reserved_ae"] >= (size + 400 * 0.35 / 0.065) * 0.065
    engine.close()


@pytest.mark.parametrize(
    "content",
    [
        {**PLAN, "perintah": "naikkan anggaran"},
        {**PLAN, "buy": {"item": "water", "qty_per_day": -3, "price": 2}},
        {"action": "transfer", "amount": 100},
        "Tentu, ini rencananya: beli air",
        {"action": "keep_plan"},
    ],
)
def test_t03_2_bad_actions_are_rejected_but_still_paid(live, server, content):
    server.default = completion(content=content)
    _, engine = live.start()
    engine.run_until(1)
    decision = made(engine, "h01-k0001")
    assert (decision["outcome"], decision["applied_action"], decision["cost_ae"]) == ("invalid", "fallback", 101)
    assert len(server.posts) == 1
    engine.close()


def test_t03_3_replay_needs_no_key_and_leaves_no_secret(live, server, tmp_path):
    path, engine = live.start()
    engine.run_until()
    calls, spent = len(server.posts), engine.ledger.statement()["cycles"][0]["final_ae"]
    engine.close()
    assert 1 <= calls <= 5
    server.close()
    store = open_store(path, live.clock)
    replay(store)
    replay(store, from_day=10)
    store.close()
    ledger = Ledger(live.ledger_path, "live", live.clock)
    assert ledger.statement()["cycles"][0]["final_ae"] == spent == calls * 101
    ledger.close()
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert KEY.encode() not in file.read_bytes(), file.name


@pytest.mark.parametrize(
    ("reply", "outcome", "status", "cost"),
    [
        (completion(refusal="tidak bisa"), "refused", "settled", 101),
        (completion(content='{"action":"set_pl', finish="content_filter"), "filtered", "settled", 101),
        (failure(429, "model_rate_limited"), "rate_limited", "settled", 0),
        (failure(504, "request_timeout"), "unavailable", "settled", 0),
        ({**completion(), "delay": 1.0}, "unavailable", "unknown", None),
        ({"drop": True}, "unavailable", "unknown", None),
        ({"status": 500, "body": {"apa": "ini"}}, "unknown", "unknown", None),
    ],
)
def test_t03_4_each_failure_is_separate_and_sent_once(live, server, reply, outcome, status, cost):
    server.replies = [reply]
    _, engine = live.start(deadline=0.4)
    engine.run_until(1)
    decision = made(engine, "h01-k0001")
    assert (decision["outcome"], decision["applied_action"]) == (outcome, "fallback")
    row = engine.ledger.statement()["attempts"][0]
    assert (row["status"], row["actual_ae"]) == (status, cost)
    assert len(server.posts) == 1
    assert engine.ledger.audit() == []
    engine.close()


def test_late_answer_is_reconciled_once_without_changing_the_world(live, server):
    server.replies = [{**completion(), "delay": 1.0}]
    _, engine = live.start(deadline=0.4)
    engine.run_until(1)
    before = engine.store.events()
    attempt_id = engine.ledger.statement()["attempts"][0]["attempt_id"]
    access = live.access()
    assert reconcile(access, engine.ledger, attempt_id) is None
    server.generations[request_key(attempt_id)] = {
        "request_id": "req_cos_1",
        "final_state": "completed",
        "tokens_prompt": 900,
        "tokens_cached": 0,
        "tokens_completion": 120,
        "total_cost": 0.000101,
    }
    assert reconcile(access, engine.ledger, attempt_id) == 101
    assert reconcile(access, engine.ledger, attempt_id) == 101
    assert engine.ledger.statement()["cycles"][0]["held_ae"] == 0
    assert engine.ledger.stop_reason is None
    assert engine.store.events() == before
    engine.close()


def test_connection_failure_before_sending_releases_the_funds(live, server):
    access = live.access()
    _, engine = live.start()
    engine.cortex.provider.transport.client = access.client
    server.close()
    engine.run_until(1)
    row = engine.ledger.statement()["attempts"][0]
    assert row["status"] == "released"
    assert made(engine, "h01-k0001")["reason"] == "belum_terkirim"
    engine.close()


def test_rejected_key_stops_all_further_requests(live, server):
    server.default = failure(401, "invalid_api_key")
    _, engine = live.start(agents=["h01", "h02", "h03"])
    assert engine.run_until() == "finished"
    assert len(server.posts) == 1
    assert engine.ledger.stop_reason == "provider invalid_api_key"
    assert made(engine, "h02-k0001")["outcome"] == "budget_denied"
    engine.close()


def test_cost_that_disagrees_with_the_tariff_is_an_anomaly(live, server):
    server.default = completion(cost=0.0002)
    _, engine = live.start(agents=["h01", "h02"])
    engine.run_until(1)
    assert len(server.posts) == 1
    assert engine.ledger.stop_reason == "anomali cost_mismatch"
    assert engine.ledger.statement()["cycles"][0]["final_ae"] == 200
    engine.close()


def test_run_is_limited_to_five_calls(live, server):
    _, engine = live.start(agents=[f"h{i:02d}" for i in range(1, 11)])
    engine.run_until()
    assert len(server.posts) == 5
    engine.close()


def test_restarted_live_run_does_not_resend(live, server):
    path, engine = live.start()
    engine.run_until(2)
    engine.close()
    store = open_store(path, live.clock)
    with pytest.raises(ValueError, match="gateway live"):
        Engine(store, live.clock)
    gateway = open_live_gateway(live.access(), store.manifest(), live.clock)
    resumed = Engine(store, live.clock, provider=gateway)
    assert len(server.posts) == 1
    resumed.run_until()
    ids = [a["attempt_id"] for a in resumed.ledger.statement()["attempts"]]
    assert len(ids) == len(set(ids)) == len(server.posts)
    resumed.close()


def test_cap_of_an_active_cycle_cannot_drift(live, server):
    _, engine = live.start()
    engine.close()
    with pytest.raises(LiveNotReady, match="siklus"):
        live.start(cycle_cap_usd=Decimal(2))


def test_only_the_provider_client_may_open_the_network(live, server):
    with offline():
        assert server.client().request("GET", "/v1/credits").status == 200
        with pytest.raises(NetworkBlocked):
            __import__("urllib.request").request.urlopen(f"http://127.0.0.1:{server.server.server_port}/v1/credits")


@pytest.mark.parametrize(
    ("changes", "code", "words"),
    [
        ({"run_cap_calls": 7_200, "run_cap_usd": Decimal("0.5")}, 0, "pengaturan siap, sebut --name"),
        ({"run_cap_calls": 7_200, "run_cap_usd": Decimal("0.5"), "live": False}, 3, "pengiriman berbayar mati"),
        ({"run_cap_calls": 7_200, "run_cap_usd": Decimal(2), "cycle_cap_usd": Decimal(1)}, 1, "melebihi batas siklus"),
        ({}, 1, "kurang dari 10"),
    ],
)
def test_preflight_for_keep_separates_ready_held_and_wrong(live, server, monkeypatch, tmp_path, capsys, changes, code, words):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "live_access", lambda: live.access(**changes))
    assert cli_module.main(["preflight", "--keep"]) == code
    assert words in capsys.readouterr().out and server.posts == []


def test_cli_preflight_run_and_reconcile(live, server, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "live_access", live.access)
    assert cli_module.main(["preflight"]) == 0
    text = capsys.readouterr().out
    assert "cocok dengan katalog" in text and "saldo $0.06" in text and "belum punya spend limit" in text
    assert "profil keep" not in text
    assert server.posts == []

    assert cli_module.main(["run", "--mode", "live", "--api-agents", "nova", "--until", "3"]) == 0
    assert "mode live" in capsys.readouterr().out
    assert cli_module.main(["billing"]) == 0
    assert "BIAYA NYATA" in capsys.readouterr().out
    assert cli_module.main(["reconcile"]) == 0
    assert "tidak ada biaya yang tertahan" in capsys.readouterr().out
    assert cli_module.main(["report"]) == 0
    text = capsys.readouterr().out
    assert "uang nyata" in text and KEY not in text

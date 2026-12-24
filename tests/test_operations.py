import json
import logging
import sqlite3
import subprocess
import sys
import threading
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit import cli as cli_module
from first_commit.aether import Ledger, LedgerError, cost_alarms
from first_commit.backup import BackupRejected, check_backup, create_backup, readiness, restore_backup
from first_commit.cli import main
from first_commit.live import LiveAccess, LiveNotReady, open_live_gateway
from first_commit.load import load_test
from first_commit.models import RunConfig
from first_commit.replay import replay
from first_commit.report import render_statement
from first_commit.runs import create_run, open_store, reopen
from first_commit.scenario import load_scenario
from first_commit.service import (
    GatewayHost,
    GatewayMissing,
    GatewayRefused,
    RemoteAccess,
    close_log,
    open_log,
    serve,
)
from first_commit.settings import Settings, load_settings
from helpers import FakeClock


class Desk:
    def __init__(self, root, server):
        self.root, self.server, self.clock = root, server, FakeClock()
        self.ledger_path, self.runs, self.door = root / "private" / "billing.sqlite", root / "runs", root / "pintu.json"

    def access(self, **changes):
        values = {"model": MODEL, "live": True, "cycle_cap_usd": Decimal(1), "api_key": SecretStr(KEY), **changes}
        return LiveAccess(Settings(**values), self.server.client(), self.ledger_path)

    def start(self, access=None, name="asli", until=None, agents=("h01",)):
        config = RunConfig(mode="live", model_id=MODEL, api_agents=list(agents))
        scenario = load_scenario("pasar_fajar_ketat")
        path, engine = create_run(self.runs, scenario, config, [], self.clock, access or self.access(), name)
        engine.run_until(until)
        return path, engine

    def ledger(self):
        return Ledger(self.ledger_path, "live", self.clock)

    def open_gateway(self):
        log = open_log(self.root / "log" / "gateway.log")
        ready = threading.Event()
        host = GatewayHost(self.access(), self.clock, log)
        thread = threading.Thread(
            target=serve, args=(host, self.door, lambda address: ready.set(), True), daemon=True
        )
        thread.start()
        assert ready.wait(10)
        return thread, log


@pytest.fixture
def desk(tmp_path):
    server = FakeCosmosin()
    yield Desk(tmp_path, server)
    server.close()


def test_engine_without_key_gets_the_same_world_through_the_gateway(desk):
    direct, engine = desk.start(name="langsung", until=12)
    whole = [e.model_copy(update={"world_id": "x"}) for e in engine.store.events()]
    engine.close()
    thread, log = desk.open_gateway()
    access = RemoteAccess(desk.door)
    assert access.settings.model == MODEL and not hasattr(access.settings, "api_key")
    path, engine = desk.start(access, "lewat", until=12)
    assert [e.model_copy(update={"world_id": "x"}) for e in engine.store.events()] == whole
    replay(engine.store)
    engine.close()
    with pytest.raises(GatewayRefused, match="belum dibuka"):
        access.ask("lost", run_id="lewat", mind="rencana", decision_id="h01-k0001")
    with pytest.raises(GatewayRefused, match="tidak dikenal"):
        access.ask("naikkan_batas", run_id="lewat")
    access.close()
    thread.join(10)
    close_log(log)
    assert not thread.is_alive() and not desk.door.exists()
    noted = (desk.root / "log" / "gateway.log").read_text(encoding="utf-8")
    assert "lewat h01-k0001 ok settled" in noted
    assert KEY not in noted and "set_plan" not in noted and "messages" not in noted
    with pytest.raises(GatewayMissing, match="belum berjalan"):
        RemoteAccess(desk.door)


def test_gateway_in_another_process_can_die_without_stopping_the_world(desk):
    script = (
        "import sys, os\n"
        "from pathlib import Path\n"
        "from test_operations import Desk\n"
        "from fake_cosmosin import FakeCosmosin\n"
        "from first_commit.service import GatewayHost, open_log, serve\n"
        "root = Path(sys.argv[1])\n"
        "server = FakeCosmosin()\n"
        "desk = Desk(root, server)\n"
        "host = GatewayHost(desk.access(), desk.clock, open_log(root / 'log' / 'gateway.log'))\n"
        "client = host.access.client\n"
        "original, posts = client.request, []\n"
        "def request(method, path, *args):\n"
        "    if method == 'POST':\n"
        "        posts.append(path)\n"
        "        if len(posts) == 3:\n"
        "            os._exit(9)\n"
        "    return original(method, path, *args)\n"
        "object.__setattr__(host.access, 'client', client)\n"
        "client.request = request\n"
        "serve(host, desk.door, lambda address: print('siap', flush=True))\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(desk.root)], cwd=Path(__file__).parent, stdout=subprocess.PIPE, text=True
    )
    assert process.stdout.readline().strip() == "siap"
    path, engine = desk.start(RemoteAccess(desk.door))
    assert process.wait(10) == 9 and engine.finished
    external = [e.payload for e in engine.store.events() if e.kind == "decision_made" and e.payload["source"] == "api"]
    reasons = [p["reason"] for p in external if p["outcome"] != "ok"]
    assert reasons[0] == "gateway_terputus" and set(reasons[1:]) == {"gateway_mati"}
    assert len(engine.state.closed) == 1 and engine.state.day == 30
    replay(engine.store)
    engine.close()

    ledger = desk.ledger()
    assert [a["status"] for a in ledger.statement()["attempts"]] == ["settled", "settled", "sent"]
    ledger.close()
    again = open_live_gateway(desk.access(), engine.manifest, desk.clock)
    assert [a["status"] for a in again.ledger.statement()["attempts"]] == ["settled", "settled", "unknown"]
    again.ledger.close()


def test_gateway_refuses_strangers_and_keeps_serving(desk):
    thread, log = desk.open_gateway()
    body = json.loads(desk.door.read_text(encoding="utf-8"))
    fake = desk.root / "palsu.json"
    fake.write_text(json.dumps({**body, "authkey": "0" * 64}), encoding="utf-8")
    with pytest.raises(GatewayMissing, match="tidak menjawab"):
        RemoteAccess(fake)
    RemoteAccess(desk.door).close()
    thread.join(10)
    close_log(log)
    assert not thread.is_alive()
    assert "ditolak" in (desk.root / "log" / "gateway.log").read_text(encoding="utf-8")


def test_t13_1_stop_paid_during_a_request_settles_it_and_sends_nothing_more(desk):
    path, engine = desk.start(until=1)
    transport, clock = engine.cortex.provider.transport, desk.clock
    original = transport.send

    def send(attempt_id, obs):
        other = Ledger(desk.ledger_path, "live", clock)
        other.stop_paid("uji penghentian")
        other.close()
        return original(attempt_id, obs)

    transport.send = send
    sent = len(desk.server.posts)
    engine.run_until(20)
    assert len(desk.server.posts) == sent + 1
    statuses = [a["status"] for a in engine.ledger.statement()["attempts"]]
    assert set(statuses) == {"settled"}
    denied = [e.payload["reason"] for e in engine.store.events() if e.payload.get("outcome") == "budget_denied"]
    assert denied and set(denied) == {"stop_paid"}
    transport.send = original
    engine.ledger.allow_paid()
    engine.run_until()
    late = [json.loads(json.dumps(a["decision_id"])) for a in engine.ledger.statement()["attempts"]][len(statuses) :]
    assert all(int(decision[-4:]) > 20 for decision in late)
    engine.close()


def test_backup_is_consistent_while_a_world_is_open_and_never_overwrites(desk, tmp_path):
    path, engine = desk.start(until=9)
    target = tmp_path / "cadangan"
    index = create_backup(target, desk.runs, desk.ledger_path, desk.clock)
    assert set(index.files) == {"runs/asli/world.sqlite", "runs/asli/manifest.json", "private/billing.sqlite"}
    engine.run_until()
    whole = engine.store.events()
    engine.close()
    (tmp_path / ".env").write_text(f"FIRST_COMMIT_COSMOSIN_API_KEY={KEY}")
    assert KEY.encode() not in b"".join(p.read_bytes() for p in target.rglob("*") if p.is_file())
    with pytest.raises(BackupRejected, match="tidak kosong"):
        create_backup(target, desk.runs, desk.ledger_path, desk.clock)
    with pytest.raises(BackupRejected, match="tidak menimpa"):
        restore_backup(target, desk.runs, desk.ledger_path, desk.clock)

    fresh = tmp_path / "baru"
    found = restore_backup(target, fresh / "runs", fresh / "private" / "billing.sqlite", desk.clock)
    assert (found["runs"], found["ledger"], found["problems"]) == (1, True, [])
    store = open_store(fresh / "runs" / "asli", desk.clock)
    assert store.events() == [e for e in whole if e.day <= 9]
    replay(store)
    store.close()

    world = target / "runs" / "asli" / "world.sqlite"
    db = sqlite3.connect(world)
    db.execute("DELETE FROM events WHERE seq = 5")
    db.commit()
    db.close()
    with pytest.raises(BackupRejected, match="hilang atau berubah"):
        check_backup(target)
    with pytest.raises(BackupRejected, match="bukan backup"):
        check_backup(tmp_path)


def test_t13_2_restored_ledger_stays_offline_until_every_cost_is_clear(desk, tmp_path):
    desk.server.replies += [completion(), {"drop": True, "body": {}}]
    path, engine = desk.start(until=9)
    engine.close()
    ledger = desk.ledger()
    assert len(ledger.pending()) == 1 and readiness(desk.ledger_path, desk.clock)["ready"] is False
    ledger.close()
    target, fresh = tmp_path / "cadangan", tmp_path / "baru"
    create_backup(target, desk.runs, desk.ledger_path, desk.clock)
    book = fresh / "private" / "billing.sqlite"
    assert len(restore_backup(target, fresh / "runs", book, desk.clock)["pending"]) == 1

    sent = len(desk.server.posts)
    access = LiveAccess(desk.access().settings, desk.server.client(), book)
    engine = reopen(fresh / "runs" / "asli", desk.clock, access)
    engine.run_until()
    assert len(desk.server.posts) == sent and engine.finished
    engine.close()

    ledger = Ledger(book, "live", desk.clock)
    anomaly = ledger.statement()["anomalies"][-1]
    assert anomaly["kind"] == "restored"
    with pytest.raises(LedgerError, match="anomali"):
        ledger.allow_paid()
    with pytest.raises(LedgerError, match="tanpa status jelas"):
        ledger.resolve_anomaly(anomaly["anomaly_id"], "yakin saja")
    ledger.release(ledger.pending()[0], "Dashboard provider tidak mencatat tagihan")
    ledger.resolve_anomaly(anomaly["anomaly_id"], "cocok dengan faktur")
    ledger.allow_paid()
    ledger.close()
    assert readiness(book, desk.clock) == {"ready": True, "reasons": []}


def test_reserved_money_in_a_backup_is_treated_as_possibly_sent(desk, tmp_path):
    path, engine = desk.start(until=1)
    engine.ledger._db.execute("UPDATE reservations SET status = 'reserved'")
    engine.ledger.mark_restored("uji")
    assert [a["status"] for a in engine.ledger.statement()["attempts"]] == ["unknown"]
    engine.close()


def test_tampered_ledger_blocks_live_mode(desk):
    _, engine = desk.start(until=1)
    engine.close()
    db = sqlite3.connect(desk.ledger_path)
    db.execute("UPDATE reservations SET status = 'released'")
    db.commit()
    db.close()
    with pytest.raises(LiveNotReady, match="tidak konsisten"):
        desk.start(name="lagi")
    assert "audit" in readiness(desk.ledger_path, desk.clock)["reasons"][0]


def test_cost_alarm_warns_before_the_cap(desk):
    def book(used):
        return {
            "kind": "live",
            "stop_reason": None,
            "cycles": [{"cycle_id": "s1", "cap_ae": 1000, "final_ae": used, "held_ae": 0, "available_ae": 1000 - used}],
            "attempts": [],
            "anomalies": [],
        }

    assert cost_alarms(book(499)) == []
    assert "50%" in cost_alarms(book(500))[0] and "95%" in cost_alarms(book(990))[0]
    assert "ALARM" in render_statement(book(800), []) and "ALARM" not in render_statement(book(100), [])


def test_logs_rotate_and_key_file_may_live_outside_the_repo(tmp_path, monkeypatch):
    monkeypatch.setattr("first_commit.service.LOG_BYTES", 200)
    log = open_log(tmp_path / "log" / "uji.log")
    for index in range(50):
        log.info("baris %s", index)
    close_log(log)
    assert 1 < len(list((tmp_path / "log").iterdir())) <= 6
    assert not logging.getLogger("first_commit").handlers
    outside = tmp_path / "rahasia" / "kunci.env"
    outside.parent.mkdir()
    outside.write_text(f"FIRST_COMMIT_COSMOSIN_API_KEY={KEY}\nFIRST_COMMIT_MODEL={MODEL}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FIRST_COMMIT_COSMOSIN_API_KEY", raising=False)
    assert load_settings().api_key is None
    monkeypatch.setenv("FIRST_COMMIT_ENV_FILE", str(outside))
    assert load_settings().api_key.get_secret_value() == KEY and load_settings().model == MODEL


def test_load_test_reports_who_still_gets_to_think():
    small, large = load_test([10, 60], 3, FakeClock(), 20_000)
    assert small["thinkers_percent"] == 100 and large["thinkers_percent"] == 0
    assert large["events_per_day"] > 4 * small["events_per_day"]
    assert load_test([60], 3, FakeClock(), 20_000, grow_energy=True)[0]["thinkers_percent"] == 100


def test_cli_operations(desk, monkeypatch, capsys):
    monkeypatch.chdir(desk.root)
    monkeypatch.setattr(cli_module, "live_access", lambda: desk.access())
    assert main(["check"]) == 0 and "siap live" in capsys.readouterr().out
    assert main(["run", "--mode", "live", "--via-gateway"]) == 1
    assert "gateway belum berjalan" in capsys.readouterr().err
    desk.server.replies += [{"drop": True, "body": {}}]
    assert main(["run", "--mode", "live", "--scenario", "pasar_fajar_ketat", "--days", "3"]) == 0
    assert main(["check"]) == 0
    assert "jalankan mode offline saja" in capsys.readouterr().out
    assert main(["reconcile", "--not-billed", "bukti"]) == 1
    assert main(["reconcile", "--decision", "h01-k0001", "--not-billed", "tidak ada di Logs"]) == 0
    assert main(["backup", "--to", "cadangan"]) == 0
    assert main(["restore-backup", "--from", "cadangan"]) == 1
    (desk.root / "runs").rename(desk.root / "runs-lama")
    (desk.root / "private").rename(desk.root / "private-lama")
    assert main(["restore-backup", "--from", "cadangan"]) == 0
    assert "mode live ditutup" in capsys.readouterr().out
    assert main(["check"]) == 0 and "restored" in capsys.readouterr().out
    assert main(["allow-paid", "--note", "cocok dengan Dashboard"]) == 0
    assert main(["check"]) == 0 and "siap live" in capsys.readouterr().out
    assert main(["load-test", "--sizes", "10", "--days", "2"]) == 0
    assert "warga" in capsys.readouterr().out

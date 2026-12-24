import sqlite3
import threading
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin
from first_commit import cli as cli_module
from first_commit.aether import Ledger, LedgerError
from first_commit.cli import main
from first_commit.live import LiveAccess, LiveNotReady, reconcile
from first_commit.models import GenesisSpec, RunConfig, Usage
from first_commit.providers.cosmosin import request_key
from first_commit.replay import replay
from first_commit.runs import create_run, reopen
from first_commit.scenario import load_scenario
from first_commit.service import GatewayHost, RemoteAccess, close_log, open_log, serve
from first_commit.settings import Settings
from helpers import FakeClock

FOUNDERS = [f"h{i:02d}" for i in range(1, 11)]


class City:
    def __init__(self, root):
        self.root, self.clock, self.server = root, FakeClock(), FakeCosmosin()
        self.runs, self.ledger_path = root / "runs", root / "private" / "billing.sqlite"

    def access(self, cap="0.05"):
        settings = Settings(
            model=MODEL, live=True, cycle_cap_usd=Decimal(1), run_cap_usd=Decimal(cap), run_cap_calls=5,
            api_key=SecretStr(KEY),
        )
        return LiveAccess(settings, self.server.client(), self.ledger_path)

    def create(self, callers=1, scenario="pasar_fajar", access=None, name="kota", **options):
        options = {"days": 120, **options}
        config = RunConfig(
            mode="live", model_id=MODEL, api_agents=FOUNDERS[:callers], genesis=GenesisSpec(), seed=42, **options
        )
        return create_run(self.runs, load_scenario(scenario), config, [], self.clock, access or self.access(), name)[1]

    def reopen(self, name="kota"):
        return reopen(self.runs / name, self.clock, self.access())

    def senders(self):
        return {a["owner_id"].rpartition("/")[2] for a in self.book("statement")["attempts"]}

    def book(self, method, *args):
        ledger = Ledger(self.ledger_path, "live", self.clock)
        try:
            return getattr(ledger, method)(*args)
        finally:
            ledger.close()

    def transfers(self):
        db = sqlite3.connect(self.ledger_path)
        rows = db.execute("SELECT giver, receiver, amount_ae, reason FROM transfers ORDER BY seq").fetchall()
        db.close()
        return rows


@pytest.fixture
def city(tmp_path):
    found = City(tmp_path)
    yield found
    found.server.close()


def rights(engine):
    ledger, world = engine.ledger, engine.manifest.world_id
    owners = [r["owner"] for r in ledger._db.execute("SELECT owner FROM allocations WHERE scope = 'agent'")]
    free = {owner.rpartition("/")[2]: ledger.available("agent", owner) for owner in owners if owner.startswith(world)}
    return free, ledger.statement()["cycles"][0]


@pytest.mark.parametrize("scenario", ["pasar_fajar", "pasar_fajar_generasi"])
@pytest.mark.parametrize("callers", [1, 5, 10])
def test_partial_api_access_survives_120_days_of_births_and_deaths(city, scenario, callers):
    engine = city.create(callers, scenario)
    engine.run_until()
    assert engine.state.day == 120 and len(city.server.posts) == 5
    free, cycle = rights(engine)
    assert min(free.values()) >= 0
    assert sum(free.values()) + cycle["final_ae"] + cycle["held_ae"] == 41_660
    for agent in engine.state.agents.values():
        assert free[agent.agent_id] == agent.energy_ae
    assert any(a not in FOUNDERS for a in free) and city.transfers()
    assert city.senders() <= set(FOUNDERS[:callers])
    replay(engine.store)
    engine.close()


def test_day_34_moves_the_inheritance_of_the_only_caller(city):
    engine = city.create()
    engine.run_until(34)
    death = next(e for e in engine.store.events() if e.kind == "agent_archived")
    assert (death.day, death.payload["agent_id"]) == (34, "h01")
    mine = [r for r in city.transfers() if death.event_id in r[3]]
    assert sum(r[2] for r in mine) == sum(s["energy_ae"] for s in death.payload["shares"]) > 0
    assert engine.ledger.available("agent", f"{engine.manifest.world_id}/h01") == 0
    engine.close()


class Crash(Exception):
    pass


@pytest.mark.parametrize("moment", ["sebelum transfer", "di tengah transfer", "sesudah transfer"])
def test_restart_around_the_transfer_moves_everything_once(city, moment):
    whole = city.create(name="utuh")
    whole.run_until()
    expected = [e.model_copy(update={"world_id": "x"}) for e in whole.store.events()]
    whole.close()

    engine = city.create()
    engine.run_until(33)
    ledger, count = engine.ledger, [0]
    original = ledger.transfer

    def transfer(*args):
        count[0] += 1
        if moment == "sebelum transfer" or (moment == "di tengah transfer" and count[0] == 2):
            raise Crash
        original(*args)

    if moment == "sesudah transfer":
        def fail(*args, **kwargs):
            raise Crash

        engine.store.append = fail
    ledger.transfer = transfer
    with pytest.raises(Crash):
        engine.run_until(34)
    engine.close()
    engine = city.reopen()
    assert engine.state.day == 33
    engine.run_until()
    assert [e.model_copy(update={"world_id": "x"}) for e in engine.store.events()] == expected
    reasons = [r[3] for r in city.transfers()]
    assert len(reasons) == len(set(reasons))
    free, cycle = rights(engine)
    assert sum(free.values()) + cycle["final_ae"] == 41_660 + 505
    engine.close()


def test_transfer_left_behind_by_the_world_commit_is_recovered(city):
    engine = city.create()
    engine.ledger.transfer = lambda *args: None
    engine.run_until(40)
    engine.close()
    assert not city.transfers()
    engine = city.reopen()
    free, _ = rights(engine)
    assert city.transfers() and all(free[a.agent_id] == a.energy_ae for a in engine.state.agents.values())
    engine.close()


def test_same_operation_id_with_other_content_is_refused(city):
    engine = city.create()
    engine.run_until(34)
    giver, receiver, amount, reason = city.transfers()[0]
    engine.ledger.transfer(giver, receiver, amount, reason)
    before = city.transfers()
    for changed in ((giver, receiver, amount + 1), (receiver, giver, amount)):
        with pytest.raises(LedgerError, match="isi berbeda"):
            engine.ledger.transfer(*changed, reason)
    assert city.transfers() == before
    engine.close()


def test_held_money_stays_behind_when_its_owner_dies(city):
    city.server.replies = [{"drop": True, "body": {}}]
    engine = city.create()
    engine.run_until(34)
    attempt_id = "kota/h01-k0001-a1"
    held = engine.ledger.attempt(attempt_id)["reserved_ae"]
    death = next(e for e in engine.store.events() if e.kind == "agent_archived")
    spent = 101 * (len(city.server.posts) - 1)
    births = sum(
        g["energy_ae"] for e in engine.store.events() if e.kind == "agent_born" for g in e.payload["gifts"] if g["giver"] == "h01"
    )
    assert sum(s["energy_ae"] for s in death.payload["shares"]) == 4_166 - held - spent - births
    city.server.generations[request_key(attempt_id)] = {
        "request_id": "req_1", "final_state": "completed", "tokens_prompt": 900, "tokens_cached": 0,
        "tokens_completion": 120, "total_cost": 0.000101,
    }
    assert reconcile(city.access(), engine.ledger, attempt_id) == 101
    assert engine.ledger.available("agent", f"{engine.manifest.world_id}/h01") == held - 101
    engine.run_until()
    free, cycle = rights(engine)
    assert min(free.values()) >= 0 and sum(free.values()) + cycle["final_ae"] == 41_660
    engine.close()


def test_a_bill_above_its_reservation_cannot_make_inheritance_negative(city):
    city.server.replies = [{"drop": True, "body": {}}]
    engine = city.create()
    engine.run_until(20)
    engine.ledger.settle("kota/h01-k0001-a1", Usage(input_tokens=900, output_tokens=120), "tagihan", Decimal("0.001"))
    assert engine.ledger.stop_reason.startswith("anomali")
    engine.run_until()
    free, _ = rights(engine)
    assert engine.state.day == 120 and min(free.values()) >= 0
    notes = engine.ledger._db.execute("SELECT requested_ae, moved_ae FROM short_transfers").fetchall()
    assert notes and all(n["moved_ae"] < n["requested_ae"] for n in notes)
    engine.close()
    engine = city.reopen()
    engine.close()


def test_small_balances_and_impossible_splits(city):
    engine = city.create(energy_ae=95)
    engine.run_until()
    assert engine.state.day == 120 and not city.server.posts
    engine.close()
    with pytest.raises(LiveNotReady, match="membagikan 60000 Æ, tetapi batas run hanya 50000 Æ"):
        city.create(name="besar", energy_ae=60_000)
    with pytest.raises(LiveNotReady, match="bukan warga awal"):
        config = RunConfig(mode="live", model_id=MODEL, api_agents=["h11"], genesis=GenesisSpec(), days=120)
        create_run(city.runs, load_scenario("pasar_fajar"), config, [], city.clock, city.access(), "asing")
    assert not (city.runs / "besar").exists() and not (city.runs / "asing").exists() and not city.server.posts


def test_birth_and_inheritance_never_grant_the_right_to_send(city):
    engine = city.create(portraits=True, prompt_version="pasar-id-4")
    engine.run_until()
    asked = {e.payload.get("actor_id") or e.payload["agent_id"] for e in engine.store.events()
             if e.kind in ("decision_made", "portrait_written") and e.payload["source"] == "api"}
    assert asked == {"h01"} == city.senders()
    heirs = [a for a in engine.state.agents.values() if a.energy_ae > 0]
    assert heirs
    engine.close()


def test_new_cycle_does_not_hand_out_the_same_rights_again(city):
    engine = city.create()
    engine.run_until(10)
    engine.close()
    city.clock.elapsed += 31 * 86_400
    with pytest.raises(LiveNotReady, match="menyeberang siklus"):
        city.reopen()


def test_separate_gateway_keeps_the_same_books_and_survives_its_death(city):
    direct = city.create(name="langsung")
    direct.run_until()
    expected = [e.model_copy(update={"world_id": "x"}) for e in direct.store.events()]
    direct.close()
    ready, log, door = threading.Event(), open_log(city.root / "g.log"), city.root / "pintu.json"
    host = GatewayHost(city.access(), city.clock, log)
    thread = threading.Thread(target=serve, args=(host, door, lambda _: ready.set(), True), daemon=True)
    thread.start()
    assert ready.wait(10)
    access = RemoteAccess(door)
    engine = city.create(access=access)
    engine.run_until(33)
    access.close()
    thread.join(10)
    engine.run_until(60)
    assert access.lost and engine.state.day == 60
    engine.close()
    engine = city.reopen()
    free, _ = rights(engine)
    assert all(free[a.agent_id] == a.energy_ae for a in engine.state.agents.values())
    before = [e.model_copy(update={"world_id": "x"}) for e in engine.store.events() if e.day <= 33]
    assert before == [e for e in expected if e.day <= 33]
    engine.close()
    close_log(log)


def test_cli_genesis_shows_who_owns_and_who_may_send(city, monkeypatch, capsys):
    monkeypatch.chdir(city.root)
    monkeypatch.setattr(cli_module, "live_access", lambda: city.access())
    assert main(["run", "--mode", "live", "--genesis", "--days", "40"]) == 0
    out = capsys.readouterr().out
    assert "hak energi 41660 Æ dibagi ke 10 warga, izin API hanya h01" in out and "hari 40/40" in out

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import SecretStr

from fake_cosmosin import KEY, MODEL, FakeCosmosin, completion
from first_commit.aether import Ledger
from first_commit.cli import main
from first_commit.keeper import STATUS, AlreadyKept, Keeper, keep_profile, only_keeper, read_status
from first_commit.live import LiveAccess
from first_commit.observer import natural_report, render_day
from first_commit.providers.cosmosin import request_key
from first_commit.replay import replay
from first_commit.runs import create_natural_run, open_store, reopen
from first_commit.scenario import load_natural_fixture
from first_commit.settings import Settings
from first_commit.worlds.natural_types import NaturalConfig
from helpers import FakeClock
from natural_helpers import happened, make_natural, natural_manifest

QUIET = {"action": {"kind": "no_op"}, "goal_changes": [], "memory_note": None}
DAY = 86_400


class Server:
    def __init__(self, root):
        self.fake, self.clock, self.said = FakeCosmosin(), FakeClock(), []
        self.fake.default = completion(content=QUIET)
        self.runs, self.book = root / "runs", root / "private" / "billing.sqlite"
        self.changes = {}

    def access(self):
        values = {
            "model": MODEL, "live": True, "cycle_cap_usd": Decimal(3), "api_key": SecretStr(KEY),
            "run_cap_usd": Decimal("0.5"), "run_cap_calls": 100_000, **self.changes,
        }
        return LiveAccess(Settings(**values), self.fake.client(), self.book)

    def keeper(self, minutes=60, **changes):
        self.changes |= changes
        return Keeper(self.runs, "dunia", 42, minutes, self.clock, self.access, log=self.said.append)

    def store(self):
        return open_store(self.runs / "dunia", self.clock)

    def ledger(self):
        return Ledger(self.book, "live", self.clock)

    def days(self):
        store = self.store()
        try:
            return store.checkpoint().day
        finally:
            store.close()


@pytest.fixture
def server(tmp_path):
    found = Server(tmp_path)
    yield found
    found.fake.close()


def shown(server, agent_id="a01"):
    seen = [json.loads(body["messages"][-1]["content"]) for _, body, _ in server.fake.posts]
    return [s for s in seen if s["you"] == agent_id]


def test_one_day_per_interval_without_catching_up_after_a_pause(server):
    server.keeper().run(turns=1)
    assert server.days() == 1 and len(server.fake.posts) == 10
    server.keeper().turn()
    assert server.days() == 1
    server.clock.elapsed += 10 * 3600
    keeper = server.keeper()
    keeper.run(turns=3)
    assert server.days() == 3
    status = read_status(server.runs / "dunia")
    assert status["day"] == 3 and "hari 3" in status["note"]


def old_world(server, energy=500_000):
    config = NaturalConfig(mode="live", days=100, energy_ae=energy, refill="siklus")
    _, engine = create_natural_run(server.runs, config, server.clock, access=server.access(), run_id="dunia")
    engine.close()


def test_energy_starts_over_every_cycle_and_nothing_piles_up(server):
    old_world(server)
    keeper = server.keeper(minutes=1)
    keeper.run(turns=1)
    server.clock.elapsed += 3600
    keeper.run(turns=1)
    server.clock.elapsed += 31 * DAY
    keeper.run(turns=1)
    server.clock.elapsed += 3600
    keeper.run(turns=1)
    assert [s["energy_left"] for s in shown(server)] == [50_000, 49_899, 50_000, 49_899]
    store = server.store()
    refills = [e.payload for e in store.events() if e.kind == "energy_refilled"]
    assert len(refills) == 2 and refills[0]["cycle_id"] != refills[1]["cycle_id"]
    assert set(refills[1]["energy"].values()) == {50_000}
    for day in (0, 1, 2, 3):
        replay(store, from_day=day)
    store.close()
    ledger = server.ledger()
    assert len(ledger.statement()["cycles"]) == 2 and ledger.audit() == []
    assert ledger.available("agent", f"{natural_world(server)}/a01") == 50_000 - 202
    ledger.close()
    assert any("jatah siklus baru" in line for line in server.said)


def test_new_world_releases_only_on_real_days_and_replays_without_ledger(server):
    for delta in (0, 3600, DAY - 3600, 30 * DAY):
        server.clock.elapsed += delta
        server.keeper(minutes=1).run(turns=1)
    assert [s["energy_left"] for s in shown(server)] == [1666, 1565, 3333 - 202, 49_697 + 303 // 30]
    system = server.fake.posts[0][1]["messages"][0]["content"]
    assert all(word in system for word in ("24 jam", "30 hari", "tidur", "otomatis", "tabungan"))
    assert all(word in system for word in ("barang dari kemarin", "120 karakter", "160 karakter"))
    store = server.store()
    assert (store.manifest().prompt_version, store.manifest().rules_version) == ("alam-id-8", "natural-5")
    releases = [e.payload for e in store.events() if e.kind == "energy_released"]
    assert [p["period"] for p in releases] == [1, 2, 1]
    assert releases[-1]["saved"]["a01"] == 49_697
    row = next(r for r in natural_report(store)["rows"] if r["day"] == 4 and r["agent_id"] == "a01")
    assert (row["energy_seen_ae"], row["energy_end_ae"]) == (49_707, 49_606)
    assert "akhir hari 49606 Æ" in render_day(store.manifest(), store.events(), "a01", 4)
    ledger = server.ledger()
    assert ledger.audit() == []
    assert ledger.available("agent", f"{natural_world(server)}/a01") == 49_697 + 10 - 101
    ledger.close()
    server.book.rename(server.book.with_suffix(".offline"))
    for start in range(4):
        replay(store, from_day=start)
    store.close()
    assert len(server.fake.posts) == 40


def test_old_observations_cannot_spend_a_new_cycle(server):
    server.keeper(minutes=1).run(turns=1)
    server.clock.elapsed += 61
    engine = reopen(server.runs / "dunia", server.clock, server.access())
    while engine.state.queue[0].phase_name != "decide":
        engine.next_event()
    engine.close()
    server.clock.elapsed += 31 * DAY
    server.keeper(minutes=1).run(turns=1)
    assert server.days() == 2 and len(server.fake.posts) == 10
    server.clock.elapsed += 61
    server.keeper(minutes=1).run(turns=1)
    assert shown(server)[-1]["energy_left"] == 49_899 + 101 // 30
    store = server.store()
    replay(store)
    store.close()


def test_crash_before_journal_commit_then_rollover_charges_only_old_requests(server, monkeypatch):
    keeper = server.keeper(minutes=1)
    engine = keeper._open()
    resolve = engine.store.journal_resolve

    def crash(decision_id, result):
        if len(server.fake.posts) == 4:
            raise KeyboardInterrupt
        resolve(decision_id, result)

    monkeypatch.setattr(engine.store, "journal_resolve", crash)
    with pytest.raises(KeyboardInterrupt):
        engine.step_day()
    engine.close()
    server.clock.elapsed += 31 * DAY
    keeper.run(turns=1)
    assert server.days() == 1 and len(server.fake.posts) == 4
    server.clock.elapsed += 61
    keeper.run(turns=1)
    assert len(server.fake.posts) == 14
    ledger = server.ledger()
    snapshot = ledger.savings(natural_world(server))
    assert snapshot["share_ae"] == 40
    assert sorted(snapshot["saved"].values()) == [49_899] * 4 + [50_000] * 6
    assert [r["final_ae"] for r in ledger.statement()["cycles"]] == [404, 1010]
    assert ledger.audit() == []
    store = server.store()
    for agent, amount in snapshot["energy"].items():
        assert store.checkpoint().beings[agent].energy_ae == amount
    replay(store)
    ledger.close()
    store.close()


def natural_world(server):
    return json.loads((server.runs / "dunia" / "manifest.json").read_text(encoding="utf-8"))["world_id"]


@pytest.mark.parametrize("legacy", [False, True])
def test_a_late_bill_is_counted_before_opening_the_next_cycle(server, legacy):
    if legacy:
        old_world(server)
    lost = {"a01": True}

    def answer(body):
        seen = json.loads(body["messages"][-1]["content"])
        return {"drop": True, "body": {}} if lost.pop(seen["you"], None) else None

    server.fake.answer = answer
    server.keeper(minutes=1).run(turns=1)
    ledger = server.ledger()
    (held,) = ledger.pending()
    ledger.close()
    server.clock.elapsed += 31 * DAY
    server.fake.generations[request_key(held)] = {
        "request_id": "req_cos_lama", "final_state": "completed", "tokens_prompt": 900, "tokens_cached": 0,
        "tokens_completion": 120, "total_cost": 0.000101,
    }
    server.keeper(minutes=1).run(turns=1)
    assert shown(server)[-1]["energy_left"] == (50_000 if legacy else 49_899 + 101 // 30)
    ledger = server.ledger()
    assert ledger.pending() == [] and ledger.statement()["cycles"][0]["final_ae"] == 10 * 101
    ledger.close()
    store = server.store()
    assert not [e for e in store.events() if e.kind == "energy_corrected"]
    replay(store)
    store.close()


def test_a_late_bill_is_settled_by_itself_before_the_next_day(server):
    lost = {"a01": True}

    def answer(body):
        seen = json.loads(body["messages"][-1]["content"])
        return {"drop": True, "body": {}} if lost.pop(seen["you"], None) else None

    server.fake.answer = answer
    server.keeper().run(turns=1)
    ledger = server.ledger()
    (held,) = ledger.pending()
    ledger.close()
    server.fake.generations[request_key(held)] = {
        "request_id": "req_cos_telat", "final_state": "completed", "tokens_prompt": 900, "tokens_cached": 0,
        "tokens_completion": 120, "total_cost": 0.000101,
    }
    server.clock.elapsed += 3601
    server.keeper().run(turns=1)
    assert shown(server)[-1]["energy_left"] == 50_000 // 30 - 101


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"live": False}, "FIRST_COMMIT_LIVE=on"),
        ({"api_key": None}, "API_KEY"),
        ({"run_cap_usd": Decimal(4)}, "melebihi batas siklus"),
        ({"run_cap_usd": Decimal(9)}, "batas satu dunia"),
        ({"run_cap_calls": 9}, "kurang dari 10"),
    ],
)
def test_an_unready_server_waits_and_creates_no_request(server, changes, words):
    server.keeper(**changes).run(turns=2)
    assert server.fake.posts == [] and words in server.said[-1]
    assert not (server.runs / "dunia" / "world.sqlite").exists()


def test_a_spent_call_quota_holds_the_world_instead_of_deferring_everyone(server):
    keeper = server.keeper(minutes=1, run_cap_calls=15)
    keeper.run(turns=1)
    for _ in range(3):
        server.clock.elapsed += 61
        keeper.run(turns=1)
    assert server.days() == 1 and len(server.fake.posts) == 10
    assert "kuota panggilan" in server.said[-1] and "tersisa 5" in server.said[-1]
    server.clock.elapsed += 30 * DAY
    keeper.run(turns=1)
    assert server.days() == 2 and len(server.fake.posts) == 20
    store = server.store()
    made = [e.payload for e in store.events() if e.kind == "decision_made"]
    replay(store)
    store.close()
    assert {p["outcome"] for p in made} == {"ok"}


@pytest.mark.parametrize("minutes", [0, -1, float("inf"), float("nan"), "abc", 1e-10, 0.001, 43_201, "1e300"])
def test_a_day_length_that_cannot_be_kept_is_refused_everywhere(tmp_path, minutes, monkeypatch, capsys):
    with pytest.raises(ValueError, match="antara 1 detik dan 30 hari"):
        Keeper(tmp_path, "dunia", 42, minutes, FakeClock(), None)
    assert keep_profile(Settings(), minutes).errors[0].startswith("menit per hari simulasi harus")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        main(["keep", "--minutes-per-day", str(minutes)])
    assert "antara 1 detik" in capsys.readouterr().err and not (tmp_path / "runs").exists()
    with pytest.raises(ValueError):
        Settings(minutes_per_day=str(minutes))


def test_a_paid_day_cut_short_finishes_without_new_quota_or_requests(server):
    keeper = server.keeper(minutes=1, run_cap_calls=10)

    def answer(body):
        if len(server.fake.posts) == 4:
            keeper.stop()

    server.fake.answer = answer
    keeper.run()
    assert "dihentikan di tengah" in server.said[-1] and len(server.fake.posts) == 10
    server.fake.answer = None
    keeper = server.keeper(minutes=1)
    keeper.run(turns=1)
    assert server.days() == 1 and len(server.fake.posts) == 10
    assert "hari 1 · kesempatan 10 · permintaan 10 · sah 10" in server.said[-1]
    assert "biaya 1010 Æ" in server.said[-1] and "dilanjutkan setelah terputus" in server.said[-1]
    server.clock.elapsed += 61
    keeper.run(turns=1)
    assert "menunggu kuota panggilan: tersisa 0 dari 10" in server.said[-1] and server.days() == 1
    store = server.store()
    replay(store)
    store.close()


def test_a_scheduled_stop_opens_no_new_day(server):
    keeper = server.keeper(minutes=1)
    keeper.run(turns=1)
    server.clock.elapsed += 61
    server.keeper(minutes=1, stop_at=server.clock.utcnow()).run(turns=1)
    assert "berhenti terjadwal" in server.said[-1] and server.days() == 1 and len(server.fake.posts) == 10


def test_the_control_world_keeps_its_rules_and_prompt(server):
    keeper = Keeper(server.runs, "kontrol", 42, 1, server.clock, server.access, log=server.said.append, prompt_version="alam-id-5")
    keeper.run(turns=1)
    store = open_store(server.runs / "kontrol", server.clock)
    manifest, decays = store.manifest(), [e for e in store.events() if e.kind == "decayed"]
    store.close()
    assert (manifest.rules_version, manifest.prompt_version, decays) == ("natural-4", "alam-id-5", [])


def test_the_log_counts_requests_sent_and_tells_personal_from_system_holds(server):
    keeper = server.keeper(minutes=1, run_cap_usd=Decimal("0.004"))
    keeper.run(turns=1)
    assert server.fake.posts == []
    assert "hari 1 · kesempatan 10 · permintaan 0 · sah 0 · tertunda energi 10 · biaya 0" in server.said[-1]
    assert "sistem" not in server.said[-1]


@pytest.mark.parametrize(
    ("minutes", "cycle", "world", "calls", "errors", "warnings"),
    [
        (60, 4, 2, 7_200, [], []),
        (30, 8, 4, 14_400, [], []),
        (30, 8, 4, 10_000, [], ["hari simulasi 1000"]),
        (10, 24, 12, 43_200, ["batas satu dunia"], []),
        (60, 4, 3, 7_200, [], ["60%"]),
        (60, 4, 2, 9, ["kurang dari 10"], []),
        (60, 1, 2, 7_200, ["batas siklus"], []),
        (10, 12, 6, 43_200, [], ["perkiraan biaya"]),
    ],
)
def test_a_keep_profile_is_checked_before_any_world_exists(minutes, cycle, world, calls, errors, warnings):
    found = keep_profile(
        Settings(cycle_cap_usd=Decimal(cycle), run_cap_usd=Decimal(world), run_cap_calls=calls, minutes_per_day=minutes)
    )
    assert found.days_per_cycle == 30 * 24 * 60 // minutes
    for wanted, got in ((errors, found.errors), (warnings, found.warnings)):
        assert len(got) == len(wanted) and all(w in g for w, g in zip(wanted, got))


def test_the_kill_switch_a_pause_and_a_thin_day_hold_the_world(server):
    server.keeper(minutes=1).run(turns=1)
    server.clock.elapsed += 3600
    ledger = server.ledger()
    ledger.stop_paid("uji")
    ledger.close()
    server.keeper(minutes=1).run(turns=1)
    assert "pengiriman berhenti: uji" in server.said[-1]
    ledger = server.ledger()
    ledger.allow_paid()
    ledger.close()
    store = server.store()
    store.paused = True
    store.close()
    server.keeper(minutes=1).run(turns=1)
    assert "dijeda operator" in server.said[-1]
    store = server.store()
    store.paused = False
    store.close()
    assert server.days() == 1 and len(server.fake.posts) == 10
    server.clock.elapsed += 60
    server.keeper(minutes=1).run(turns=1)
    assert server.days() == 2


def test_the_daily_allowance_is_never_seen_as_a_choice(server):
    keeper = server.keeper(minutes=1, cycle_cap_usd=Decimal("0.3"), run_cap_usd=Decimal("0.15"))
    old_world(server, energy=150_000)
    for _ in range(12):
        server.clock.elapsed += 61
        keeper.run(turns=1)
    assert "menunggu jatah harian" in server.said[-1]
    store = server.store()
    outcomes = {e.payload["outcome"] for e in store.events() if e.kind == "decision_made"}
    stopped = store.checkpoint().day
    store.close()
    assert outcomes == {"ok"} and stopped < 12
    server.clock.elapsed += DAY
    keeper.run(turns=1)
    assert server.days() == stopped + 1


def test_the_last_minutes_of_a_cycle_are_left_alone(server):
    server.keeper(minutes=1).run(turns=1)
    ledger = server.ledger()
    ends = ledger.current_cycle()["ends_at"]
    ledger.close()
    server.clock.elapsed = 30 * DAY - 600
    assert (server.clock.utcnow() + timedelta(seconds=700)).isoformat() > ends
    turn = server.keeper(minutes=1).turn()
    assert "siklus biaya berikutnya" in turn.note and 0 < turn.wait_seconds < 700
    assert server.days() == 1


def test_stopping_in_the_middle_of_a_day_loses_nothing(server):
    keeper = server.keeper()

    def answer(body):
        if len(server.fake.posts) == 4:
            keeper.stop()

    server.fake.answer = answer
    keeper.run()
    assert "dihentikan di tengah" in server.said[-1] and len(server.fake.posts) == 10
    server.fake.answer = None
    server.keeper().run(turns=1)
    assert server.days() == 1 and len(server.fake.posts) == 10
    store = server.store()
    replay(store)
    store.close()


def test_a_provider_that_is_down_costs_no_opportunity(server):
    server.keeper(minutes=1).run(turns=1)
    server.clock.elapsed += 3600
    server.fake.price = server.fake.price.model_copy(update={"output_per_mtok": Decimal("0.9")})
    server.keeper(minutes=1).run(turns=1)
    assert "tertahan" in server.said[-1] and server.days() == 1 and len(server.fake.posts) == 10


def test_only_one_process_keeps_a_world(tmp_path):
    with only_keeper(tmp_path, "dunia"):
        with pytest.raises(AlreadyKept, match="sedang dijaga"):
            with only_keeper(tmp_path, "dunia"):
                pass
        with only_keeper(tmp_path, "lain"):
            pass
    with only_keeper(tmp_path, "dunia"):
        pass


def test_long_lives_keep_few_checkpoints_and_a_short_report(tmp_path):
    clock = FakeClock()
    keeper = Keeper(
        tmp_path, "dunia", 42, 1, clock, None, load_natural_fixture("natural_observe_demo"), 6_000_000, log=lambda line: None
    )
    for _ in range(100):
        clock.elapsed += 61
        keeper.run(turns=1)
    store = open_store(tmp_path / "dunia", clock)
    days = [day for (day,) in store._db.execute("SELECT day FROM checkpoints ORDER BY day")]
    assert days == [0, 30, 60, *range(65, 101)]
    for day in (0, 60, 90):
        assert replay(store, from_day=day).to_day == 100
    store.close()
    rows = json.loads((tmp_path / "dunia" / "natural_history.json").read_text(encoding="utf-8"))["rows"]
    assert {r["day"] for r in rows} == set(range(71, 101)) and len(rows) == 300


def test_worlds_without_refill_keep_their_old_identity_and_boundary():
    assert natural_manifest(refill="siklus").world_id != natural_manifest().world_id
    engine = make_natural(days=3, refill="siklus")
    engine.run_until()
    assert len(happened(engine, "energy_refilled")) == 1
    replay(engine.store)
    engine.close()
    engine = make_natural(days=3)
    engine.run_until()
    assert happened(engine, "energy_refilled") == []
    engine.close()


def test_cli_keeps_shows_and_guards_a_world(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Keeper, "run", lambda self, turns=None: original(self, 1))
    assert main(["keep", "--minutes-per-day", "1"]) == 0
    assert "hari 1 · kesempatan 10 · permintaan 10 · sah 10" in capsys.readouterr().out
    assert main(["keep", "--status"]) == 0
    assert "dunia · hari 1" in capsys.readouterr().out
    assert main(["step-day", "--run", "dunia"]) == 1
    assert "dijalankan oleh keep" in capsys.readouterr().err
    assert main(["pause", "--run", "dunia"]) == 0 and main(["resume", "--run", "dunia"]) == 0
    assert "hari berikutnya dijalankan oleh keep" in capsys.readouterr().out
    assert main(["report", "--run", "dunia"]) == 0
    assert "30 hari terakhir" in capsys.readouterr().out
    assert main(["replay", "--run", "dunia", "--offline"]) == 0
    assert main(["backup", "--to", "salinan"]) == 0
    assert main(["keep", "--status", "--name", "lain"]) == 1
    assert (tmp_path / "runs" / "dunia" / STATUS).is_file()


original = Keeper.run

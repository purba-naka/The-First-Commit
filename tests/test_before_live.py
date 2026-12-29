"""Enam syarat sebelum live, R1 sampai R6. Semua provider dan jam tiruan."""

import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256

import pytest

from first_commit import backup, cli
from first_commit.aether import Ledger
from first_commit.backup import BackupRejected, create_backup, readiness, restore_backup, work_lock
from first_commit.keeper import STATUS, Keeper
from first_commit.providers import NotSent
from first_commit.providers.cosmosin import request_key
from first_commit.replay import ReplayMismatch, replay
from first_commit.runs import open_store, reopen
from first_commit.worlds.natural import MixedRecording
from helpers import FakeClock
from natural_helpers import happened, make_natural, reply
from test_keeper import DAY, Server

HOUR = 3600


@pytest.fixture
def server(tmp_path):
    found = Server(tmp_path)
    yield found
    found.fake.close()


def keep(server, **changes):
    """Satu giliran penjaga tanpa memajukan jam."""
    keeper = server.keeper(minutes=60, **changes)
    turn = keeper.turn()
    keeper._note(turn)
    return turn.note


def facts(runs, book, clock):
    store, ledger = open_store(runs / "dunia", clock), Ledger.read_only(book, clock)
    try:
        events = store.events()
        world = {e.payload["attempt_id"]: e.payload["cost_ae"] for e in events if e.kind == "attempt_recorded"}
        paid = {a["attempt_id"].partition("/")[2]: a["actual_ae"] for a in ledger.statement()["attempts"]}
        outcomes = [e.payload["outcome"] for e in events if e.kind == "decision_made"]
        replay(store)
        return store.checkpoint().day, world, paid, outcomes
    finally:
        store.close()
        ledger.close()


# R6


def interleave(monkeypatch, action, times=1):
    original, left = backup._copy_database, [times]

    def copy(source, target):
        original(source, target)
        if source.name == "world.sqlite" and left[0]:
            left[0] -= 1
            action()

    monkeypatch.setattr(backup, "_copy_database", copy)


def test_r6_the_keeper_waits_while_a_backup_copies(server, tmp_path, monkeypatch):
    keep(server)
    server.clock.elapsed += HOUR
    interleave(monkeypatch, lambda: server.said.append(keep(server)))
    create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    assert "menunggu backup" in server.said[-1] and server.days() == 1
    new = tmp_path / "pulih"
    found = restore_backup(tmp_path / "cadangan", new / "runs", new / "book.sqlite", server.clock)
    day, world, paid, outcomes = facts(new / "runs", new / "book.sqlite", server.clock)
    assert found["partial"] == {} and day == 1 and world == paid and outcomes == ["ok"] * 10
    assert "hari 2" in keep(server)


def test_r6_a_writer_that_ignores_the_lock_forces_a_new_copy(server, tmp_path, monkeypatch):
    keep(server)
    server.clock.elapsed += HOUR

    def other_writer():
        engine = reopen(server.runs / "dunia", server.clock, server.access())
        engine.step_day()
        engine.close()

    interleave(monkeypatch, other_writer)
    create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    new = tmp_path / "pulih"
    restore_backup(tmp_path / "cadangan", new / "runs", new / "book.sqlite", server.clock)
    day, world, paid, outcomes = facts(new / "runs", new / "book.sqlite", server.clock)
    assert day == 2 and world == paid and len(paid) == 20 and set(outcomes) == {"ok"}


@pytest.mark.parametrize("trouble", ["terus berubah", "salinan gagal"])
def test_r6_an_unfinished_backup_is_never_published(server, tmp_path, monkeypatch, trouble):
    keep(server)

    def disturb():
        if trouble == "salinan gagal":
            raise OSError("disk penuh")
        ledger = server.ledger()
        ledger.revoke(f"uji-{server.clock.elapsed}", "uji")
        ledger.close()

    interleave(monkeypatch, disturb, times=99)
    with pytest.raises((BackupRejected, OSError), match="terus berubah|disk penuh"):
        create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    assert not list(tmp_path.glob("cadangan*"))


def test_r6_the_lock_holds_between_processes(server, tmp_path):
    keep(server)
    code = (
        "import sys\nfrom pathlib import Path\nfrom first_commit.backup import work_lock\n"
        "with work_lock(Path(sys.argv[1]), 0):\n    print('pegang', flush=True)\n    sys.stdin.read()\n"
    )
    other = subprocess.Popen(
        [sys.executable, "-c", code, str(server.runs)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        assert other.stdout.readline().strip() == "pegang"
        server.clock.elapsed += HOUR
        assert "menunggu backup" in keep(server) and server.days() == 1
        with pytest.raises(BackupRejected, match="backup tidak dibuat"):
            create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock, wait_seconds=0.1)
    finally:
        other.kill()
        other.communicate()
    with work_lock(server.runs, 5):
        pass
    assert "hari 2" in keep(server)


def test_r6_an_old_uneven_backup_is_partial_blocked_and_never_resent(server, tmp_path):
    keep(server)
    old = tmp_path / "lama"
    create_backup(old, server.runs, server.book, server.clock)
    server.clock.elapsed += HOUR
    keep(server)
    backup._copy_database(server.book, old / "ledger-baru")
    shutil.move(old / "ledger-baru", old / backup.LEDGER)
    index = json.loads((old / backup.INDEX).read_text(encoding="utf-8"))
    index["files"][backup.LEDGER] = sha256((old / backup.LEDGER).read_bytes()).hexdigest()
    (old / backup.INDEX).write_text(json.dumps(index), encoding="utf-8")

    new = Server(tmp_path / "pulih")
    new.fake.close()
    new.fake, new.clock = server.fake, server.clock
    found = restore_backup(old, new.runs, new.book, server.clock)
    assert found["partial"] == {"dunia": 10}
    state = readiness(new.book, server.clock)
    assert not state["ready"] and "10 keputusan berbayar dunia tanpa jawaban" in state["reasons"][0]
    assert "pengiriman berhenti" in keep(new)
    ledger = new.ledger()
    ledger.resolve_anomaly(ledger.statement()["anomalies"][0]["anomaly_id"], "cocok dengan provider")
    ledger.allow_paid()
    ledger.close()
    keep(new)
    day, world, paid, outcomes = facts(new.runs, new.book, server.clock)
    assert day == 2 and len(server.fake.posts) == 20 and world == paid
    assert outcomes == ["ok"] * 10 + ["unknown"] * 10


# R4


@pytest.mark.parametrize("trouble", ["gagal ditulis", "hilang", "rusak", "usang", "tidak ada masalah"])
def test_r4_the_schedule_survives_without_the_status_file(server, monkeypatch, trouble):
    keep(server)
    status = server.runs / "dunia" / STATUS
    before = status.read_text(encoding="utf-8")
    server.clock.elapsed += HOUR
    if trouble == "gagal ditulis":
        with monkeypatch.context() as patch:
            patch.setattr("first_commit.keeper.os.replace", lambda *a: (_ for _ in ()).throw(OSError("penuh")))
            keep(server)
    else:
        keep(server)
    if trouble == "hilang":
        status.unlink()
    elif trouble in ("rusak", "usang"):
        status.write_text("{bukan json" if trouble == "rusak" else before, encoding="utf-8")
    assert server.days() == 2 and len(server.fake.posts) == 20
    for _ in range(2):
        assert "menunggu hari berikutnya sampai 2026-01-01 02:00 UTC" in keep(server)
    server.clock.elapsed += HOUR - 1
    keep(server)
    assert len(server.fake.posts) == 20
    server.clock.elapsed += 1
    keep(server)
    keep(server)
    assert server.days() == 3 and len(server.fake.posts) == 30


def test_r4_a_restored_world_keeps_its_schedule_and_does_not_catch_up(server, tmp_path):
    keep(server)
    create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    new = Server(tmp_path / "pulih")
    new.fake.close()
    new.fake, new.clock = server.fake, server.clock
    restore_backup(tmp_path / "cadangan", new.runs, new.book, server.clock)
    ledger = new.ledger()
    ledger.resolve_anomaly(ledger.statement()["anomalies"][0]["anomaly_id"], "cocok")
    ledger.allow_paid()
    ledger.close()
    assert "menunggu hari berikutnya sampai 2026-01-01 01:00 UTC" in keep(new) and len(server.fake.posts) == 10
    server.clock.elapsed += 10 * HOUR
    keep(new)
    keep(new)
    assert new.days() == 2 and len(server.fake.posts) == 20


def test_r4_a_crash_before_the_checkpoint_resumes_the_same_day_at_once(server, monkeypatch):
    engine = server.keeper(minutes=60)._open()
    while engine.state.queue[0].phase_name != "close":
        engine.next_event()
    engine.close()
    assert "hari 1" in keep(server) and "dilanjutkan" in server.said[-1]
    assert "menunggu hari berikutnya" in keep(server) and len(server.fake.posts) == 10


def test_r4_a_clock_that_went_back_waits_and_says_so(server):
    server.clock.elapsed += 5 * HOUR
    keep(server)
    server.clock.elapsed -= 3 * HOUR
    assert "jam server lebih awal" in keep(server) and len(server.fake.posts) == 10


# R5


def cut_short(server, **changes):
    keeper = server.keeper(minutes=60, **changes)
    answer = server.fake.answer

    def stop(body):
        if len(server.fake.posts) == 4:
            keeper.stop()
        return answer(body) if answer else None

    server.fake.answer = stop
    keeper.run(turns=1)
    server.fake.answer = answer
    assert "dihentikan di tengah" in server.said[-1] and len(server.fake.posts) == 10 and server.days() == 0


def unplug(server, monkeypatch):
    calls = []

    def refuse(self, *args, **kwargs):
        calls.append(args)
        raise NotSent("putus")

    monkeypatch.setattr("first_commit.providers.cosmosin.CosmosinClient.request", refuse)
    return calls


def books(server):
    ledger = server.ledger()
    rows = [tuple(r) for r in ledger._db.execute("SELECT * FROM allocations ORDER BY 1, 2, 3")]
    cycles = [(c["cycle_id"], c["final_ae"]) for c in ledger.statement()["cycles"]]
    ledger.close()
    return cycles, rows


@pytest.mark.parametrize("later", [0, 31 * DAY])
def test_r5_a_paid_day_closes_alone_without_provider_cycle_or_quota(server, monkeypatch, later):
    stop_at = server.clock.utcnow() + timedelta(seconds=1)
    cut_short(server, run_cap_calls=10, stop_at=stop_at)
    before, calls = books(server), unplug(server, monkeypatch)
    server.clock.elapsed += later + 60
    note = keep(server)
    assert "hari 1 \u00b7 kesempatan 10 \u00b7 permintaan 10 \u00b7 sah 10" in note and "biaya 1010" in note
    assert server.days() == 1 and calls == [] and books(server) == before
    day, world, paid, outcomes = facts(server.runs, server.book, server.clock)
    assert world == paid and outcomes == ["ok"] * 10
    server.clock.elapsed += HOUR
    assert "berhenti terjadwal" in keep(server) and server.days() == 1


@pytest.mark.parametrize("hold", ["jeda", "stop-paid"])
def test_r5_operator_holds_still_apply_to_a_paid_day(server, hold):
    cut_short(server)
    if hold == "jeda":
        store = server.store()
        store.paused = True
        store.close()
    else:
        ledger = server.ledger()
        ledger.stop_paid("uji")
        ledger.close()
    assert ("dijeda" if hold == "jeda" else "pengiriman berhenti") in keep(server) and server.days() == 0


def test_r5_an_unclear_bill_keeps_the_day_open_until_it_is_known(server):
    lost = {"a01": True}

    def answer(body):
        you = json.loads(body["messages"][-1]["content"])["you"]
        return {"drop": True, "body": {}} if lost.pop(you, None) else None

    server.fake.answer = answer
    cut_short(server)
    assert "1 biaya hari yang terputus belum jelas, jalankan reconcile" in keep(server) and server.days() == 0
    ledger = server.ledger()
    (held,) = ledger.pending()
    ledger.close()
    server.fake.generations[request_key(held)] = {
        "request_id": "req_cos_telat", "final_state": "completed", "tokens_prompt": 900, "tokens_cached": 0,
        "tokens_completion": 120, "total_cost": 0.000101,
    }
    assert "hari 1" in keep(server) and server.days() == 1 and len(server.fake.posts) == 10
    ledger = server.ledger()
    assert ledger.pending() == [] and ledger.audit() == []
    ledger.close()


def test_r5_a_bill_missing_from_the_ledger_is_not_ignored(server):
    cut_short(server)
    db = sqlite3.connect(server.book)
    for table in ("settlements", "transitions", "reservations"):
        db.execute(f"DELETE FROM {table} WHERE attempt_id LIKE '%/a01-d001-a1'")
    db.commit()
    db.close()
    assert "a01-d001 tercatat di dunia tetapi tidak ada di ledger" in keep(server) and server.days() == 0


# R1


def legacy(path, shape, days=2):
    long = {"kind": "say", "target_id": "a02", "text": "k" * 300}
    engine = make_natural(
        reply(1, "a01", long), path=path, days=days, prompt="alam-id-5", refill="tabungan", energy_ae=6_000_000
    )
    engine.run_until(2)
    engine.close()
    db = sqlite3.connect(path)
    manifest = json.loads(db.execute("SELECT value FROM meta WHERE key = 'manifest'").fetchone()[0])
    assert manifest.pop("measures_text") is True
    db.execute("UPDATE meta SET value = ? WHERE key = 'manifest'", (json.dumps(manifest),))
    for seq, body in db.execute("SELECT seq, body FROM events").fetchall():
        event = json.loads(body)
        if event["kind"] == "decision_made" and (shape == "tanpa" or shape == "campuran" and seq < 40):
            del event["payload"]["too_long"]
            db.execute("UPDATE events SET body = ? WHERE seq = ?", (json.dumps(event), seq))
    db.commit()
    db.close()


@pytest.mark.parametrize("shape", ["tanpa", "dengan"])
def test_r1_both_old_shapes_replay_and_continue_in_their_own_shape(tmp_path, shape):
    folder = tmp_path / "lama"
    folder.mkdir()
    legacy(folder / "world.sqlite", shape, days=4)
    engine = reopen(folder, FakeClock())
    engine.run_until()
    made = happened(engine, "decision_made")
    assert {"too_long" in p for p in made} == {shape == "dengan"} and len(made) == 40
    for day in (0, 1, 2, 3):
        assert replay(engine.store, from_day=day).to_day == 4
    engine.close()


def test_r1_a_mixed_recording_is_refused(tmp_path):
    folder = tmp_path / "campur"
    folder.mkdir()
    legacy(folder / "world.sqlite", "campuran")
    store = open_store(folder, FakeClock())
    with pytest.raises(ReplayMismatch, match="mencampur"):
        replay(store)
    store.close()
    with pytest.raises(MixedRecording):
        reopen(folder, FakeClock())


def test_r1_a_marked_recording_does_not_forgive_a_missing_measure():
    engine = make_natural(days=2, prompt="alam-id-8", refill="tabungan", energy_ae=6_000_000)
    engine.run_until()
    assert engine.manifest.measures_text is True
    replay(engine.store)
    for seq, body in engine.store._db.execute("SELECT seq, body FROM events").fetchall():
        event = json.loads(body)
        if event["kind"] == "decision_made":
            del event["payload"]["too_long"]
            engine.store._db.execute("UPDATE events SET body = ? WHERE seq = ?", (json.dumps(event), seq))
    with pytest.raises(ReplayMismatch, match="berbeda dari rekaman"):
        replay(engine.store)
    engine.close()


# R3


def preflight(server, monkeypatch, capsys, name=None, **changes):
    server.changes |= changes
    monkeypatch.setattr(cli, "live_access", server.access)
    monkeypatch.setattr(cli, "SystemClock", lambda: server.clock)
    target = ["--name", name] if name else []
    code = cli.main(["preflight", "--keep", "--runs-dir", str(server.runs), *target])
    return code, capsys.readouterr().out


SOUND = {"cycle_cap_usd": Decimal(4), "run_cap_usd": Decimal(2), "run_cap_calls": 7_200}


def test_r3_full_allocations_hold_a_new_world_but_not_their_owner(server, monkeypatch, capsys):
    server.changes |= SOUND
    code, text = preflight(server, monkeypatch, capsys, "satu")
    assert code == 0 and "satu belum ada" in text and not server.book.exists()
    for name in ("satu", "dua"):
        assert "hari 1" in Keeper(server.runs, name, 42, 60, server.clock, server.access, log=print).turn().note
    capsys.readouterr()
    before = sha256(server.book.read_bytes()).hexdigest()
    code, text = preflight(server, monkeypatch, capsys, "tiga")
    assert code == 3 and "alokasi siklus tersisa 0" in text
    code, text = preflight(server, monkeypatch, capsys, "dua")
    assert code == 0 and "dua siap dijalankan" in text and "hari berikutnya dibuka 2026-01-01 01:00 UTC" in text
    code, text = preflight(server, monkeypatch, capsys)
    assert code == 0 and "sebut --name" in text and "alokasi siklus tersisa 0" in text
    assert sha256(server.book.read_bytes()).hexdigest() == before and not (server.runs / "tiga").exists()
    code, text = preflight(server, monkeypatch, capsys, "dua", run_cap_calls=9_000)
    assert code == 1 and "berbeda dari yang sudah ditetapkan" in text


@pytest.mark.parametrize("stop_at", ["2026-01-01T07:00:00+07:00", "2026-01-01T00:00:00+00:00"])
def test_r3_a_passed_schedule_is_shown_in_utc_and_holds(server, monkeypatch, capsys, stop_at):
    code, text = preflight(server, monkeypatch, capsys, "dunia", **SOUND, stop_at=datetime.fromisoformat(stop_at))
    assert code == 3 and "berhenti 2026-01-01 00:00 UTC, sudah lewat" in text
    assert "berhenti terjadwal sejak 2026-01-01 00:00 UTC" in keep(server) and server.fake.posts == []


def test_r3_every_hold_of_the_keeper_is_seen_before_it_starts(server, monkeypatch, capsys):
    server.changes |= SOUND
    code, text = preflight(server, monkeypatch, capsys, "dunia", live=False)
    assert code == 3 and "izin membayar  mati" in text
    server.changes["live"] = True
    keep(server)
    server.clock.elapsed += HOUR
    ledger = server.ledger()
    ledger.stop_paid("uji")
    ledger.close()
    code, text = preflight(server, monkeypatch, capsys, "dunia")
    assert code == 3 and "pengiriman berhenti: uji" in text and "pengiriman berhenti: uji" in keep(server)
    ledger = server.ledger()
    ledger.allow_paid()
    ledger.close()
    store = server.store()
    store.paused = True
    store.close()
    code, text = preflight(server, monkeypatch, capsys, "dunia")
    assert code == 3 and "dijeda operator" in text

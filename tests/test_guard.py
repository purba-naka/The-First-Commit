"""Integritas ledger: hilang, kosong, tertinggal, atau tidak ikut backup. Semua provider dan jam tiruan."""

import json
import sqlite3

import pytest

from first_commit import cli
from first_commit.backup import INDEX, LEDGER, BackupRejected, create_backup, readiness, restore_backup
from first_commit.guard import unrecorded
from first_commit.keeper import outlook
from first_commit.live import LiveNotReady
from first_commit.runs import create_natural_run, reopen
from first_commit.worlds.natural_types import NaturalConfig
from natural_helpers import make_natural
from test_before_live import keep, server  # noqa: F401
from test_keeper import DAY

HOUR = 3600


def copy_database(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    old, new = sqlite3.connect(source), sqlite3.connect(target)
    try:
        old.backup(new)
    finally:
        old.close()
        new.close()


def remove(path):
    for suffix in ("", "-wal", "-shm"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)


def ledger_missing(server, saved):
    remove(server.book)


def ledger_zero_bytes(server, saved):
    remove(server.book)
    server.book.write_bytes(b"")


def ledger_new_and_empty(server, saved):
    remove(server.book)
    server.ledger().close()


def ledger_behind(server, saved):
    remove(server.book)
    copy_database(saved, server.book)


def ledger_unreadable(server, saved):
    remove(server.book)
    server.book.write_bytes(b"bukan sqlite" * 100)


DAMAGE = [ledger_missing, ledger_zero_bytes, ledger_new_and_empty, ledger_behind]


def two_days(server, tmp_path):
    keep(server)
    saved = tmp_path / "ledger-hari-1.sqlite"
    copy_database(server.book, saved)
    server.clock.elapsed += HOUR
    keep(server)
    server.clock.elapsed += HOUR
    assert server.days() == 2 and len(server.fake.posts) == 20
    return saved


@pytest.mark.parametrize("damage", DAMAGE)
def test_the_keeper_sends_nothing_without_the_full_spending_record(server, tmp_path, damage):
    saved = two_days(server, tmp_path)
    damage(server, saved)
    lost = 10 if damage is ledger_behind else 20
    note = keep(server)
    assert f"tertahan: ledger hilang atau tertinggal: {lost} permintaan dunia" in note
    assert len(server.fake.posts) == 20 and server.days() == 2
    assert not readiness(server.book, server.clock)["ready"]
    found = outlook(server.access(), server.runs, "dunia", server.clock)
    assert any("tertinggal" in wrong for wrong in found.wrong)


@pytest.mark.parametrize("damage", DAMAGE)
def test_a_new_cycle_does_not_refill_a_lost_budget(server, tmp_path, damage):
    saved = two_days(server, tmp_path)
    damage(server, saved)
    server.clock.elapsed += 31 * DAY
    assert "tertinggal" in keep(server)
    assert len(server.fake.posts) == 20 and server.days() == 2


def test_an_unreadable_ledger_stops_the_keeper(server, tmp_path):
    ledger_unreadable(server, two_days(server, tmp_path))
    assert "tertahan" in keep(server)
    assert len(server.fake.posts) == 20 and server.days() == 2


def test_the_right_ledger_lets_the_world_continue(server, tmp_path):
    two_days(server, tmp_path)
    current = tmp_path / "ledger-terkini.sqlite"
    copy_database(server.book, current)
    remove(server.book)
    assert "tertinggal" in keep(server)
    copy_database(current, server.book)
    assert "hari 3" in keep(server)
    assert len(server.fake.posts) == 30


def test_a_second_world_cannot_start_on_an_empty_ledger(server, tmp_path):
    two_days(server, tmp_path)
    remove(server.book)
    config = NaturalConfig(mode="live", days=5, energy_ae=500_000, refill="tabungan")
    with pytest.raises(LiveNotReady, match="20 permintaan dunia"):
        create_natural_run(server.runs, config, server.clock, access=server.access(), run_id="kedua")
    assert not (server.runs / "kedua").exists()
    with pytest.raises(LiveNotReady, match="tertinggal"):
        reopen(server.runs / "dunia", server.clock, server.access())
    assert len(server.fake.posts) == 20


def test_a_world_outside_the_default_folder_is_still_a_witness(server, tmp_path):
    two_days(server, tmp_path)
    moved = tmp_path / "lain"
    server.runs.rename(moved)
    remove(server.book)
    assert unrecorded([server.runs], server.book) == {}
    access = server.access()
    access = type(access)(access.settings, access.client, access.ledger_path, runs_dir=moved)
    with pytest.raises(LiveNotReady, match="20 permintaan dunia"):
        reopen(moved / "dunia", server.clock, access)


def test_a_paid_request_marked_free_in_the_ledger_is_a_gap(server, tmp_path):
    two_days(server, tmp_path)
    book = sqlite3.connect(server.book)
    book.execute(
        "UPDATE reservations SET status = 'released' WHERE attempt_id = (SELECT attempt_id FROM reservations LIMIT 1)"
    )
    book.commit()
    book.close()
    assert unrecorded([server.runs], server.book) == {"dunia": 1}


def test_a_damaged_world_record_is_not_ignored(server, tmp_path):
    two_days(server, tmp_path)
    broken = server.runs / "rusak"
    broken.mkdir()
    (broken / "world.sqlite").write_bytes(b"bukan sqlite" * 100)
    assert unrecorded([server.runs], server.book) == {"rusak": 0}
    assert "catatan biaya rusak tidak terbaca" in keep(server)
    assert len(server.fake.posts) == 20


def test_a_first_start_with_no_worlds_needs_no_ledger(server):
    assert readiness(server.book, server.clock) == {"ready": True, "reasons": []}
    assert "hari 1" in keep(server)


@pytest.mark.parametrize("damage", DAMAGE)
def test_no_backup_is_published_without_the_full_spending_record(server, tmp_path, damage):
    saved = two_days(server, tmp_path)
    damage(server, saved)
    target = tmp_path / "cadangan"
    with pytest.raises(BackupRejected, match="tertinggal"):
        create_backup(target, server.runs, server.book, server.clock)
    assert not target.exists() and not target.with_name("cadangan.sebagian").exists()


def test_fixture_worlds_back_up_without_a_live_ledger(tmp_path, server):
    (tmp_path / "latihan" / "satu").mkdir(parents=True)
    engine = make_natural(path=tmp_path / "latihan" / "satu" / "world.sqlite", clock=server.clock, days=2)
    engine.step_day()
    engine.close()
    index = create_backup(tmp_path / "cadangan", tmp_path / "latihan", tmp_path / "tidak-ada.sqlite", server.clock)
    assert LEDGER not in index.files


def without_ledger(source):
    (source / LEDGER).unlink()
    index = json.loads((source / INDEX).read_text(encoding="utf-8"))
    del index["files"][LEDGER]
    (source / INDEX).write_text(json.dumps(index), encoding="utf-8")


def test_restoring_a_backup_without_a_ledger_warns_and_stays_closed(server, tmp_path):
    two_days(server, tmp_path)
    create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    without_ledger(tmp_path / "cadangan")
    new = tmp_path / "pulih"
    book = new / "private" / "billing.sqlite"
    found = restore_backup(tmp_path / "cadangan", new / "runs", book, server.clock)
    assert not found["ledger"] and "20 permintaan dunia" in found["gap"]
    assert not readiness(book, server.clock)["ready"]
    server.runs, server.book = new / "runs", book
    assert "tertinggal" in keep(server)
    assert len(server.fake.posts) == 20


def test_restoring_a_complete_backup_reports_no_gap(server, tmp_path):
    two_days(server, tmp_path)
    create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    new = tmp_path / "pulih"
    found = restore_backup(tmp_path / "cadangan", new / "runs", new / "private" / "billing.sqlite", server.clock)
    assert found["gap"] is None


def test_the_check_command_names_the_gap(server, tmp_path, monkeypatch, capsys):
    two_days(server, tmp_path)
    remove(server.book)
    monkeypatch.chdir(tmp_path)
    cli.main(["check"])
    said = capsys.readouterr().out
    assert "jalankan mode offline saja" in said and "20 permintaan dunia" in said

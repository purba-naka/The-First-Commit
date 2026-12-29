"""Koreksi operasional sebelum pilot: biaya susulan, latihan 4 dan 6, statistik 72 hari.

Semua memakai jam tiruan, provider tiruan dan database sementara. Program terkunci tidak diubah.
"""

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from first_commit import cli
from first_commit.aether import Ledger
from first_commit.backup import create_backup, restore_backup
from first_commit.keeper import Keeper, keep_profile
from first_commit.models import Usage
from first_commit.providers.cosmosin import request_key
from first_commit.runs import open_store
from first_commit.scenario import load_natural_fixture
from helpers import FakeClock
from test_before_live import keep, server  # noqa: F401
from test_guard import remove

HOUR = 3600
ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "experiments" / "pilot-3-hari"
LOCKED = {"rancangan.md": "ab24838f2e077b4bb0e94f9400532f1b4774cf54", "evaluasi.py": "f362fe347167e9de6d52a8dddd11d3a384426c83"}
LATE_BILL = {
    "request_id": "req_cos_telat", "final_state": "completed", "tokens_prompt": 900, "tokens_cached": 0,
    "tokens_completion": 120, "total_cost": 0.000101,
}


def script(name, *args):
    env = {**os.environ, "PYTHONUTF8": "1"}
    done = subprocess.run(
        [sys.executable, str(PILOT / name), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT
    )
    return done.stdout + done.stderr, done.returncode


def official(server, days=3):
    return script("evaluasi.py", server.runs / "dunia", server.book, "--days", days)


def appendix(server, days=3):
    said, code = script("lampiran.py", server.runs / "dunia", server.book, "--days", days)
    assert code == 0, said
    return said


def checked(server, stage, *more):
    return script("periksa_ledger.py", server.book, "--tahap", stage, *more)


def three_days(server, timeout=None):
    """Tiga hari, 30 permintaan, masing-masing 101 Æ. Pada hari 2 permintaan a01 bisa timeout."""
    assert "hari 1" in keep(server)
    server.clock.elapsed += HOUR
    if timeout:
        lost = {"a01": True}

        def answer(body):
            return {"drop": True, "body": {}} if lost.pop(json.loads(body["messages"][-1]["content"])["you"], None) else None

        server.fake.answer = answer
    assert "hari 2" in keep(server)
    server.clock.elapsed += HOUR
    held = None
    if timeout:
        ledger = server.ledger()
        (held,) = ledger.pending()
        if timeout == "dilepas":
            ledger.release(held, "dashboard: tidak ditagih")
        ledger.close()
        if timeout == "dibayar":
            server.fake.generations[request_key(held)] = LATE_BILL
    assert "hari 3" in keep(server)
    assert len(server.fake.posts) == 30 and server.days() == 3
    return held


def edit(path, *statements):
    db = sqlite3.connect(path)
    for sql, values in statements:
        db.execute(sql, values)
    db.commit()
    db.close()


def lines_of(text, start):
    return [line for line in text.splitlines() if line.startswith(start)]


def test_normal_thirty_requests_match_on_both_sides(server):
    three_days(server)
    said, code = official(server)
    assert code == 0 and "LULUS  biaya tiap permintaan cocok  0 berbeda, 3030 dan 3030 Æ" in said
    found = appendix(server)
    assert "   30 transaksi, 3030 Æ" in found and "ledger final hari 1..3: 3030 Æ" in found
    assert "selisih 0 Æ, terjelaskan sebagai biaya susulan 0 Æ" in found
    assert "belum terjelaskan: bersih 0 Æ, mutlak per ID 0 Æ dari 0 ID" in found


def test_a_timeout_paid_later_is_explained_but_the_official_result_stays(server):
    held = three_days(server, "dibayar")
    said, code = official(server)
    assert code == 1
    assert "GAGAL  biaya tiap permintaan cocok  0 berbeda, 2929 dan 3030 Æ" in said
    assert "LULUS  tanpa jawaban <= 5%  1/30 = 3.3%" in said
    found = appendix(server)
    assert "   29 transaksi, 2929 Æ" in found
    assert "dibayar susulan: 1 transaksi, 101 Æ" in found
    assert f"{held} hari 2:" in found and "final 101 Æ, id tagihan tercatat req_cos_telat" in found
    assert "ledger final hari 1..3: 3030 Æ" in found and "dunia saat dicatat: 2929 Æ" in found
    assert "selisih 101 Æ, terjelaskan sebagai biaya susulan 101 Æ" in found
    assert "belum terjelaskan: bersih 0 Æ, mutlak per ID 0 Æ dari 0 ID" in found
    assert "masih menggantung: 0 transaksi" in found and "dibebaskan dengan bukti: 0" in found
    assert "konfirmasi provider per ID: belum diverifikasi ke provider" in found
    assert "per kesempatan, hari 1..3: 1/30 = 3.3% (alasan: timeout 1)" in found
    (a01,) = lines_of(found, "   a01  ")
    assert "biaya historis 202 Æ, susulan 101 Æ, belum diketahui 0" in a01 and "unavailable 1" in a01


@pytest.mark.parametrize("ending", ["tak_pasti", "dilepas"])
def test_an_unclear_timeout_is_never_counted_as_free(server, ending):
    held = three_days(server, ending)
    said, code = official(server)
    found = appendix(server)
    assert code == (1 if ending == "tak_pasti" else 0)
    if ending == "tak_pasti":
        assert "GAGAL  tidak ada biaya belum jelas  1" in said
        assert "masih menggantung: 1 transaksi" in found and "nilainya belum diketahui (bukan nol)" in found
        assert f"{held} hari 2: status unknown" in found and "dibebaskan dengan bukti: 0" in found
        assert "ditambah 1 transaksi bernilai belum diketahui" in found
    else:
        assert "LULUS  tidak ada biaya belum jelas  0" in said
        assert "LULUS  biaya tiap permintaan cocok  0 berbeda, 2929 dan 2929 Æ" in said
        assert "dibebaskan dengan bukti: 1 transaksi, 0 Æ" in found and "bukti 'dashboard: tidak ditagih'" in found
        assert "masih menggantung: 0 transaksi" in found and "ditambah" not in found
    assert "ledger final hari 1..3: 2929 Æ" in found and "dibayar susulan: 0 transaksi" in found


def test_two_wrong_costs_that_cancel_out_are_both_seen(server):
    three_days(server)
    ups = [(f"dunia/{a}-d001-a1", change) for a, change in (("a01", 50), ("a02", -50))]
    edit(server.book, *[("UPDATE settlements SET actual_ae = actual_ae + ? WHERE attempt_id = ?", (c, a)) for a, c in ups])
    found = appendix(server)
    assert "berbeda nominal: 2" in found and "selisih 0 Æ" in found
    assert "dunia/a01-d001-a1 hari 1: dunia 101 Æ ×1, ledger settled 151 Æ" in found
    assert "dunia/a02-d001-a1 hari 1: dunia 101 Æ ×1, ledger settled 51 Æ" in found
    assert "belum terjelaskan: bersih 0 Æ, mutlak per ID 100 Æ dari 2 ID" in found
    assert official(server)[1] == 1


def test_missing_double_wrong_run_and_outside_window_are_kept_apart(server):
    three_days(server)
    moved, gone = "dunia/a03-d001-a1", "dunia/a02-d001-a1"
    edit(
        server.book,
        *[(f"DELETE FROM {t} WHERE attempt_id = ?", (gone,)) for t in ("settlements", "transitions", "reservations")],
        *[(f"UPDATE {t} SET attempt_id = 'lain/a03-d001-a1' WHERE attempt_id = ?", (moved,)) for t in ("settlements", "transitions")],
        ("UPDATE reservations SET attempt_id = 'lain/a03-d001-a1', run_id = 'lain' WHERE attempt_id = ?", (moved,)),
        *[
            ("INSERT INTO reservations SELECT ?, ?, cycle_id, pool, world_id, run_id, owner_id, pricing_version, reserved_ae, status "
             "FROM reservations WHERE attempt_id = 'dunia/a04-d001-a1'", (new, decision))
            for new, decision in (("dunia/a04-d001-a2", "a04-d001"), ("dunia/a05-d009-a1", "a05-d009"))
        ],
        *[
            ("INSERT INTO settlements SELECT ?, actual_ae, NULL, usage, settled_at FROM settlements WHERE attempt_id = 'dunia/a04-d001-a1'", (new,))
            for new in ("dunia/a04-d001-a2", "dunia/a05-d009-a1")
        ],
    )
    world = sqlite3.connect(server.runs / "dunia" / "world.sqlite")
    body, at = next(
        (b, t) for b, t in world.execute("SELECT body, recorded_at FROM events ORDER BY seq")
        if json.loads(b)["kind"] == "attempt_recorded" and json.loads(b)["payload"]["attempt_id"] == "a06-d002-a1"
    )
    world_id = json.loads(body)["world_id"]
    copy = {**json.loads(body), "event_id": "salinan-uji", "seq": world.execute("SELECT MAX(seq) + 1 FROM events").fetchone()[0]}
    world.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (copy["seq"], copy["event_id"], json.dumps(copy), at))
    world.commit()
    world.close()

    found = appendix(server, days=2)
    expected = {
        "hilang dari ledger: 1": "dunia/a02-d001-a1 hari 1: dunia 101 Æ ×1, ledger tidak ada",
        "run, dunia, keputusan atau individu tidak cocok: 1": "dunia/a03-d001-a1 hari 1: dunia 101 Æ ×1, ledger lain/a03-d001-a1 (run lain, {world_id}/a03)".format(world_id=world_id),
        "ganda di event dunia: 1": "dunia/a06-d002-a1 hari 2: dunia 101 Æ ×2, ledger settled 101 Æ",
        "ganda di ledger (keputusan sama, ID lain): 1, final 101 Æ": "dunia/a04-d001-a2: settled 101 Æ",
        "di ledger tetapi belum dapat dipetakan ke hari: 1, final 101 Æ": "dunia/a05-d009-a1: settled 101 Æ",
    }
    for heading, entry in expected.items():
        assert f"   {heading}\n     {entry}\n" in found
    assert "di luar hari 1..2: 10 transaksi, final 1010 Æ (tidak dinilai)" in found
    for name in ("a02-d001-a1", "a03-d001-a1", "a06-d002-a1", "a04-d001-a2", "a05-d009-a1"):
        assert len([line for line in found.splitlines() if name in line]) == 1, name
    assert "   19 transaksi, 1919 Æ" in found and "ledger final hari 1..2: 1717 Æ" in found
    assert "belum terjelaskan: bersih -202 Æ, mutlak per ID 202 Æ dari 2 ID" in found
    assert "seluruh run dunia di ledger: 3030 Æ ($0.003030) = hari dinilai" in found and "TIDAK SAMA" not in found


def test_the_same_id_in_another_world_does_not_hide_a_missing_bill(server):
    three_days(server)
    lost = "dunia/a02-d001-a1"
    edit(
        server.book,
        ("UPDATE reservations SET attempt_id = 'kedua/a02-d001-a1', run_id = 'kedua', world_id = 'dunia-kedua', "
         "owner_id = 'dunia-kedua/a02' WHERE attempt_id = ?", (lost,)),
        *[(f"UPDATE {t} SET attempt_id = 'kedua/a02-d001-a1' WHERE attempt_id = ?", (lost,)) for t in ("settlements", "transitions")],
    )
    found = appendix(server)
    assert f"   hilang dari ledger: 1\n     {lost} hari 1: dunia 101 Æ ×1, ledger tidak ada\n" in found
    assert "run, dunia, keputusan atau individu tidak cocok: 0" in found and "kedua" not in found


def test_a_bill_charged_to_the_wrong_individual_is_not_a_match(server):
    three_days(server)
    edit(server.book, ("UPDATE reservations SET owner_id = replace(owner_id, 'a02', 'a07') WHERE attempt_id = 'dunia/a02-d001-a1'", ()))
    found = appendix(server)
    assert "run, dunia, keputusan atau individu tidak cocok: 1" in found and "mutlak per ID 101 Æ dari 1 ID" in found


@pytest.mark.parametrize("damage", ["nominal", "riwayat"])
def test_a_late_bill_without_a_matching_history_stays_unexplained(server, damage):
    held = three_days(server, "dibayar")
    if damage == "nominal":
        edit(server.book, ("UPDATE settlements SET actual_ae = 140 WHERE attempt_id = ?", (held,)))
    else:
        edit(server.book, ("DELETE FROM transitions WHERE attempt_id = ? AND status = 'unknown'", (held,)))
    found, amount = appendix(server), 140 if damage == "nominal" else 101
    assert "dibayar susulan: 0 transaksi" in found and "status akhir tidak didukung riwayat ledger: 1" in found
    assert f"belum terjelaskan: bersih {amount} Æ, mutlak per ID {amount} Æ dari 1 ID" in found


def test_drill_6_a_clean_stop_can_be_reopened(server, monkeypatch, capsys):
    keep(server)
    assert checked(server, "sebelum") == (checked(server, "sebelum")[0], 0)
    monkeypatch.chdir(server.book.parent.parent)
    assert cli.main(["stop-paid", "--reason", "latihan"]) == 0
    assert "pengiriman berbayar: berhenti, latihan" in capsys.readouterr().out
    server.clock.elapsed += HOUR
    assert "pengiriman berhenti: latihan" in keep(server) and len(server.fake.posts) == 10
    said, code = checked(server, "buka", "--kiriman", 10)
    assert code == 0 and "AMAN    boleh allow-paid tanpa --note" in said and "penghentian   'latihan'" in said
    assert cli.main(["allow-paid"]) == 0
    assert "hari 2" in keep(server) and len(server.fake.posts) == 20
    ledger = server.ledger()
    ids = [a["attempt_id"] for a in ledger.statement()["attempts"]]
    assert len(ids) == len(set(ids)) == 20 and ledger.stop_reason is None
    ledger.close()


def test_drill_6_a_new_anomaly_keeps_sending_closed(server, monkeypatch, capsys):
    keep(server)
    monkeypatch.chdir(server.book.parent.parent)
    cli.main(["stop-paid", "--reason", "latihan"])
    ledger = server.ledger()
    first = ledger.statement()["attempts"][0]["attempt_id"]
    ledger.settle(first, Usage(input_tokens=900, output_tokens=120), "req_cos_lain", Decimal("0.000202"))
    assert ledger.stop_reason == "latihan"
    ledger.close()
    said, code = checked(server, "buka", "--kiriman", 10)
    assert code == 1 and "JANGAN  1 anomali terbuka" in said and "settlement_conflict" in said
    capsys.readouterr()
    assert cli.main(["allow-paid"]) == 1
    assert "masih ada anomali" in capsys.readouterr().err
    server.clock.elapsed += HOUR
    assert "pengiriman berhenti: latihan" in keep(server) and len(server.fake.posts) == 10
    shutil.copyfile(server.book, server.book.with_name("bahaya.sqlite"))
    monkeypatch.setattr(cli, "LIVE_LEDGER", Path("private") / "bahaya.sqlite")
    assert cli.main(["allow-paid", "--note", "latihan"]) == 0
    danger = Ledger(server.book.with_name("bahaya.sqlite"), "live", server.clock)
    assert danger.stop_reason is None and danger.statement()["anomalies"][0]["resolution"] == "latihan"
    danger.close()


def test_drill_6_an_older_stop_is_not_taken_over(server, monkeypatch, capsys):
    keep(server)
    ledger = server.ledger()
    ledger.stop_paid("provider quota_exceeded")
    ledger.close()
    said, code = checked(server, "sebelum")
    assert code == 1 and "sudah ada penghentian 'provider quota_exceeded'" in said
    monkeypatch.chdir(server.book.parent.parent)
    cli.main(["stop-paid", "--reason", "latihan"])
    assert "berhenti, provider quota_exceeded" in capsys.readouterr().out
    said, code = checked(server, "buka", "--kiriman", 10)
    assert code == 1 and "bukan milik latihan, jangan dibuka" in said
    server.clock.elapsed += HOUR
    assert "pengiriman berhenti: provider quota_exceeded" in keep(server) and len(server.fake.posts) == 10
    shutil.copyfile(server.book, server.book.with_name("bahaya.sqlite"))
    monkeypatch.setattr(cli, "LIVE_LEDGER", Path("private") / "bahaya.sqlite")
    assert cli.main(["allow-paid"]) == 0
    danger = Ledger(server.book.with_name("bahaya.sqlite"), "live", server.clock)
    assert danger.stop_reason is None
    danger.close()


def digest(*paths):
    return [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]


def test_drill_4_losing_the_ledger_in_a_live_copy(server, tmp_path, monkeypatch, capsys):
    keep(server)
    server.clock.elapsed += HOUR
    keep(server)
    sources = [server.book, server.runs / "dunia" / "world.sqlite"]
    before = digest(*sources)
    create_backup(tmp_path / "cadangan", server.runs, server.book, server.clock)
    copy = tmp_path / "uji-pulih"
    book = copy / "private" / "billing.sqlite"
    assert restore_backup(tmp_path / "cadangan", copy / "runs", book, server.clock)["gap"] is None
    remove(book)
    monkeypatch.chdir(copy)
    capsys.readouterr()
    assert cli.main(["check"]) == 0
    said = capsys.readouterr().out
    assert "jalankan mode offline saja" in said and "20 permintaan dunia tidak ada di ledger" in said
    assert cli.main(["backup", "--to", str(tmp_path / "latihan4")]) == 1
    assert "tertinggal" in capsys.readouterr().err and not (tmp_path / "latihan4").exists()
    real = server.runs, server.book
    server.runs, server.book = copy / "runs", book
    assert "tertahan: ledger hilang atau tertinggal" in keep(server)
    server.runs, server.book = real
    assert len(server.fake.posts) == 20 and digest(*sources) == before


def test_the_life_pool_bounds_spending_in_the_pilot_window(server):
    server.changes.update(cycle_cap_usd=Decimal(4), run_cap_usd=Decimal(2), run_cap_calls=7200)
    assert keep_profile(server.access().settings, 60).errors == []
    keep(server)
    store = server.store()
    owner = f"{store.manifest().world_id}/a01"
    store.close()
    released, personal = {}, {}
    for hours in (0, 23.9, 47.9, 71.5, 95.9):
        server.clock.elapsed = hours * HOUR
        ledger = Ledger.read_only(server.book, server.clock)
        released[hours] = next(p["released_ae"] for p in ledger.capacity()["pools"] if p["pool"] == "life")
        personal[hours] = ledger.available("agent", owner) + 101
        ledger.close()
    assert released == {0: 80_000, 23.9: 80_000, 47.9: 160_000, 71.5: 240_000, 95.9: 320_000}
    assert personal == {0: 6_666, 23.9: 6_666, 47.9: 13_333, 71.5: 20_000, 95.9: 26_666}


def seventy_two_days(root):
    clock = FakeClock()
    keeper = Keeper(root, "dunia", 47, 60, clock, None, load_natural_fixture("natural_observe_demo"), log=lambda line: None)
    while True:
        if (root / "dunia" / "world.sqlite").is_file():
            store = open_store(root / "dunia", clock)
            day = store.checkpoint().day
            store.close()
            if day >= 72:
                return root / "dunia", root / "dunia" / "billing-fixture.sqlite"
        keeper.run(turns=1)


def test_a_seventy_two_day_world_has_three_full_blocks(tmp_path):
    world, book = seventy_two_days(tmp_path / "runs")
    said, code = script("evaluasi.py", world, book)
    assert code == 0 and "LULUS  72 hari ditutup berurutan  72" in said
    found, code = script("lampiran.py", world, book)
    assert code == 0 and "ledger fixture (biaya sintetis)" in found
    parts = found.split("\nhari ")[1:]
    assert [p.split(":")[0] for p in parts] == ["1-24", "25-48", "49-72"]
    for part in parts:
        assert "hari ditutup 24 dari 24" in part
        assert [line[3:6] for line in part.splitlines() if line.startswith("   a")] == [f"a{n:02d}" for n in range(1, 11)]


def test_days_that_never_ran_are_not_zero(server):
    three_days(server)
    said, code = official(server, days=72)
    assert code == 1 and "GAGAL  72 hari ditutup berurutan  3" in said
    found = appendix(server, days=72)
    later = found.split("\nhari 25-48: ")[1]
    assert later.startswith("hari ditutup 0 dari 24") and "tidak ada kesempatan di blok ini, data tidak tersedia (bukan nol)" in later
    assert "   a01  tidak ada kesempatan, data tidak tersedia (bukan nol)" in later


def blob(path):
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_reporting_changes_no_source_and_the_locked_files_are_intact(server):
    three_days(server, "dibayar")
    sources = [server.runs / "dunia" / n for n in ("world.sqlite", "manifest.json")] + [server.book, *(PILOT / n for n in LOCKED)]
    before = digest(*sources)
    official(server)
    appendix(server)
    for stage in ("lihat", "sebelum", "buka"):
        checked(server, stage, "--kiriman", 30)
    assert digest(*sources) == before
    assert {name: blob(PILOT / name) for name in LOCKED} == LOCKED

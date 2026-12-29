"""Koreksi operasional sebelum pilot: biaya susulan, latihan 4 dan 6, statistik 72 hari.

Semua memakai jam tiruan, provider tiruan dan database sementara. Program terkunci tidak diubah.
"""

import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from fake_cosmosin import completion, failure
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
from test_keeper import QUIET, Server

HOUR = 3600
PROFILE = {"cycle_cap_usd": Decimal(4), "run_cap_usd": Decimal(2), "run_cap_calls": 7200}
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
    before = tree(world)
    said, code = script("evaluasi.py", world, book)
    assert code == 0 and "LULUS  72 hari ditutup berurutan  72" in said
    found, code = script("lampiran.py", world, book)
    assert code == 0 and "ledger fixture (biaya sintetis)" in found
    parts = found.split("\nhari ")[1:]
    assert [p.split(":")[0] for p in parts] == ["1-24", "25-48", "49-72"]
    for part in parts:
        assert "hari ditutup 24 dari 24" in part
        assert [line[3:6] for line in part.splitlines() if line.startswith("   a")] == [f"a{n:02d}" for n in range(1, 11)]
        assert "gangguan per kesempatan: " in part and "gangguan per percobaan akses provider: " in part
    assert script("evaluasi.py", world, book) == (said, 0) and tree(world) == before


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


# Blok panduan dijalankan apa adanya. Hanya sudo dan jalur program yang diganti dengan pembungkus di folder sementara.


def guide_block(marker):
    guide = (PILOT / "KOREKSI-OPERASIONAL.md").read_text(encoding="utf-8")
    (found,) = [b.split("```")[0] for b in guide.split("```bash\n")[1:] if b.startswith(f"# {marker}\n")]
    return found


def bash():
    if os.name != "nt":
        return "bash"
    git = Path(subprocess.run(["git", "--exec-path"], capture_output=True, text=True, check=True).stdout.strip())
    return str(git.parents[2] / "usr" / "bin" / "bash.exe")


def shell_path(path):
    text = Path(path).as_posix()
    return f"/{text[0].lower()}{text[2:]}" if text[1:2] == ":" else text


def tree(folder):
    """Isi semua berkas. Pembaca SQLite boleh meninggalkan -shm dan -wal kosong, tetapi -wal berisi berarti ada yang menulis."""
    files = [p for p in sorted(folder.rglob("*")) if p.is_file()]
    assert not [p for p in files if p.name.endswith("-wal") and p.stat().st_size]
    return {p.relative_to(folder).as_posix(): digest(p)[0] for p in files if not p.name.endswith(("-shm", "-wal"))}


SUDO = """#!/usr/bin/env bash
shift 2
if [ "$1" = cp ] && [ "$RUSAK" = salin-gagal ]; then exit 1; fi
if [ "$1" = cp ] && [ "$RUSAK" = salin-sebagian ]; then mkdir -p "${@: -1}"; exit 0; fi
if [ "$1" = mktemp ] && [ "$RUSAK" = tanpa-folder ]; then exit 0; fi
exec "$@"
"""
FIRST_COMMIT = """#!/usr/bin/env bash
echo "$PWD|$*" >> "$CATATAN"
if [ "$1" = backup ] && [ "$RUSAK" = backup-lolos ]; then echo "ledger hilang atau tertinggal"; exit 0; fi
if [ "$1" = backup ] && [ "$RUSAK" = backup-galat-lain ]; then echo "gagal: disk penuh"; exit 1; fi
if [ "$1" = check ] && [ "$RUSAK" = check-diam ]; then echo "siap live"; exit 0; fi
exec "$PY" -c 'import sys; from first_commit.cli import main; sys.exit(main())' "$@"
"""


class Shell:
    """Direktori awal berisi ledger sintetis: korban bila sebuah blok tetap berjalan sesudah gagal."""

    def __init__(self, root, world):
        self.root, self.world = root, world
        self.bin, self.lab, self.start = root / "bin", root / "uji", root / "awal"
        for folder in (self.bin, self.lab, self.start / "private", self.start / "runs"):
            folder.mkdir(parents=True)
        (self.start / "private" / "billing.sqlite").write_text("ledger sintetis", encoding="utf-8")
        python = shell_path(sys.executable)
        for name, text in {
            "sudo": SUDO, "first-commit": FIRST_COMMIT, "py": f"#!/usr/bin/env bash\nexec '{python}' \"$@\"\n",
            "periksa": f"#!/usr/bin/env bash\nexec '{python}' '{shell_path(PILOT)}/periksa_ledger.py' \"$@\"\n",
        }.items():
            (self.bin / name).write_text(text, encoding="utf-8", newline="\n")
            (self.bin / name).chmod(0o755)
        self.log = root / "catatan.txt"

    def run(self, marker, backup, broken="", lab=None):
        values = {
            "BACKUP": shell_path(backup), "UJI": shell_path(lab or self.lab), "PY": shell_path(self.bin / "py"),
            "FC": shell_path(self.bin / "first-commit"), "PILOT": shell_path(PILOT), "LEDGER": shell_path(self.world.book),
            "PERIKSA": f"sudo -u firstcommit {shell_path(self.bin / 'periksa')}", "CATATAN": shell_path(self.log),
            "RUSAK": broken, "PYTHONUTF8": "1",
        }
        head = "".join(f"export {name}='{value}'\n" for name, value in values.items())
        text = f"{head}export PATH='{shell_path(self.bin)}':/usr/bin:$PATH\n{guide_block(marker)}"
        (self.root / "blok.sh").write_text(text, encoding="utf-8", newline="\n")
        self.log.unlink(missing_ok=True)
        kept = tree(self.start), tree(self.world.root)
        done = subprocess.run(
            [bash(), shell_path(self.root / "blok.sh")], cwd=self.start, capture_output=True, text=True, encoding="utf-8"
        )
        assert (tree(self.start), tree(self.world.root)) == kept
        return done.stdout, done.stderr, done.returncode

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    """Dunia live bernama pilot, 20 hari dan 200 transaksi, lalu satu hari lagi untuk backup kedua."""
    world = Server(tmp_path_factory.mktemp("pilot"))
    world.root = world.runs.parent
    world.changes.update(PROFILE)
    keeper = Keeper(world.runs, "pilot", 47, 60, world.clock, world.access, log=lambda line: None)
    for day in range(1, 22):
        assert f"hari {day} " in keeper.turn().note
        world.clock.elapsed += HOUR
        if day >= 20:
            create_backup(world.root / f"cadangan-{day}", world.runs, world.book, world.clock)
    assert len(world.fake.posts) == 210
    yield world
    world.fake.close()


@pytest.fixture
def shell(pilot, tmp_path):
    return Shell(tmp_path, pilot)


def test_drill_4_block_finds_two_hundred_bills_without_deleting_anything(shell, pilot):
    posts, folders = len(pilot.fake.posts), set()
    for _ in range(2):
        said, trouble, code = shell.run("LATIHAN 4", pilot.root / "cadangan-20")
        assert code == 0, said + trouble
        assert "ledger hilang atau tertinggal: 200 permintaan pilot tidak ada di ledger" in said
        assert "Backup tidak dibuat" in said and "LULUS latihan 4" in said.splitlines()[-1]
        check, backup = shell.calls()
        folder = check.split("|")[0]
        assert "/uji/latihan4." in folder and check.endswith("|check") and backup.startswith(f"{folder}|backup --to ")
        folders.add(folder)
    made = list(shell.lab.iterdir())
    assert len(folders) == len(made) == 2 and len(pilot.fake.posts) == posts
    for folder in made:
        assert [p.name for p in folder.iterdir()] == ["runs"]
    assert not any(word in guide_block("LATIHAN 4").split() for word in ("rm", "cd", "tfc", "keep"))


def broken_backup(shell, pilot, trouble):
    target = shell.root / "cadangan-rusak"
    shutil.copytree(pilot.root / "cadangan-20", target)
    if trouble == "tanpa-dunia":
        shutil.rmtree(target / "runs" / "pilot")
    elif trouble == "tanpa-ledger":
        index = json.loads((target / "backup.json").read_text(encoding="utf-8"))
        del index["files"]["private/billing.sqlite"]
        (target / "backup.json").write_text(json.dumps(index), encoding="utf-8")
        (target / "private" / "billing.sqlite").unlink()
    elif trouble == "berubah":
        with open(target / "runs" / "pilot" / "world.sqlite", "ab") as file:
            file.write(b"x")
    elif trouble == "tautan":
        (target / "runs" / "pilot" / "rahasia").symlink_to(pilot.book)
    return target


LINKS = [] if os.name == "nt" else ["tautan"]


@pytest.mark.parametrize("marker", ["LATIHAN 4", "EVALUASI AKHIR"])
@pytest.mark.parametrize("trouble", ["tanpa-dunia", "tanpa-ledger", "berubah", *LINKS])
def test_guide_blocks_stop_before_using_a_bad_backup(shell, pilot, marker, trouble):
    said, errors, code = shell.run(marker, broken_backup(shell, pilot, trouble))
    assert code != 0 and "BERHENTI" in errors and "LULUS latihan" not in said and "SELESAI" not in said
    assert shell.calls() == [] and list(shell.lab.iterdir()) == []


@pytest.mark.parametrize("marker", ["LATIHAN 4", "EVALUASI AKHIR"])
@pytest.mark.parametrize("trouble", ["backup-tidak-ada", "uji-tidak-ada", "tanpa-folder", "salin-gagal", "salin-sebagian"])
def test_guide_blocks_stop_when_the_copy_cannot_be_prepared(shell, pilot, marker, trouble):
    backup = pilot.root / ("tidak-ada" if trouble == "backup-tidak-ada" else "cadangan-20")
    lab = shell.root / "tidak-ada" if trouble == "uji-tidak-ada" else None
    said, errors, code = shell.run(marker, backup, trouble, lab)
    assert code != 0 and "BERHENTI" in errors and "LULUS latihan" not in said and "SELESAI" not in said
    assert shell.calls() == [] and not list(shell.lab.glob("*/hasil-resmi.txt"))


@pytest.mark.parametrize("trouble", ["check-diam", "backup-lolos", "backup-galat-lain"])
def test_drill_4_block_does_not_pass_on_the_wrong_answer(shell, pilot, trouble):
    said, errors, code = shell.run("LATIHAN 4", pilot.root / "cadangan-20", trouble)
    assert code != 0 and "BERHENTI" in errors and "LULUS latihan" not in said
    assert len(shell.calls()) == (1 if trouble == "check-diam" else 2)


def test_final_evaluation_block_never_reads_an_older_copy(shell, pilot):
    seen = []
    for day in (20, 21, 20):
        said, trouble, code = shell.run("EVALUASI AKHIR", pilot.root / f"cadangan-{day}")
        assert code == 0 and "kode resmi 1" in said, said + trouble
        (new,) = set(shell.lab.iterdir()) - set(seen)
        seen.append(new)
        result = (new / "hasil-resmi.txt").read_text(encoding="utf-8")
        assert f"hari ditutup {day}/72" in result and result.rstrip().endswith("kode 1")
        assert f"seluruh run pilot di ledger: {day * 1010} Æ" in (new / "lampiran.txt").read_text(encoding="utf-8")
        assert tree(new / "data") == tree(pilot.root / f"cadangan-{day}")


# Total ledger independen


def forty_bills(server):
    reply = completion(content=QUIET, cost=0.000199)
    reply["body"]["usage"].update(prompt_tokens=800, completion_tokens=420)
    server.fake.default = reply
    for day in range(1, 5):
        assert f"hari {day} " in keep(server)
        server.clock.elapsed += HOUR
    assert run_total(server) == (40, 7960)


def run_total(server, run="dunia"):
    db = sqlite3.connect(server.book)
    found = db.execute(
        "SELECT COUNT(*), SUM(actual_ae) FROM reservations JOIN settlements USING (attempt_id) WHERE run_id = ?", (run,)
    ).fetchone()
    db.close()
    return found


@pytest.mark.parametrize(("column", "value", "label"), [
    ("owner_id", "replace(owner_id, 'a02', 'a07')", "individu"),
    ("world_id", "'dunia-lain'", "dunia"),
    ("decision_id", "'a02-d099'", "keputusan"),
])
def test_a_wrong_identity_never_leaves_the_run_total(server, column, value, label):
    forty_bills(server)
    clean = lines_of(appendix(server, 4), "   a07  ")
    edit(server.book, (f"UPDATE reservations SET {column} = {value} WHERE attempt_id = 'dunia/a02-d001-a1'", ()))
    found = appendix(server, 4)
    assert run_total(server) == (40, 7960)
    assert "seluruh run dunia di ledger: 7960 Æ" in found and "(40 transaksi, dihitung langsung dari ledger)" in found
    assert "teratribusi ke hari dan individu, hari dinilai: 39 transaksi, 7761 Æ" in found
    assert "identitas bermasalah, tidak dibebankan ke individu mana pun: 1 transaksi, 199 Æ" in found
    assert "jumlah golongan 40 transaksi, 7960 Æ: cocok dengan total ledger" in found
    assert "tiap ID sekali, termasuk biaya susulan): 0 Æ" in found
    assert "masalah identitas: 1 transaksi, 199 Æ. Selisih nominal nol tidak menghapus masalah ini" in found
    assert f"final 199 Æ, tidak cocok: {label}" in found and "tercatat dengan run_id lain: 0 transaksi" in found
    assert lines_of(found, "   a07  ") == clean


@pytest.mark.parametrize("whole", [False, True])
def test_a_bill_moved_to_another_run_is_not_counted_here(server, whole):
    forty_bills(server)
    old, new = "dunia/a02-d001-a1", "lain/a02-d001-a1" if whole else "dunia/a02-d001-a1"
    edit(
        server.book,
        ("UPDATE reservations SET run_id = 'lain', attempt_id = ? WHERE attempt_id = ?", (new, old)),
        *[(f"UPDATE {t} SET attempt_id = ? WHERE attempt_id = ?", (new, old)) for t in ("settlements", "transitions")],
    )
    found = appendix(server, 4)
    assert run_total(server) == (39, 7761) and run_total(server, "lain") == (1, 199)
    assert "seluruh run dunia di ledger: 7761 Æ" in found and "jumlah golongan 39 transaksi, 7761 Æ: cocok" in found
    assert "masalah identitas: 0 transaksi, 0 Æ" in found
    assert "tercatat dengan run_id lain: 1 transaksi, 199 Æ (tidak masuk total run ini)" in found
    assert "tiap ID sekali, termasuk biaya susulan): -199 Æ" in found


def test_every_share_adds_up_when_all_problems_meet(server):
    forty_bills(server)
    copy = ("INSERT INTO reservations SELECT ?, ?, cycle_id, pool, world_id, run_id, owner_id, pricing_version, reserved_ae, "
            "status FROM reservations WHERE attempt_id = 'dunia/a04-d001-a1'")
    paid = ("INSERT INTO settlements SELECT ?, actual_ae, NULL, usage, settled_at FROM settlements WHERE attempt_id = 'dunia/a04-d001-a1'")
    edit(
        server.book,
        ("UPDATE reservations SET owner_id = replace(owner_id, 'a02', 'a07') WHERE decision_id IN ('a02-d001', 'a02-d004')", ()),
        *[(copy, (a, d)) for a, d in (("dunia/a04-d001-a2", "a04-d001"), ("aneh/a04-d001-a1", "a04-d001"), ("dunia/x", "x"))],
        *[(paid, (a,)) for a in ("dunia/a04-d001-a2", "aneh/a04-d001-a1", "dunia/x")],
    )
    found = appendix(server, 3)
    assert run_total(server) == (43, 8557)
    for text in (
        "seluruh run dunia di ledger: 8557 Æ", "hari dinilai: 29 transaksi, 5771 Æ", "di luar hari dinilai: 9 transaksi, 1791 Æ",
        "individu mana pun: 2 transaksi, 398 Æ", "ganda di ledger: 2 transaksi, 398 Æ", "tanpa pasangan di dunia: 1 transaksi, 199 Æ",
        "jumlah golongan 43 transaksi, 8557 Æ: cocok dengan total ledger",
    ):
        assert text in found, text


# Gangguan per percobaan


def test_trouble_is_shown_per_opportunity_and_per_attempt(server):
    replies = {
        (2, "a01"): {"drop": True, "body": {}}, (3, "a02"): failure(429, "rate_limit_exceeded"),
        (4, "a03"): failure(503, "service_unavailable"), (5, "a04"): failure(500, "galat_asing"), (6, "a05"): {"drop": True, "body": {}},
    }
    server.changes.update(PROFILE)
    day = [0]
    server.fake.answer = lambda body: replies.get((day[0], json.loads(body["messages"][-1]["content"])["you"]))
    for day[0] in range(1, 11):
        assert f"hari {day[0]} " in keep(server)
        server.clock.elapsed += HOUR
    world = sqlite3.connect(server.runs / "dunia" / "world.sqlite")
    for seq, body in world.execute("SELECT seq, body FROM events").fetchall():
        event = json.loads(body)
        p = event["payload"]
        if event["day"] != 9 or p.get("decision_id") not in {f"a{n:02d}-d009" for n in range(6, 11)}:
            continue
        if event["kind"] == "attempt_recorded":
            world.execute("DELETE FROM events WHERE seq = ?", (seq,))
        elif event["kind"] == "decision_made":
            p.update(outcome="budget_denied", reason="saldo_agent", valid=False, action=None)
            p["context"]["delivery"] = "tidak_dikirim"
            world.execute("UPDATE events SET body = ? WHERE seq = ?", (json.dumps(event), seq))
    world.commit()
    world.close()
    found = appendix(server, 72)
    total, first, second, _ = found.split("\n   gangguan per kesempatan: ")[1:]
    for part in (total, first):
        assert part.startswith("5/100 = 5,00%\n   gangguan per percobaan akses provider: 5/95 = 5,26%\n")
        assert "diterima provider 93, tidak pasti 2, dipastikan belum terkirim 0" in part
        assert "tidak mencoba provider 5, bukti ambigu 0" in part
    assert second.startswith("0/0, data tidak tersedia\n   gangguan per percobaan akses provider: 0/0, data tidak tersedia")


def appendix_module():
    spec = importlib.util.spec_from_file_location("lampiran", PILOT / "lampiran.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def made(outcome, reason=None, delivery=None, decision="a01-d001"):
    return {"decision_id": decision, "outcome": outcome, "reason": reason, "context": delivery and {"delivery": delivery}}


def bill(then, final=None):
    return {"decision": "a01-d001", "then": then, "row": {"actual_ae": final}}


@pytest.mark.parametrize(("payload", "item", "expected"), [
    (made("ok", None, "terkirim"), bill("settled", 101), "diterima"),
    (made("rate_limited", "rate_limit_exceeded", "terkirim"), bill("settled", 0), "diterima"),
    (made("unknown", "http_500", "terkirim"), bill("unknown"), "diterima"),
    (made("unavailable", "timeout", "tidak_pasti"), bill("unknown"), "tidak_pasti"),
    (made("unavailable", "timeout", "tidak_pasti"), bill("unknown", 101), "diterima"),
    (made("unavailable", "belum_terkirim", "tidak_dikirim"), bill("released"), "belum_terkirim"),
    (made("unknown"), bill("unknown"), "ambigu"),
    (made("unknown"), bill("unknown", 101), "diterima"),
    (made("unknown"), None, "ambigu"),
    (made("unknown", "gateway_terputus"), None, "ambigu"),
    (made("unknown"), bill("released"), None),
    (made("budget_denied", "saldo_agent", "tidak_dikirim"), None, None),
    (made("budget_denied", "stop_paid", "tidak_dikirim"), bill("released"), None),
    (made("local_block", "pemilik_tanpa_izin_api"), None, None),
])
def test_each_outcome_has_one_transport_evidence(payload, item, expected):
    assert appendix_module().access(payload, item) == expected


def test_unclear_and_missing_attempts_are_shown_apart():
    module = appendix_module()
    text = "\n".join(module.access_lines([made("ok", None, "terkirim", "x"), made("unknown"), made("local_block", None, None, "y")], []))
    assert "per kesempatan: 1/3 = 33,33%" in text and "akses provider: 0/1 = 0,00%" in text
    assert "tidak mencoba provider 1, bukti ambigu 1" in text and "bila yang ambigu ikut dihitung: 1/2 = 50,00%" in text
    text = "\n".join(module.access_lines([made("budget_denied", "saldo_agent"), made("local_block", None, None, "y")], []))
    assert "per kesempatan: 0/2 = 0,00%" in text and "akses provider: 0/0, data tidak tersedia" in text
    twice = [made("unavailable", "timeout", "tidak_pasti")] * 2
    assert "akses provider: 1/1 = 100,00%" in "\n".join(module.access_lines(twice, []))

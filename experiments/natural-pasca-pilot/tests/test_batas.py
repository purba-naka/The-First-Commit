"""Batas waktu, bukti biaya dan identitas. Menjaga lima temuan audit 03b4688 pada ketiga jenis sumber."""

import csv
import json
import sqlite3

import pytest

import analisis
import metrik
from first_commit.worlds.natural_prompt import RULES_OF_PROMPT
from first_commit.worlds.natural_types import BEINGS
from test_analisis import FIXTURE, ROOT, SEED_46, cases, excerpt_of, no_network, play, result, run, world  # noqa: F401

HISTORY_46 = SEED_46 / "natural_history.json"
COHORT = ("kelompok_pesan", "lokasi_tidak_dikenal_dalam_teks")


def saved(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def edited(source, path, change):
    body = json.loads(source.read_text(encoding="utf-8"))
    change(body["rows"] if isinstance(body, dict) else body)
    return saved(path, body)


def pick(rows, agent, day):
    return next(r for r in rows if (r["agent_id"], r["day"]) == (agent, day))


def report(tmp_path, name, *args):
    assert run(*args, out=tmp_path / name) == 0
    return result(tmp_path / name)


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp("demo")
    body = play(folder / "world.sqlite", demo=True, days=20)
    analisis_input = saved(folder / "ekspor" / "natural_history.json", {"rows": body["rows"]})
    return {"--history": analisis_input, "--world": folder / "world.sqlite", "--events": excerpt_of(folder / "world.sqlite", folder / "p" / "e.json")}


@pytest.mark.parametrize("flag", ["--history", "--world", "--events"])
def test_nothing_after_a_block_changes_that_block(flag, demo, tmp_path):
    text = [] if flag == "--history" else ["--allow-text"]
    long = report(tmp_path, "20", flag, demo[flag], "--from-day", 1, "--to-day", 20, *text)
    later = {c["id"]: c for c in cases(tmp_path / "20") if c["jenis"] not in COHORT}
    for end in (3, 5, 10, 15):
        short = report(tmp_path, str(end), flag, demo[flag], "--from-day", 1, "--to-day", end, *text)
        whole = [b for b in short["blok_5_hari"] if b["blok"][1] <= end]
        assert whole == long["blok_5_hari"][: len(whole)]
        for found in cases(tmp_path / str(end)):
            assert found["jenis"] in COHORT or later[found["id"]] == found


@pytest.mark.parametrize("flag", ["--history", "--world", "--events"])
def test_the_frozen_groups_do_not_depend_on_the_end_of_the_window(flag, demo, tmp_path):
    for frozen in (2, 7):
        nets = [report(tmp_path, f"{frozen}-{end}", flag, demo[flag], "--from-day", 1, "--to-day", end, "--group-day", frozen)["jaringan"] for end in (frozen, frozen + 1, 20)]
        for net in nets:
            del net["sesudah_beku"]
        assert nets[0] == nets[1] == nets[2]
        groups = [[c for c in cases(tmp_path / f"{frozen}-{end}") if c["jenis"] == "kelompok_pesan"] for end in (frozen, 20)]
        assert groups[0] == groups[1]


def test_seed_46_blocks_and_groups_hold_when_the_window_grows(tmp_path):
    days = ("--history", HISTORY_46, "--from-day", 1, "--to-day")
    long = report(tmp_path, "30", *days, 30, "--group-day", 20)
    short = report(tmp_path, "20", *days, 20)
    middle = report(tmp_path, "24", *days, 24)
    assert short["blok_5_hari"] == long["blok_5_hari"][:4]
    assert middle["blok_24_hari"][0] == long["blok_24_hari"][0] and middle["blok_24_hari"][0]["lengkap"]
    after = long["jaringan"].pop("sesudah_beku")
    del short["jaringan"]["sesudah_beku"]
    assert short["jaringan"] == long["jaringan"]
    assert short["jaringan"]["pesan_dengan_penerima_diketahui"] == {"pembilang": 25, "penyebut": 26, "nilai": 0.961538}
    assert after["pesan"] == 13 and after["pesan_lama_yang_penerimanya_baru_diketahui"] == 1


def test_the_same_message_is_followed_up_in_its_own_table(tmp_path):
    long = report(tmp_path, "20", "--history", HISTORY_46, "--from-day", 1, "--to-day", 20)
    block, later = long["blok_5_hari"][0]["komunikasi"], long["tindak_lanjut_pesan"][0]
    assert (block["diamati_sampai_hari"], later["diamati_sampai_hari"], later["blok"]) == (5, 20, [1, 5])
    assert [x["diikuti_pesan_balik"]["pembilang"] for x in (block, later)] == [1, 5]
    assert [x["tersedia_bagi_penerima"]["pembilang"] for x in (block, later)] == [4, 6]
    assert block["balasan_terbukti"]["nilai"] is None


def test_a_later_gap_does_not_blind_an_earlier_block(world, tmp_path):
    path = excerpt_of(world, tmp_path / "p" / "e.json")
    body = json.loads(path.read_text(encoding="utf-8"))
    whole = report(tmp_path, "a", "--events", path, "--from-day", 1, "--to-day", 7)
    cut = report(tmp_path, "b", "--events", saved(tmp_path / "q" / "e.json", [e for e in body if e["day"] != 6]), "--from-day", 1, "--to-day", 7)
    assert whole["blok_5_hari"][0] == cut["blok_5_hari"][0]
    assert cut["blok_5_hari"][1]["ekologi"]["stok_dan_arus"]["kode"] == metrik.MISSING


def test_a_place_is_not_filled_in_from_a_later_block(tmp_path):
    def still(rows):
        for day in range(1, 6):
            pick(rows, "a01", day)["execution"] = None

    path = edited(HISTORY_46, tmp_path / "p" / "h.json", still)
    found = report(tmp_path, "a", "--history", path, "--from-day", 1, "--to-day", 20)["blok_5_hari"][0]["individu"][0]
    assert found["individu"] == "a01" and found["lokasi_unik"]["kode"] == metrik.MISSING


def test_one_day_only_knows_its_own_messages(tmp_path):
    found = report(tmp_path, "a", "--history", HISTORY_46, "--from-day", 20, "--to-day", 20)
    net = found["jaringan"]
    assert (net["rentang"], net["hubungan"], net["komponen"]) == ([20, 20], [], [])
    assert net["pesan_dengan_penerima_diketahui"] == {"pembilang": 0, "penyebut": 1, "nilai": 0.0}
    assert len(net["hanya_pesan_tanpa_penerima_diketahui"]) == 1 and len(net["tanpa_pesan"]) == 9
    assert not [c for c in cases(tmp_path / "a") if c["jenis"] == "kelompok_pesan"]


@pytest.mark.parametrize("flag", ["--world", "--events"])
def test_a_recorded_recipient_is_known_on_the_day_it_was_sent(flag, world, tmp_path):
    path = world if flag == "--world" else excerpt_of(world, tmp_path / "p" / "e.json")
    net = report(tmp_path, "a", flag, path, "--from-day", 3, "--to-day", 3)["jaringan"]
    assert net["komponen"] == [["a01", "a05"]] and net["hubungan"][0]["hari_bersama"] == 1


def without_bill(flag, world, tmp_path, agent, day):
    """Hapus bukti biaya satu permintaan, dan sebut sumbernya api."""
    if flag == "--history":
        def drop(rows):
            for r in rows:
                if r["decision"]:
                    r["decision"]["source"] = "api"
            pick(rows, agent, day)["cost"] = None

        return edited(FIXTURE, tmp_path / "hilang" / "h.json", drop)
    if flag == "--events":
        body = json.loads(excerpt_of(world, tmp_path / "p" / "e.json").read_text(encoding="utf-8"))
        body = [e for e in body if not (e["kind"] == "attempt_recorded" and (e["p"]["owner_id"], e["day"]) == (agent, day))]
        for e in body:
            if e["kind"] == "decision_made":
                e["p"]["source"] = "api"
        return saved(tmp_path / "hilang" / "e.json", body)
    copy = tmp_path / "hilang" / "world.sqlite"
    copy.parent.mkdir()
    copy.write_bytes(world.read_bytes())
    db = sqlite3.connect(copy)
    db.execute("UPDATE events SET body = json_set(body, '$.payload.source', 'api') WHERE json_extract(body, '$.kind') = 'decision_made'")
    db.execute("UPDATE events SET body = json_set(body, '$.kind', 'catatan_rusak') WHERE json_extract(body, '$.kind') = 'attempt_recorded' AND json_extract(body, '$.payload.decision_id') = ?", (f"{agent}-d{day:03d}",))
    db.commit()
    db.close()
    for side in copy.parent.glob("world.sqlite-*"):
        side.unlink()
    return copy


@pytest.mark.parametrize("flag", ["--history", "--world", "--events"])
def test_a_missing_bill_is_reported_everywhere(flag, world, tmp_path):
    original = FIXTURE if flag == "--history" else world if flag == "--world" else excerpt_of(world, tmp_path / "p" / "e.json")
    before = report(tmp_path, "a", flag, original, "--from-day", 1, "--to-day", 2)["agregat"]["biaya"]
    found = report(tmp_path, "b", flag, without_bill(flag, world, tmp_path, "a01", 2), "--from-day", 1, "--to-day", 2)
    whole = found["agregat"]["biaya"]
    mine = next(p["biaya"] for p in found["agregat"]["individu"] if p["individu"] == "a01")
    other = next(p["biaya"] for p in found["agregat"]["individu"] if p["individu"] == "a02")
    assert before["permintaan_tanpa_bukti_biaya"] == 0 and before["per_kesempatan"]["nilai"] is not None
    for cost in (whole, found["blok_5_hari"][0]["biaya"], found["blok_24_hari"][0]["biaya"], mine):
        assert cost["permintaan_tanpa_bukti_biaya"] == 1
        for name in ("penyelesaian_akhir_ae", "reservasi_ae", "per_kesempatan", "per_keputusan_terkirim", "per_jawaban_sah", "biaya_jawaban_tidak_sah_ae"):
            assert (cost[name]["nilai"], cost[name]["kode"]) == (None, metrik.UNPROVEN), name
    assert other["permintaan_tanpa_bukti_biaya"] == 0 and isinstance(other["reservasi_ae"], int)
    assert whole["per_kesempatan"]["pembilang_diketahui"] == whole["diketahui_saat_kejadian_ae"] < before["diketahui_saat_kejadian_ae"]
    assert found["kualitas"]["permintaan_tanpa_bukti_biaya"] == ["a01-d002"]
    text = (tmp_path / "b" / "ringkasan.md").read_text(encoding="utf-8")
    assert "Bukti biaya tidak lengkap" in text and "subtotal, tidak lengkap" in text
    sheet = {(r["individu"], r["blok"]): r for r in csv.DictReader((tmp_path / "b" / "per_agent.csv").open(encoding="utf-8"))}
    row = sheet["a01", "semua"]
    assert (row["biaya_lengkap"], row["biaya_akhir_ae"], row["reservasi_ae"], row["ae_per_keputusan_terkirim"]) == ("tidak", "", "", "")
    assert sheet["a02", "semua"]["biaya_lengkap"] == "ya"


def test_no_bills_at_all_is_not_a_settled_zero(tmp_path):
    def drop(rows):
        for r in rows:
            r["cost"] = None

    source = edited(HISTORY_46, tmp_path / "p" / "h.json", drop)
    cost = report(tmp_path, "a", "--history", source, "--from-day", 1, "--to-day", 20)["agregat"]["biaya"]
    assert cost["permintaan_tanpa_bukti_biaya"] == 192
    assert cost["penyelesaian_akhir_ae"]["nilai"] is None and cost["penyelesaian_akhir_ae"]["subtotal_diketahui_ae"] is None
    report(tmp_path, "b", "--history", HISTORY_46, "--from-day", 1, "--to-day", 20, "--compare", tmp_path / "a")
    line = next(x for x in (tmp_path / "b" / "perbandingan.md").read_text(encoding="utf-8").splitlines() if x.startswith("| Penyelesaian akhir"))
    assert metrik.UNPROVEN in line and line.endswith("| 31102 |")


def test_what_legitimately_has_no_bill_is_not_called_missing(tmp_path):
    denied = report(tmp_path, "a", "--history", HISTORY_46, "--from-day", 25, "--to-day", 30)["agregat"]
    assert denied["giliran"]["tertunda"]["pembilang"] == 35 and denied["biaya"]["permintaan_tanpa_bukti_biaya"] == 0

    def free(rows):
        for r in rows:
            r["cost"] = None

    cost = report(tmp_path, "b", "--history", edited(FIXTURE, tmp_path / "p" / "h.json", free), "--from-day", 1, "--to-day", 2)["agregat"]["biaya"]
    assert cost["kiriman_fixture_tanpa_biaya"] == 19 and cost["permintaan_tanpa_bukti_biaya"] == 0

    def zero(rows):
        cost = pick(rows, "a01", 1)["cost"]
        cost["then"]["cost_ae"], cost["now"]["final_ae"] = 0, 0

    cost = report(tmp_path, "c", "--history", edited(HISTORY_46, tmp_path / "q" / "h.json", zero), "--from-day", 1, "--to-day", 1)["agregat"]["biaya"]
    assert isinstance(cost["penyelesaian_akhir_ae"], int) and cost["permintaan_berbiaya"] == 10 and cost["per_kesempatan"]["nilai"] > 0


def test_an_unsettled_bill_keeps_its_own_code(tmp_path):
    def wait(rows):
        cost = pick(rows, "a01", 1)["cost"]
        cost["then"].update(cost_ae=None, billing_status="unknown")
        cost["now"] = "tidak diketahui"

    cost = report(tmp_path, "a", "--history", edited(HISTORY_46, tmp_path / "p" / "h.json", wait), "--from-day", 1, "--to-day", 1)["agregat"]["biaya"]
    assert (cost["belum_diketahui_saat_kejadian"], cost["permintaan_tanpa_bukti_biaya"]) == (1, 0)
    assert cost["penyelesaian_akhir_ae"]["kode"] == cost["per_kesempatan"]["kode"] == metrik.UNKNOWN
    assert cost["penyelesaian_akhir_ae"]["subtotal_diketahui_ae"] > 0 and isinstance(cost["reservasi_ae"], int)


@pytest.mark.parametrize("value", [-1, "113", 1.5, True])
def test_a_cost_that_is_not_an_amount_is_refused(value, tmp_path):
    source = edited(HISTORY_46, tmp_path / "p" / "h.json", lambda rows: pick(rows, "a01", 1)["cost"]["then"].update(cost_ae=value))
    assert run("--history", source, "--from-day", 1, "--to-day", 1, out=tmp_path / "a") == 2


def rename(rows, old, new, day):
    """Ganti individu secara konsisten, termasuk semua ID miliknya."""
    row = pick(rows, old, day)
    rows[rows.index(row)] = json.loads(json.dumps(row).replace(f'"{old}', f'"{new}').replace(f"/{old}-", f"/{new}-"))


def test_ten_rows_are_not_ten_known_individuals(tmp_path, capsys):
    source = edited(HISTORY_46, tmp_path / "p" / "h.json", lambda rows: rename(rows, "a02", "a99", 1))
    assert run("--history", source, "--from-day", 1, "--to-day", 20, out=tmp_path / "a") == 2
    assert "individu asing di hari 1: a99" in capsys.readouterr().err and not (tmp_path / "a").exists()


def test_a_missing_individual_is_named(tmp_path):
    source = edited(HISTORY_46, tmp_path / "p" / "h.json", lambda rows: rows.remove(pick(rows, "a02", 3)))
    found = report(tmp_path, "a", "--history", source, "--from-day", 1, "--to-day", 20)
    assert found["kualitas"]["individu_hilang"] == {"3": ["a02"]}
    assert not found["agregat"]["lengkap"] and [b["lengkap"] for b in found["blok_5_hari"]] == [False, True, True, True]


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(decision_id="a03-d001"),
        lambda r: r["exposure"].update(observation_id="a03-d001-obs"),
        lambda r: r["cost"].update(attempt_id=r["cost"]["attempt_id"].replace("a01-d001", "a01-d002") + "x"),
        lambda r: r["exposure"].update(present=["a77"]),
    ],
)
def test_ids_must_belong_to_their_row(change, tmp_path):
    source = edited(HISTORY_46, tmp_path / "p" / "h.json", lambda rows: change(pick(rows, "a01", 1)))
    assert run("--history", source, "--from-day", 1, "--to-day", 1, out=tmp_path / "a") == 2


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("agent_day", lambda p: p.update(agent_id="a99")),
        ("decision_made", lambda p: p.update(decision_id="a99-d001")),
        ("attempt_recorded", lambda p: p.update(attempt_id="a99-d001-a1")),
        ("message_sent", lambda p: p.update(recipient="a99")),
    ],
)
def test_events_must_belong_to_known_individuals(kind, change, world, tmp_path):
    path = excerpt_of(world, tmp_path / "p" / "e.json")
    source = edited(path, tmp_path / "q" / "e.json", lambda body: change(next(e["p"] for e in body if e["kind"] == kind)))
    assert run("--events", source, "--from-day", 1, "--to-day", 7, out=tmp_path / "a") == 2


def test_an_unproven_version_never_claims_a_complete_population(world, tmp_path):
    def future(rows):
        for r in rows:
            if r["exposure"]["prompt_version"]:
                r["exposure"]["prompt_version"] = "alam-id-99"

    source = edited(HISTORY_46, tmp_path / "p" / "h.json", future)
    found = report(tmp_path, "a", "--history", source, "--from-day", 1, "--to-day", 5)
    assert not found["agregat"]["lengkap"] and found["kualitas"]["populasi"]["kode"] == metrik.VERSION
    assert run("--history", source, "--manifest", SEED_46 / "manifest.json", "--from-day", 1, "--to-day", 5, out=tmp_path / "b") == 2

    def nameless(body):
        for e in body:
            e["p"].pop("prompt_version", None)

    path = edited(excerpt_of(world, tmp_path / "e" / "e.json"), tmp_path / "q" / "e.json", nameless)
    assert run("--events", path, "--from-day", 1, "--to-day", 7, out=tmp_path / "c") == 2


def test_the_known_versions_match_the_program():
    assert analisis.PROMPT_RULES == RULES_OF_PROMPT and analisis.KNOWN_RULES == set(RULES_OF_PROMPT.values())
    assert set(analisis.ROSTERS.values()) == {BEINGS}


@pytest.mark.parametrize("path", sorted((ROOT / "experiments").glob("natural-*/**/natural_history.json")), ids=lambda p: "/".join(p.parts[-3:-1]))
def test_every_stored_export_is_still_readable(path, tmp_path):
    last = max(r["day"] for r in json.loads(path.read_text(encoding="utf-8"))["rows"])
    found = report(tmp_path, "a", "--history", path, "--manifest", path.parent / "manifest.json", "--from-day", 1, "--to-day", last)
    assert found["agregat"]["lengkap"] and found["kualitas"]["populasi"] == "terverifikasi"
    assert found["agregat"]["biaya"]["permintaan_tanpa_bukti_biaya"] == 0


def test_duplicate_requests_are_refused_even_for_an_unknown_version(tmp_path, capsys):
    def twice(rows):
        for r in rows:
            r["exposure"]["prompt_version"] = None
        rows[0]["cost"]["attempt_id"] = rows[1]["cost"]["attempt_id"]

    source = edited(HISTORY_46, tmp_path / "p" / "h.json", twice)
    assert run("--history", source, "--from-day", 1, "--to-day", 1, out=tmp_path / "a") == 2
    assert "permintaan ganda" in capsys.readouterr().err


@pytest.mark.parametrize("day", [5, 7])
def test_a_half_closed_day_is_left_out_and_named(day, world, tmp_path):
    body = json.loads(excerpt_of(world, tmp_path / "p" / "e.json").read_text(encoding="utf-8"))
    body = [e for e in body if not (e["kind"] == "agent_day" and (e["day"], e["p"]["agent_id"]) == (day, "a03"))]
    found = report(tmp_path, "a", "--events", saved(tmp_path / "q" / "e.json", body), "--from-day", 1, "--to-day", 7)
    assert found["kualitas"]["hari_belum_ditutup_diabaikan"] == found["kualitas"]["hari_hilang"] == [day]
    assert found["agregat"]["giliran"]["hari_individu"] == 60 and not found["agregat"]["lengkap"]


def test_text_from_before_the_window_is_not_read(world, tmp_path):
    for first, expected in ((1, 1), (2, 0)):
        report(tmp_path, str(first), "--world", world, "--from-day", first, "--to-day", 7, "--allow-text")
        assert len([c for c in cases(tmp_path / str(first)) if c["jenis"] == "lokasi_tidak_dikenal_dalam_teks"]) == expected


def test_an_opened_room_only_cites_messages_whose_recipient_was_known():
    def act(kind, order):
        return {"ref": f"d0003-act-00-{order:03d}", "order": order, "kind": kind, "status": "done", "from": "l0", "item": "water"}

    rows = [{"day": 3, "agent": "a01", "act": act("take", 1)}, {"day": 3, "agent": "a02", "act": act("drop", 2)}]
    mail = [{"id": f"pesan-{day}", "sender": "a01", "recipient": "a02", "day": 2, "recipient_day": day} for day in (3, 4)]
    [found] = metrik.opened_rooms({}, rows, mail, (1, 5))
    assert found["bukti"]["pesan_sebelumnya_antar_keduanya"] == {"rentang": [1, 2], "id": ["pesan-3"]}

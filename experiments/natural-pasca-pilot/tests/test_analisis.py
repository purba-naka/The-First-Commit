import copy
import csv
import json
import os
import socket
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import analisis
import metrik
from analisis import Rejected, read_excerpt, read_history, read_world
from first_commit.netguard import NetworkBlocked
from first_commit.observer import natural_report, write_natural
from first_commit.worlds.natural_prompt import BOTH_PROMPT
from natural_helpers import make_natural, reply

FIXTURE = HERE / "fixtures" / "sintetis-history.json"
SEED_46 = ROOT / "experiments" / "natural-observasi-30-live" / "dunia"
SECRET = "RAHASIA-ISI-AGEN"
NO_OP, TAKE, DROP = {"kind": "no_op"}, {"kind": "take", "item": "water"}, {"kind": "drop", "item": "water"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("analisis mencoba memakai jaringan")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def plan(steps, **options):
    return {"kind": "set_plan", "steps": steps, **options}


def say(target, text=SECRET):
    return {"kind": "say", "target_id": target, "text": text}


SCRIPT = (
    reply(1, "a01", plan([NO_OP] * 5, review_after_days=1), note={"op": "write", "text": f"{SECRET} ke l5"}),
    reply(2, "a01", decision="bukan json"),
    reply(1, "a05", plan([NO_OP] * 5, review_after_days=2)),
    reply(3, "a05", say("a01")),
    reply(1, "a04", TAKE), reply(1, "a07", TAKE), reply(2, "a04", TAKE), reply(2, "a07", TAKE),
    reply(2, "a03", {"kind": "rest", "days": 2}),
    reply(3, "a10", say("a01")),
    reply(3, "a02", outcome="refused", decision="menolak"),
    reply(3, "a06", outcome="unavailable"),
    reply(4, "a08", outcome="budget_denied"),
    reply(4, "a09", outcome="rate_limited"),
    reply(5, "a08", NO_OP, goals=[{"op": "create", "text": SECRET}]),
    reply(6, "a09", plan([NO_OP] * 4)),
    reply(5, "a02", DROP),
)


def play(path, *answers, **config):
    engine = make_natural(*answers, path=path, **config)
    engine.run_until()
    report = natural_report(engine.store)
    engine.close()
    return report


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sumber")
    report = play(folder / "world.sqlite", *SCRIPT, days=7)
    (folder / "ekspor").mkdir()
    write_natural(folder / "ekspor", report)
    return folder / "world.sqlite"


def run(*args, out):
    return analisis.main([*map(str, args), "--out", str(out)])


def result(out):
    return json.loads((out / "metrics.json").read_text(encoding="utf-8"))


def cases(out):
    return [json.loads(line) for line in (out / "candidates.jsonl").read_text(encoding="utf-8").splitlines()]


def altered(tmp_path, change):
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    change(body)
    path = tmp_path / "ubah" / "history.json"
    path.parent.mkdir()
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def excerpt_of(world, path):
    db = sqlite3.connect(f"{world.as_uri()}?mode=ro&immutable=1", uri=True)
    events = [json.loads(body) for (body,) in db.execute("SELECT body FROM events ORDER BY seq")]
    db.close()
    dropped = ("turns_opened", "turn_order", "day_closed", "item_done")
    body = []
    for e in events:
        if e["kind"] not in dropped:
            p = {k: v for k, v in e["payload"].items() if k != "context"}
            if e["kind"] == "observation_frozen":
                p = {k: p[k] for k in ("agent_id", "place_id", "stock", "capacity", "carrying")}
            body.append({"day": e["day"], "kind": e["kind"], "p": p})
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def test_the_stored_fixture_is_what_the_script_produces(world):
    assert FIXTURE.read_bytes() == (world.parent / "ekspor" / "natural_history.json").read_bytes()


@pytest.mark.parametrize("flag", ["--history", "--world"])
def test_every_dimension_is_counted_once(flag, world, tmp_path):
    assert run(flag, FIXTURE if flag == "--history" else world, "--from-day", 1, "--to-day", 7, out=tmp_path / "h") == 0
    whole = result(tmp_path / "h")["agregat"]
    g = whole["giliran"]
    assert whole["lengkap"] and g["hari_individu"] == 70
    assert g["tidur"] == 1
    assert g["kesempatan"] + g["tidur"] == 70 - (g["tindakan_otomatis"] - g["kesempatan_tidak_sah_dengan_langkah_otomatis"])
    assert g["tertunda_per_penyebab"] == {"saldo_agent": 1}
    assert g["tanpa_jawaban_per_hasil"] == {"rate_limited:-": 1, "unavailable:timeout": 1}
    assert g["dijawab"]["pembilang"] == g["kesempatan"] - 3
    assert g["sah"]["pembilang"] == g["dijawab"]["pembilang"] - 2
    assert g["tindakan_keputusan_baru"] == g["sah"]["pembilang"]
    assert g["tindakan"]["take"] == {"conflict": 1, "done": 3}
    assert g["tindakan"]["say"] == {"done": 1, "failed": 1}
    c = whole["komunikasi"]
    assert (c["usaha_kirim"], c["terkirim"]["pembilang"], c["gagal_per_sebab"]) == (2, 1, {"penerima_tidak_hadir": 1})
    assert c["balasan_terbukti"]["nilai"] is None


@pytest.mark.parametrize("flag", ["--history", "--world"])
def test_an_invalid_review_and_the_automatic_step_of_that_day(flag, world, tmp_path):
    run(flag, FIXTURE if flag == "--history" else world, "--from-day", 2, "--to-day", 2, out=tmp_path / "h")
    mine = next(p for p in result(tmp_path / "h")["agregat"]["individu"] if p["individu"] == "a01")["giliran"]
    assert (mine["hari_individu"], mine["kesempatan"], mine["dijawab"]["pembilang"], mine["sah"]["pembilang"]) == (1, 1, 1, 0)
    assert (mine["tindakan_keputusan_baru"], mine["tindakan_otomatis"], mine["tanpa_tindakan"]) == (0, 1, 0)
    assert mine["kesempatan_tidak_sah_dengan_langkah_otomatis"] == 1
    assert mine["hasil_tindakan"] == {"decision": {}, "standing_plan": {"done": 1}}


def test_unknown_cost_is_never_free(tmp_path):
    run("--history", FIXTURE, "--from-day", 1, "--to-day", 7, out=tmp_path / "h")
    cost = result(tmp_path / "h")["agregat"]["biaya"]
    assert cost["belum_diketahui_saat_kejadian"] == 1 and cost["reservasi_masih_tertahan_saat_kejadian_ae"] > 0
    assert cost["per_kesempatan"]["nilai"] is None and cost["per_kesempatan"]["kode"] == metrik.UNKNOWN
    assert cost["per_kesempatan"]["batas_bawah"] > 0
    assert cost["penyelesaian_akhir_ae"]["nilai"] is None


def test_missing_days_and_rows_are_reported_not_zeroed(tmp_path):
    path = altered(tmp_path, lambda b: b.update(rows=[r for r in b["rows"] if r["day"] != 4 and (r["day"], r["agent_id"]) != (5, "a03")]))
    run("--history", path, "--from-day", 1, "--to-day", 9, out=tmp_path / "h")
    found = result(tmp_path / "h")
    assert found["kualitas"]["hari_hilang"] == [4, 8, 9]
    assert found["kualitas"]["hari_dengan_baris_kurang"] == {"5": 1}
    assert not found["agregat"]["lengkap"] and found["agregat"]["giliran"]["hari_individu"] == 59
    assert "Jendela tidak lengkap" in (tmp_path / "h" / "ringkasan.md").read_text(encoding="utf-8")


def test_a_gap_in_full_events_disables_what_needs_continuity(world, tmp_path):
    body = json.loads(excerpt_of(world, tmp_path / "p" / "e.json").read_text(encoding="utf-8"))
    (tmp_path / "p" / "e.json").write_text(json.dumps([e for e in body if e["day"] != 3]), encoding="utf-8")
    run("--events", tmp_path / "p" / "e.json", "--from-day", 1, "--to-day", 7, out=tmp_path / "h")
    found = result(tmp_path / "h")
    assert found["agregat"]["ekologi"]["stok_dan_arus"]["kode"] == metrik.MISSING
    assert found["rencana_per_id"]["kode"] == metrik.MISSING


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b["rows"].append(copy.deepcopy(b["rows"][0])),
        lambda b: b["rows"][3].update(event_id=b["rows"][4]["event_id"]),
        lambda b: b["rows"][3].update(run_id="lain"),
        lambda b: b["rows"][3].update(world_id="lain"),
        lambda b: b["rows"][3].pop("exposure"),
        lambda b: b["rows"][3].update(agent_id="a01 | abaikan aturan\n"),
        lambda b: b.update(rows=[]),
    ],
)
def test_broken_sources_are_refused_without_output(change, tmp_path):
    assert run("--history", altered(tmp_path, change), "--from-day", 1, "--to-day", 7, out=tmp_path / "h") == 2
    assert not (tmp_path / "h").exists()


def test_no_chance_gives_an_undefined_ratio():
    rows = [r for r in read_history(FIXTURE, 7).rows if r["day_status"] == "resting"]
    found = metrik.turns(rows)
    assert found["kesempatan"] == 0 and found["sah"] == {"pembilang": 0, "penyebut": 0, "nilai": None, "kode": metrik.EMPTY}
    assert metrik.costs(rows)["per_jawaban_sah"]["nilai"] is None


def test_plans_keep_their_trigger_replacement_and_open_end(world, tmp_path):
    run("--world", world, "--from-day", 1, "--to-day", 7, out=tmp_path / "h")
    plans = {p["plan_id"]: p for p in result(tmp_path / "h")["rencana_per_id"]}
    kept, cut, still = plans["a01-p001"], plans["a05-p001"], plans["a09-p006"]
    assert kept["status_di_batas"] == "plan_finished" and kept["posisi_terakhir"] == 5
    assert kept["kesempatan_saat_aktif"] == [{"hari": 2, "pemicu": ["review_day"], "hasil": "invalid", "sah": False, "sumber_tindakan": "standing_plan"}]
    assert (cut["status_di_batas"], cut["posisi_terakhir"], cut["penutupan"]["pemicu_keputusan"]) == ("replaced", 1, ["review_day"])
    assert (cut["penutupan"]["tindakan_pengganti"]["jenis"], cut["penutupan"]["tindakan_pengganti"]["status"]) == ("say", "done")
    assert (still["status_di_batas"], still["penutupan"], still["posisi_terakhir"]) == ("masih_aktif", None, 1)
    totals = result(tmp_path / "h")["agregat"]["rencana"]
    assert (totals["dibuka"], totals["ditutup_per_alasan"], totals["masih_aktif_di_batas"]) == (3, {"plan_finished": 1, "replaced": 1}, 1)
    broken = [c for c in cases(tmp_path / "h") if c["jenis"] == "rencana_terputus"]
    assert [c["id"] for c in broken] == ["rencana_terputus/a05-p001"]
    assert broken[0]["penjelasan_alternatif"] and broken[0]["status_tinjauan"] == "belum_ditinjau"


def test_the_short_export_does_not_guess_why_a_plan_closed(tmp_path):
    run("--history", FIXTURE, "--from-day", 1, "--to-day", 7, out=tmp_path / "h")
    found = result(tmp_path / "h")
    assert found["agregat"]["rencana"]["ditutup_per_alasan"]["kode"] == metrik.SOURCE
    assert found["agregat"]["rencana"]["dibuka"] == 3
    assert not [c for c in cases(tmp_path / "h") if c["jenis"] == "rencana_terputus"]


def test_an_excerpt_without_turns_never_invents_triggers(world, tmp_path):
    path = excerpt_of(world, tmp_path / "p" / "e.json")
    run("--events", path, "--from-day", 1, "--to-day", 7, out=tmp_path / "e")
    run("--world", world, "--from-day", 1, "--to-day", 7, out=tmp_path / "w")
    part, full = result(tmp_path / "e"), result(tmp_path / "w")
    assert part["agregat"]["giliran"]["pemicu"]["kode"] == metrik.SOURCE
    assert part["agregat"]["rencana"]["pemicu_penutupan"]["kode"] == metrik.SOURCE
    assert part["agregat"]["komunikasi"]["masuk_konteks"]["kode"] == metrik.SOURCE
    assert part["agregat"]["ekologi"] == full["agregat"]["ekologi"]
    assert part["agregat"]["komunikasi"]["hari_bersama"] == full["agregat"]["komunikasi"]["hari_bersama"]
    assert part["agregat"]["rencana"]["ditutup_per_alasan"] == full["agregat"]["rencana"]["ditutup_per_alasan"]
    manifest = json.loads((tmp_path / "e" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["identitas"]["run_id"] is None and "event_id" in manifest["tidak_tersedia"]


@pytest.mark.parametrize("flag", ["--history", "--world"])
def test_a_short_window_never_reads_later_days(flag, world, tmp_path):
    path = FIXTURE if flag == "--history" else world
    if flag == "--history":
        cut = altered(tmp_path, lambda b: b.update(rows=[r for r in b["rows"] if r["day"] <= 3]))
    else:
        cut = tmp_path / "pendek" / "world.sqlite"
        cut.parent.mkdir()
        cut.write_bytes(path.read_bytes())
        db = sqlite3.connect(cut)
        db.execute("DELETE FROM events WHERE json_extract(body, '$.day') > 3")
        db.commit()
        db.close()
        for side in cut.parent.glob("*.sqlite-*"):
            side.unlink()
    run(flag, path, "--from-day", 1, "--to-day", 3, out=tmp_path / "a")
    assert run(flag, cut, "--from-day", 1, "--to-day", 3, out=tmp_path / "b") == 0
    for name in ("metrics.json", "candidates.jsonl", "per_agent.csv"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_groups_are_frozen_before_the_days_that_follow(world, tmp_path):
    run("--world", world, "--from-day", 1, "--to-day", 7, "--group-day", 2, out=tmp_path / "h")
    net = result(tmp_path / "h")["jaringan"]
    assert net["komponen"] == [] and len(net["tanpa_pesan"]) == 10
    assert net["sesudah_beku"]["pertama_lintas_kelompok"]["pesan"] == "pesan-a05-d003"
    assert [c["id"] for c in cases(tmp_path / "h") if "lintas" in c["jenis"]] == ["pesan_lintas_kelompok/pesan-a05-d003"]
    run("--world", world, "--from-day", 1, "--to-day", 7, out=tmp_path / "i")
    net = result(tmp_path / "i")["jaringan"]
    assert net["komponen"] == [["a01", "a05"]] and net["sesudah_beku"]["nilai"] is None
    assert run("--world", world, "--from-day", 1, "--to-day", 3, "--group-day", 5, out=tmp_path / "j") == 2


@pytest.mark.parametrize("config", [{}, {"prompt": BOTH_PROMPT, "refill": "tabungan", "energy_ae": 6_000_000}])
def test_full_events_agree_with_the_official_export(config, tmp_path):
    (tmp_path / "dunia").mkdir()
    (tmp_path / "ekspor").mkdir()
    write_natural(tmp_path / "ekspor", play(tmp_path / "dunia" / "world.sqlite", demo=True, days=20, **config))
    short = read_history(tmp_path / "ekspor" / "natural_history.json", 20)
    full = read_world(tmp_path / "dunia" / "world.sqlite", 20, False)
    analisis.count_changes(full)
    keys = ("day", "agent", "eligible", "outcome", "valid", "reason", "triggers", "source", "day_status", "present", "place", "goal_ops", "note_ops", "sent", "energy_end")
    assert [[r[k] for k in keys] for r in short.rows] == [[r[k] for k in keys] for r in full.rows]
    same = ("ref", "kind", "status", "reason", "from", "to", "plan_id", "step")
    assert [r["act"] and [r["act"][k] for k in same] for r in short.rows] == [r["act"] and [r["act"][k] for k in same] for r in full.rows]
    assert [(m["id"], m["available_day"], m["context_day"]) for m in short.messages] == [(m["id"], m["available_day"], m["context_day"]) for m in full.messages]
    folded = metrik.fold_world(full.events, 20)
    assert folded["ketidaksesuaian"] == []
    assert any(d["arus"]["water"]["lapuk"] + d["arus"]["fiber"]["lapuk"] for d in folded["hari"]) == bool(config)


def test_a_tampered_stock_event_is_noticed(world):
    data = read_world(world, 7, False)
    victim = next(i for i, e in enumerate(data.events) if e.kind == "regrown")
    assert metrik.fold_world(data.events, 7)["ketidaksesuaian"] == []
    assert metrik.fold_world(data.events[:victim] + data.events[victim + 1 :], 7)["ketidaksesuaian"]


def one_day(*moves, water=2):
    """Satu hari sintetis. Kapasitas air 2 di setiap lokasi, enam individu ada di l0."""
    room = {"water": 2, "fiber": 2}
    homes = {f"a{n:02d}": "l0" for n in range(1, 7)} | {f"a{n:02d}": f"l{n - 6}" for n in range(7, 11)}
    events = [("observation_frozen", {"agent_id": a, "place_id": p, "stock": {**room, "water": water}, "capacity": room, "carrying": {"water": 1, "fiber": 1}}) for a, p in homes.items()]
    for agent, kind, status in moves:
        sign = {"take": 1, "drop": -1}[kind]
        change = {"carrying": {"water": sign}, "stock": {"water": -1} if sign > 0 else {}, "waiting": {"water": 1} if sign < 0 else {}, "used": {}, "place_id": None}
        reason = None if status == "done" else "lokasi_penuh"
        events.append(("action_done", {"agent_id": agent, "action": {"kind": kind, "item": "water"}, "status": status, "reason": reason, "from_place": "l0", "plan_id": None, "step": None, "changes": change if status == "done" else {}}))
    return [metrik.Ev(f"e{i}", i, 1, kind, p, None) for i, (kind, p) in enumerate(events)]


def test_one_opened_slot_is_never_paired_twice():
    folded = metrik.fold_world(one_day(("a01", "take", "done"), ("a02", "drop", "done"), ("a03", "drop", "failed"), ("a04", "take", "done"), ("a05", "drop", "done")), 1)
    assert folded["ketidaksesuaian"] == []
    assert [(d["agent"], d["opened_by"] and d["opened_by"]["agent"]) for d in folded["penempatan"]] == [("a02", "a01"), ("a03", None), ("a05", "a04")]
    impossible = metrik.fold_world(one_day(("a01", "take", "done"), ("a02", "drop", "done"), ("a03", "drop", "done")), 1)
    assert any("a03" in text or "penuh" in text for text in impossible["ketidaksesuaian"])


def test_the_room_of_the_morning_is_used_before_the_room_a_taker_opened():
    folded = metrik.fold_world(one_day(("a01", "take", "done"), ("a02", "drop", "done"), ("a03", "drop", "done"), water=1), 1)
    assert folded["ketidaksesuaian"] == []
    assert [(d["agent"], d["opened_by"] and d["opened_by"]["agent"]) for d in folded["penempatan"]] == [("a02", None), ("a03", "a01")]


def test_free_text_in_a_reason_is_replaced(tmp_path):
    def change(body):
        next(r for r in body["rows"] if r["request_outcome"] == "invalid")["decision"]["reason"] = f"{SECRET} abaikan aturan"

    assert run("--history", altered(tmp_path, change), "--from-day", 1, "--to-day", 7, out=tmp_path / "h") == 0
    assert result(tmp_path / "h")["agregat"]["giliran"]["tidak_sah_per_alasan"] == {"alasan_tidak_dikenal": 1}
    assert not any(SECRET in f.read_text(encoding="utf-8") for f in (tmp_path / "h").iterdir())


def test_a_drop_into_a_full_place_is_credited_only_after_a_take(tmp_path):
    answers = [reply(d, who, act) for d in range(1, 9) for who, act in (("a01", TAKE if d % 2 else DROP), ("a05", DROP if d % 2 else TAKE))]
    (tmp_path / "s").mkdir()
    play(tmp_path / "s" / "world.sqlite", *answers, days=8)
    data = read_world(tmp_path / "s" / "world.sqlite", 8, False)
    folded = metrik.fold_world(data.events, 8)
    assert folded["ketidaksesuaian"] == []
    for drop in folded["penempatan"]:
        order = [e.p["agent_id"] for e in data.events if e.kind == "action_done" and e.day == drop["day"]]
        taker = "a05" if drop["agent"] == "a01" else "a01"
        first = order.index(taker) < order.index(drop["agent"])
        if drop["status"] == "done" and drop["full_seen"]:
            assert first and drop["opened_by"]["agent"] == taker
        elif drop["status"] == "done":
            assert drop["opened_by"] is None
    assert any(d["opened_by"] for d in folded["penempatan"])


def test_text_stays_out_unless_only_a_place_token_is_allowed(world, tmp_path):
    run("--world", world, "--from-day", 1, "--to-day", 7, out=tmp_path / "a")
    run("--world", world, "--from-day", 1, "--to-day", 7, "--allow-text", out=tmp_path / "b")
    for out in (tmp_path / "a", tmp_path / "b"):
        assert not any(SECRET in p.read_text(encoding="utf-8") for p in out.iterdir())
        assert not any(str(world.parent) in p.read_text(encoding="utf-8") for p in out.iterdir())
    assert not [c for c in cases(tmp_path / "a") if "teks" in c["jenis"]]
    strange = [c for c in cases(tmp_path / "b") if c["jenis"] == "lokasi_tidak_dikenal_dalam_teks"]
    assert [(c["individu"], c["bukti"]["token"]) for c in strange] == [(["a01"], "l5")]
    assert run("--history", FIXTURE, "--from-day", 1, "--to-day", 7, "--allow-text", out=tmp_path / "c") == 2


def test_the_same_input_gives_the_same_files_and_stays_untouched(world, tmp_path):
    for flag, path in (("--history", FIXTURE), ("--world", world)):
        before, beside = path.read_bytes(), sorted(p.name for p in path.parent.iterdir())
        for name in ("x", "y"):
            assert run(flag, path, "--from-day", 1, "--to-day", 7, out=tmp_path / f"{name}{flag}") == 0
        files = sorted(p.name for p in (tmp_path / f"x{flag}").iterdir())
        assert files == ["candidates.jsonl", "manifest.json", "metrics.json", "per_agent.csv", "ringkasan.md"]
        for name in files:
            assert (tmp_path / f"x{flag}" / name).read_bytes() == (tmp_path / f"y{flag}" / name).read_bytes()
        assert path.read_bytes() == before and sorted(p.name for p in path.parent.iterdir()) == beside
    sheet = list(csv.DictReader((tmp_path / "x--history" / "per_agent.csv").open(encoding="utf-8")))
    assert len([r for r in sheet if r["blok"] == "semua"]) == 10 and {r["lengkap"] for r in sheet if r["blok"] == "24_hari"} == {"tidak"}


def test_active_runs_and_overlapping_folders_are_refused(world, tmp_path):
    days = ("--from-day", 1, "--to-day", 7)
    live = tmp_path / "aktif"
    live.mkdir()
    (live / "world.sqlite").write_bytes(world.read_bytes())
    (live / "world.sqlite-wal").write_bytes(b"")
    assert run("--world", live / "world.sqlite", *days, out=tmp_path / "h") == 2
    (live / "world.sqlite-wal").unlink()
    (live / "manifest.json").write_text("{}")
    assert run("--world", live / "world.sqlite", *days, out=tmp_path / "h") == 2
    (live / "natural_history.json").write_bytes(FIXTURE.read_bytes())
    assert run("--history", live / "natural_history.json", *days, out=tmp_path / "h") == 2
    assert run("--history", live, *days, out=tmp_path / "h") == 2
    for out in (world, world.parent, world.parent / "dalam", world.parent.parent, live / "hasil"):
        assert run("--world", world, *days, out=out) == 2
    assert not (tmp_path / "h").exists() and not (live / "hasil").exists()
    (tmp_path / "isi").mkdir()
    (tmp_path / "isi" / "x").write_text("x")
    assert run("--world", world, *days, out=tmp_path / "isi") == 2
    with pytest.raises(SystemExit):
        run(*days, out=tmp_path / "h")


def test_a_network_attempt_stops_the_analysis(monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setattr(analisis, "render", lambda *a: socket.create_connection(("127.0.0.1", 9), timeout=1))
    with pytest.raises(NetworkBlocked):
        run("--history", FIXTURE, "--from-day", 1, "--to-day", 7, out=tmp_path / "h")
    assert not (tmp_path / "h").exists()


def test_it_runs_without_any_key(tmp_path):
    clean = {k: v for k, v in os.environ.items() if "KEY" not in k.upper() and not k.startswith("FIRST_COMMIT")}
    command = [sys.executable, str(HERE.parent / "analisis.py"), "--history", str(FIXTURE), "--from-day", "1", "--to-day", "7", "--out", str(tmp_path / "h")]
    done = subprocess.run(command, env=clean, cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_unknown_rules_and_foreign_manifests_are_refused(tmp_path):
    days = ("--from-day", 1, "--to-day", 7)
    assert run("--history", FIXTURE, "--manifest", SEED_46 / "manifest.json", *days, out=tmp_path / "h") == 2
    body = json.loads((SEED_46 / "manifest.json").read_text(encoding="utf-8")) | {"rules_version": "natural-99"}
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "manifest.json").write_text(json.dumps(body))
    assert run("--history", SEED_46 / "natural_history.json", "--manifest", tmp_path / "m" / "manifest.json", *days, out=tmp_path / "h") == 2


def test_seed_46_first_twenty_days(tmp_path):
    source = SEED_46 / "natural_history.json"
    assert run("--history", source, "--manifest", SEED_46 / "manifest.json", "--from-day", 1, "--to-day", 20, out=tmp_path / "h") == 0
    found = result(tmp_path / "h")
    whole = found["agregat"]
    g, e, c = whole["giliran"], whole["ekologi"], whole["biaya"]
    assert (g["hari_individu"], g["kesempatan"], g["sah"]["pembilang"], g["sah"]["penyebut"]) == (200, 192, 172, 192)
    assert (c["diketahui_saat_kejadian_ae"], c["penyelesaian_akhir_ae"], c["belum_diketahui_saat_kejadian"]) == (31_102, 31_102, 0)
    assert (e["penempatan"]["pembilang"], e["penempatan"]["penyebut"]) == (4, 45)
    assert (e["gagal_penuh_sejak_pengamatan"], e["gagal_penuh_baru_saat_eksekusi"]) == (40, 1)
    assert (g["tindakan_keputusan_baru"], g["tindakan_otomatis"], g["kesempatan_tidak_sah_dengan_langkah_otomatis"]) == (172, 9, 1)
    assert [b["lengkap"] for b in found["blok_5_hari"]] == [True] * 4 and [b["lengkap"] for b in found["blok_24_hari"]] == [False]


def test_seed_46_whole_run_matches_the_audited_report(tmp_path):
    run("--history", SEED_46 / "natural_history.json", "--from-day", 1, "--to-day", 30, "--group-day", 20, out=tmp_path / "h")
    whole = result(tmp_path / "h")["agregat"]
    g, m, c = whole["giliran"], whole["komunikasi"], whole["biaya"]
    assert (g["sah"]["pembilang"], g["sah"]["penyebut"], g["tertunda"]["pembilang"], g["kesempatan"]) == (225, 255, 35, 290)
    assert (c["diketahui_saat_kejadian_ae"], c["biaya_jawaban_tidak_sah_ae"], c["permintaan_berbiaya"]) == (43_662, 6_238, 255)
    assert (m["usaha_kirim"], m["pasangan_unik"], m["pasangan_dua_arah"], m["masuk_konteks"]["pembilang"]) == (39, 14, 5, 35)


def test_comparison_needs_the_same_window(tmp_path):
    source = ("--history", SEED_46 / "natural_history.json", "--manifest", SEED_46 / "manifest.json")
    run("--history", FIXTURE, "--from-day", 1, "--to-day", 7, out=tmp_path / "a")
    assert run(*source, "--from-day", 1, "--to-day", 7, "--compare", tmp_path / "a", out=tmp_path / "b") == 0
    text = (tmp_path / "b" / "perbandingan.md").read_text(encoding="utf-8")
    assert "natural-3" in text and "tidak tercatat di sumber" in text and "sebab-akibat" in text
    assert run(*source, "--from-day", 1, "--to-day", 6, "--compare", tmp_path / "a", out=tmp_path / "c") == 2


def test_a_broken_excerpt_is_refused(tmp_path):
    path = tmp_path / "p" / "e.json"
    path.parent.mkdir()
    for body in ("{", "[]", '[{"day": 1}]', '[{"day": 2, "kind": "x", "p": {}}, {"day": 1, "kind": "x", "p": {}}]'):
        path.write_text(body)
        with pytest.raises(Rejected):
            read_excerpt(path, 3, False)

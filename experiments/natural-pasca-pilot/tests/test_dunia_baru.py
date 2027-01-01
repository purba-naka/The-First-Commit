"""Pengamat membaca dunia natural-7 sampai natural-9 dan angkanya cocok dengan event."""

import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parents[3] / "tests")]

import analisis
import metrik
from natural_helpers import happened, make_natural

from first_commit.observer import natural_report, write_natural
from first_commit.worlds.natural_prompt import BOX_PROMPT, BUILD_PROMPT, CHECK_PROMPT, FILE_PROMPT, GUIDE_PROMPT, NEW_PROMPTS, ONLY_FILE_PROMPT, PLAN_PROMPT, SHARE_PROMPT, TALK_PROMPT, TIDY_PROMPT, WARN_PROMPT, WIDE_USEFUL_PROMPT

WITH_FILES = (FILE_PROMPT, ONLY_FILE_PROMPT, TIDY_PROMPT, CHECK_PROMPT, WARN_PROMPT, TALK_PROMPT, BOX_PROMPT, GUIDE_PROMPT)
TALKING = (TALK_PROMPT, BOX_PROMPT, GUIDE_PROMPT)


def world(tmp_path, prompt, days=40):
    source = tmp_path / "asal.sqlite"
    engine = make_natural(path=source, generator="demo", days=days, seed=8, prompt=prompt, refill="tabungan", energy_ae=6_000_000)
    engine.run_until()
    events = {kind: happened(engine, kind) for kind in ("action_done", "observation_frozen", "file_changed", "file_refused", "message_tried")}
    events["site_worn"] = len(happened(engine, "site_worn"))
    export = tmp_path / "ekspor"
    export.mkdir()
    write_natural(export, natural_report(engine.store))
    (export / "manifest.json").write_text(engine.manifest.model_dump_json(), encoding="utf-8")
    engine.close()
    copy = tmp_path / "salinan" / "world.sqlite"
    copy.parent.mkdir()
    shutil.copy(source, copy)
    return copy, events


def read(tmp_path, name, *source, days=40):
    out = tmp_path / name
    assert analisis.main([*map(str, source), "--from-day", "1", "--to-day", str(days), "--out", str(out)]) == 0
    return json.loads((out / "metrics.json").read_text(encoding="utf-8")), (out / "ringkasan.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("prompt", [*NEW_PROMPTS, PLAN_PROMPT])
def test_the_numbers_match_the_events(tmp_path, prompt):
    copy, events = world(tmp_path, prompt)
    metrics, text = read(tmp_path, "hasil", "--world", copy)
    assert metrics["kualitas"]["ketidaksesuaian_stok"] == [] and metrics["agregat"]["lengkap"]
    found, acts = metrics["agregat"]["penjelajahan"], events["action_done"]
    mixes = [a for a in acts if a["action"]["kind"] == "combine"]
    assert found["gabungan"]["dicoba"] == len(mixes)
    assert found["alat_dibuat"] == dict(Counter(a["changes"]["tool"]["kind"] for a in mixes if a["status"] == "done"))
    seen = {(o["agent_id"], o["place_id"]) for o in events["observation_frozen"]}
    seen |= {(a["agent_id"], a["changes"]["place_id"]) for a in acts if a["changes"]["place_id"]}
    assert found["lokasi_per_individu"]["pembilang"] == len(seen)
    homes = 10
    assert found["pindah_ke_lokasi_baru"]["pembilang"] == len(seen) - homes
    assert "Lokasi dikunjungi per individu" in text
    gifts = [a for a in acts if a["action"]["kind"] == "give"]
    share = metrics["agregat"]["berbagi"]
    assert (share["memberi"]["pembilang"], share["memberi"]["penyebut"]) == (sum(a["status"] == "done" for a in gifts), len(gifts))
    assert share["meminta"] == sum(a["action"]["kind"] == "ask" and a["status"] == "done" for a in acts)
    assert bool(gifts) == (prompt in (SHARE_PROMPT, BUILD_PROMPT, *WITH_FILES))
    site, built = metrics["agregat"]["bangunan"], [a for a in acts if a["action"]["kind"] == "build"]
    assert (site["memasang"]["pembilang"], site["memasang"]["penyebut"]) == (sum(a["status"] == "done" for a in built), len(built))
    assert sum(site["pemasang"].values()) == sum(site["per_bangunan"].values()) == site["memasang"]["pembilang"]
    assert bool(built) == (prompt in (BUILD_PROMPT, *WITH_FILES))
    assert site["lapuk"] == events["site_worn"]
    pages, changes = metrics["agregat"]["berkas"], events["file_changed"]
    assert pages["perubahan"] == dict(Counter(p["op"] for p in changes)) and bool(changes) == (prompt in WITH_FILES)
    assert sum(pages["ditolak_per_sebab"].values()) == len(events["file_refused"])
    assert pages["pengguna"] == {op: len({p["agent_id"] for p in changes if p["op"] == op}) for op in pages["perubahan"]}
    assert max(pages["ukuran_aku"].values(), default=0) <= 2000 and "contoh baris" not in text
    tidy = [o for o in events["observation_frozen"] if (o.get("desk") or {}).get("whole") is not None]
    assert bool(tidy) == (prompt in (TIDY_PROMPT, CHECK_PROMPT, WARN_PROMPT, *TALKING)) and (pages["merapikan"]["penyebut"] or 0) <= len(tidy)
    assert pages["dihapus"]["baris"] == sum(len(p.get("numbers", [0])) for p in changes if p["op"] in ("remove", "merge"))
    talk = metrics["agregat"]["bicara"]["terkirim"]
    assert bool(events["message_tried"]) == (prompt in TALKING) and talk["penyebut"] == len(events["message_tried"])
    assert bool(pages["kotak"]) == (prompt in (BOX_PROMPT, GUIDE_PROMPT)) and bool(pages["penulis_panduan"]) == bool(pages["panduan_tampil"]["penyebut"]) == (prompt == GUIDE_PROMPT)
    assert pages["dihapus"]["dilepas_kotak"] == sum(len(p.get("dropped", [])) for p in changes)
    failed = [a for a in acts if a["status"] != "done"]
    assert metrics["agregat"]["kegagalan"]["berulang"]["penyebut"] == len(failed)


def test_a_failure_repeats_only_with_the_same_cause_and_within_thirty_days():
    def fail(day, who="a01", item="wood", reason="bawaan_penuh"):
        return metrik.Ev(**{**dict.fromkeys(metrik.Ev._fields), "day": day, "kind": "action_done", "p": {"agent_id": who, "status": "failed", "reason": reason, "action": {"kind": "take", "item": item}}})

    events = [fail(1), fail(5, "a02"), fail(20), fail(21, item="clay"), fail(22, reason="stok_kosong"), fail(50), fail(81)]
    found = metrik.repeated_failures(events, (10, 90))
    assert (found["berulang"]["pembilang"], found["berulang"]["penyebut"]) == (2, 5) and found["berulang_per_sebab"] == {"bawaan_penuh": 2}


def test_the_short_export_agrees_where_it_can(tmp_path):
    copy, _ = world(tmp_path, WIDE_USEFUL_PROMPT, days=25)
    export = tmp_path / "ekspor"
    whole = read(tmp_path, "penuh", "--world", copy, days=25)[0]["agregat"]
    source = ("--history", export / "natural_history.json", "--manifest", export / "manifest.json")
    short = read(tmp_path, "ringkas", *source, days=25)[0]["agregat"]
    for name in ("lokasi_per_individu", "pindah_ke_lokasi_baru", "hari_terakhir_ada_lokasi_baru"):
        assert short["penjelajahan"][name] == whole["penjelajahan"][name]
    unknown = "teks_terlalu_panjang"
    assert {**short["giliran"], unknown: None} == {**whole["giliran"], unknown: None}
    assert short["penjelajahan"]["gabungan"]["kode"] == "tidak_ada_di_sumber"

"""Alat pengamat pada aturan natural-6, tempat rencana bertahan saat ada selingan."""

import json

import pytest

from first_commit.worlds.natural_prompt import PLAN_PROMPT
from natural_helpers import reply
from test_analisis import cases, no_network, play, result, run  # noqa: F401

NEW = {"prompt": PLAN_PROMPT, "refill": "tabungan", "energy_ae": 6_000_000}
OBSERVE = {"kind": "observe"}
SAY = {"kind": "say", "target_id": "a05", "text": "halo"}


def plan(size, **options):
    return {"kind": "set_plan", "steps": [OBSERVE] * size, **options}


def go(name):
    return {"kind": "continue_plan", "plan_id": name}


ANSWERS = (
    reply(1, "a01", plan(4, review_after_days=1)), reply(3, "a01", go("a01-p001")),
    reply(1, "a05", plan(3, review_after_days=1)), reply(3, "a05", {**SAY, "target_id": "a01"}),
    reply(1, "a02", plan(3, review_after_days=1)), reply(3, "a02", {"kind": "rest", "days": 2}),
    reply(1, "a03", plan(3, review_after_days=1)), reply(3, "a03", {"kind": "cancel_plan", "plan_id": "a03-p001"}),
    reply(1, "a04", plan(3, review_after_days=1)), reply(3, "a04", plan(2)),
    reply(1, "a06", plan(3, review_after_days=1)), reply(3, "a06", decision="rusak"),
)


@pytest.fixture(scope="module")
def sources(tmp_path_factory):
    folder = tmp_path_factory.mktemp("rencana")
    report = play(folder / "world.sqlite", *ANSWERS, days=8, **NEW)
    (folder / "ekspor").mkdir()
    (folder / "ekspor" / "natural_history.json").write_text(json.dumps({"rows": report["rows"]}), encoding="utf-8")
    return {"--world": folder / "world.sqlite", "--history": folder / "ekspor" / "natural_history.json"}


def report(sources, flag, out, last=8):
    assert run(flag, sources[flag], "--from-day", 1, "--to-day", last, out=out) == 0
    return result(out)


def test_every_choice_during_a_plan_has_its_own_name(sources, tmp_path):
    found = report(sources, "--world", tmp_path / "a")
    totals = found["agregat"]["rencana"]
    assert totals["pilihan_saat_ditanya"] == {"dibatalkan": 1, "diganti": 1, "dilanjutkan": 1, "ditunda": 3, "tidak ada pilihan sah": 1}
    assert totals["hari_tertunda"] == 1 + 2 + 1
    assert totals["ditutup_per_alasan"] == {"cancelled": 1, "plan_finished": 5, "replaced": 1}
    assert totals["langkah_berhasil"]["pembilang"] == totals["langkah_berhasil"]["penyebut"] == 4 + 3 + 3 + 1 + 1 + 2 + 3
    assert found["agregat"]["lengkap"] and found["kualitas"]["ketidaksesuaian_stok"] == []


@pytest.mark.parametrize("flag", ["--world", "--history"])
def test_a_continued_step_is_neither_automatic_nor_a_separate_decision(flag, sources, tmp_path):
    turns = report(sources, flag, tmp_path / "a")["agregat"]["giliran"]
    assert turns["langkah_dilanjutkan"] == 1 and turns["hasil_tindakan"]["continued_plan"] == {"done": 1}
    assert turns["tindakan_keputusan_baru"] + turns["langkah_dilanjutkan"] == turns["sah"]["pembilang"]


def test_a_plan_shows_its_delays_and_only_real_replacements_are_candidates(sources, tmp_path):
    plans = {p["plan_id"]: p for p in report(sources, "--world", tmp_path / "a")["rencana_per_id"]}
    assert [(d["hari"], d["sebab"], d["lama"]) for d in plans["a02-p001"]["penundaan"]] == [(3, "rest", 2), (5, "action", 1)]
    assert plans["a01-p001"]["penundaan"] == [] and plans["a01-p001"]["tinjauan_dipilih"]["sesudah_langkah"] == 1
    broken = [c["individu"][0] for c in cases(tmp_path / "a") if c["jenis"] == "rencana_terputus"]
    assert sorted(broken) == ["a03", "a04"]


def test_an_early_block_does_not_know_later_delays(sources, tmp_path):
    long, short = report(sources, "--world", tmp_path / "a"), report(sources, "--world", tmp_path / "b", 5)
    assert long["blok_5_hari"][0] == short["blok_5_hari"][0]

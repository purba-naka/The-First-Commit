"""Kontrak natural-14: hari merapikan dan melupakan. Rancangan di experiments/rancangan/paket-06-mengelola-diri.md."""

import json
import re

import pytest

from first_commit.reducer import ReducerError
from first_commit.replay import replay
from first_commit.worlds.natural import apply_in_place
from first_commit.worlds.natural_prompt import BUILD_PROMPT, ONLY_FILE_PROMPT, TIDY_PROMPT
from first_commit.worlds.natural_types import LONG_LINE, OWN_FILE, PREVIEW, TIDY_CHANGES, TIDY_EVERY
from natural_helpers import happened, reply
from test_berkas import add, refusals, says, seen, write
from test_dunia_luas import NO_OP, OBSERVE, being, plan, play, request
from test_lanjut import carry_on, parent


def world(*answers, **config):
    return play(*answers, prompt=TIDY_PROMPT, **config)


def remove(*lines, **target):
    return {"op": "remove", **({"lines": list(lines)} if lines else {}), **target}


def merge(text, *lines):
    return {"op": "merge", "lines": list(lines), "text": text}


def texts(engine, day, who="a01"):
    return [line["text"] for line in seen(engine, day, who)[OWN_FILE]["lines"]]


def tidy_days(engine, who="a01"):
    return [o["day"] for o in happened(engine, "observation_frozen", None, who) if o["desk"].get("whole") is not None]


def test_everything_opens_ten_days_after_the_first_line_and_again_later():
    engine = world(says(3, add("satu"), add("dua", "peta.md")), days=24)
    first = 3 + TIDY_EVERY
    assert tidy_days(engine) == [first, first + TIDY_EVERY] and tidy_days(engine, "a02") == []
    body = seen(engine, first)
    assert body["all_files"]["files"] == {"peta.md": [{"no": 2, "day": 3, "text": "dua"}]} and "all_files" not in seen(engine, first + 1)
    assert "boleh" in body["all_files"]["about"] and "membiarkannya" in body["all_files"]["about"]
    assert (body["your_files"][0]["opened_on"], seen(engine, first + 1)["your_files"][0]["opened_on"]) == (None, first)
    engine.close()


def test_the_day_waits_until_the_individual_is_really_asked():
    engine = world(says(1, add("satu")), says(9, action=plan(*[OBSERVE] * 4)), reply(14, "a01", outcome="invalid"), reply(15, "a01", outcome="budget_denied"), days=18)
    assert tidy_days(engine) == [11, 12, 13, 14, 15, 16]
    assert [d for d in range(10, 17) if happened(engine, "decision_made", d, "a01")] == [14, 15, 16]
    assert being(engine).desk.tidied == 16
    engine.close()


def test_a_blocked_day_does_not_come_back_every_morning():
    engine = world(says(1, add("satu", "peta.md")), reply(11, "a01", outcome="filtered"), days=13)
    assert tidy_days(engine) == [11]
    engine.close()


def test_ten_changes_on_that_day_and_three_on_others():
    lines = [add(f"baris {n}") for n in range(TIDY_CHANGES + 1)]
    engine = world(says(1, *lines), says(11, *lines), says(12, *lines), days=13)
    assert [len(happened(engine, "file_changed", day, "a01")) for day in (1, 11, 12)] == [3, TIDY_CHANGES, 3]
    assert [refusals(engine, day) for day in (1, 11, 12)] == [[("tidak_terbaca", "terlalu_banyak_perubahan")]] * 3
    engine.close()


def test_what_is_removed_is_gone_for_the_individual_but_not_for_us():
    engine = world(
        says(1, add("satu"), add("dua"), add("tiga")), says(2, add("empat", "peta.md"), add("lima", "peta.md"), add("enam", "resep.md")),
        says(3, remove(1, "3"), remove(file="PETA.md"), remove(line=6)), says(4, add("tujuh")), days=14,
    )
    assert texts(engine, 4) == ["dua"] and seen(engine, 4)["your_files"] == [] and refusals(engine, 3) == []
    later = json.dumps([seen(engine, day) for day in range(4, 15)])
    assert not re.search("satu|tiga|empat|lima|enam", later)
    assert [line["no"] for line in seen(engine, 5)[OWN_FILE]["lines"]] == [2, 7]
    kept = json.dumps([p for p in happened(engine, "file_changed")])
    assert all(word in kept for word in ("satu", "tiga", "empat", "lima", "enam"))
    engine.close()


def test_several_lines_become_one_in_the_place_of_the_first():
    engine = world(says(1, add("a"), add("b"), add("c")), says(2, add("d", "peta.md"), add("e")), says(3, merge("selo sering penuh", 2, 4, 1)), days=4)
    assert texts(engine, 4) == ["selo sering penuh", "c", "e"] and seen(engine, 4)["your_files"] == []
    assert seen(engine, 4)[OWN_FILE]["lines"][0] == {"no": 6, "day": 3, "text": "selo sering penuh"}
    engine.close()


@pytest.mark.parametrize(
    ("change", "op", "reason"),
    [
        (remove(1, 99), "remove", "baris_tidak_ada"),
        (remove(1, file="peta.md"), "remove", "baris_tidak_ada"),
        (remove(), "remove", "bentuk_tidak_sah"),
        (remove(1, note="a01-n001"), "remove", "bentuk_tidak_sah"),
        (remove(file="lain.md"), "remove", "berkas_tidak_ada"),
        (remove(note="a01-n001"), "remove", "catatan_tidak_ada"),
        (merge("x", 1), "merge", "bentuk_tidak_sah"),
        (merge("x", 1, 1), "merge", "bentuk_tidak_sah"),
        (merge("x", 1, 99), "merge", "baris_tidak_ada"),
        (merge("x" * (LONG_LINE + 1), 1, 2), "merge", "teks_terlalu_panjang"),
        (add("x" * (LONG_LINE + 1)), "add", "teks_terlalu_panjang"),
    ],
)
def test_a_wrong_way_to_forget_changes_nothing(change, op, reason):
    engine = world(says(1, add("satu"), add("dua"), add("tiga", "peta.md")), says(2, change), days=3)
    assert refusals(engine, 2) == [(op, reason)] and happened(engine, "decision_made", 2, "a01")[0]["valid"]
    assert texts(engine, 3) == ["satu", "dua"] and len(seen(engine, 3)["your_files"]) == 1
    engine.close()


def test_merging_cannot_overfill_a_file():
    long, half = "x" * LONG_LINE, "y" * (LONG_LINE // 2)
    engine = world(
        says(1, add(long), add(long), add(long)), says(2, add(long), add(long), add(half)), says(3, add(half), add("kecil", "peta.md")),
        says(4, merge(long, 6, 8)), says(5, merge(half, 6, 8)), days=6,
    )
    assert refusals(engine, 4) == [("merge", "berkas_penuh")] and len(seen(engine, 5)["your_files"]) == 1
    assert refusals(engine, 5) == [] and seen(engine, 6)["your_files"] == [] and seen(engine, 6)[OWN_FILE]["size"] == "1200/1200"
    engine.close()


def test_old_notes_can_be_forgotten_after_they_are_found(tmp_path):
    notes = [reply(day, "a01", NO_OP, note=write(f"hari {day} rakit")) for day in range(1, 5)]
    source, _ = parent(tmp_path, *notes, days=4, prompt=BUILD_PROMPT, generator="diam")
    look = {"op": "find", "text": "rakit"}
    engine = carry_on(source, says(5, look), says(6, remove(note="a01-n004"), remove(note="a01-n004"), look), days=7, prompt=TIDY_PROMPT, generator="diam")
    engine.run_until()
    replay(engine.store)
    assert [n["id"] for n in seen(engine, 6)["opened"]["notes"]] == ["a01-n004", "a01-n003", "a01-n002"]
    assert [n["id"] for n in seen(engine, 7)["opened"]["notes"]] == ["a01-n003", "a01-n002", "a01-n001"]
    assert (seen(engine, 6)["older_notes_not_shown"], seen(engine, 7)["older_notes_not_shown"]) == (4, 3)
    assert refusals(engine, 6) == [("remove", "catatan_tidak_ada")]
    engine.close()


def test_a_topic_file_shows_the_start_of_its_last_line():
    engine = world(says(1, add("awal", "peta.md"), add("k" * LONG_LINE, "peta.md")), days=2)
    card = seen(engine, 2)["your_files"][0]
    assert card["last_line"] == {"no": 2, "day": 1, "text": "k" * PREVIEW} and "awal" not in json.dumps(seen(engine, 2))
    assert "a01-b0002@1" in happened(engine, "decision_made", 2, "a01")[0]["context"]["items_loaded"]
    engine.close()


@pytest.mark.parametrize("change", [{"numbers": [9]}, {"numbers": [1, 9]}, {"op": "merge", "numbers": [9, 1], "file": OWN_FILE, "line": {"number": 3, "day": 2, "text": "x"}}])
def test_a_tampered_removal_is_not_accepted(change):
    engine = world(says(1, add("satu"), add("dua")), says(2, remove(1)), days=2)
    real = next(e for e in engine.store.events() if e.kind == "file_changed" and e.payload["op"] == "remove")
    state = engine.state.model_copy(deep=True)
    with pytest.raises(ReducerError):
        apply_in_place(state, real.model_copy(update={"seq": state.log_seq + 1, "payload": {**real.payload, **change}}))
    engine.close()


def test_the_world_before_does_not_know_how_to_merge():
    engine = play(says(1, add("satu"), add("dua")), says(2, merge("x", 1, 2), remove(1)), prompt=ONLY_FILE_PROMPT, days=13)
    assert refusals(engine, 2) == [("tidak_terbaca", "bentuk_tidak_sah"), ("remove", "bentuk_tidak_sah")]
    text = json.dumps(happened(engine, "observation_frozen"))
    assert '"whole"' not in text and '"last"' not in text and '"opened": null' in text
    engine.close()


def test_the_rules_say_what_can_be_done_without_advice():
    engine = world(days=1)
    system = request(engine, 1)[0]
    engine.close()
    mine = " ".join(line for line in system.splitlines() if "berkas" in line)
    assert "merge" in mine and "all_files" in mine and "{{" not in system and "memory_note" not in system
    advice = r"\b(sebaiknya|harus|usahakan|penting|tugas|misi|ayo|jangan|ingatlah|pelajaran|rapikan|bersihkan|tidak relevan|basi|salah)\b"
    assert not re.search(advice, mine, re.IGNORECASE)


def test_the_day_a_file_was_opened_survives_a_change():
    engine = world(says(1, add("satu", "peta.md")), says(2, {"op": "open", "file": "peta.md"}), says(3, add("dua", "peta.md")), days=4)
    card = seen(engine, 4)["your_files"][0]
    assert (card["opened_on"], card["changed_on"]) == (2, 3)
    engine.close()

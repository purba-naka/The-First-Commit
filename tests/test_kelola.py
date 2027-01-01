"""Kontrak natural-18 dan natural-19: kotak ingatan yang diatur pemiliknya, dan KELOLA.md yang boleh ia ubah."""

import json
import re

import pytest

from first_commit.boxes import boxed
from first_commit.replay import replay
from first_commit.worlds.natural_prompt import BOX_PROMPT, GUIDE_PROMPT, TALK_PROMPT
from first_commit.worlds.natural_types import GUIDE_FILE, GUIDE_LIMIT, ONE_FILE_LIMIT, ONE_FILE_LINES, OWN_FILE, START_GUIDE, Desk, FileLine, OwnFile
from natural_helpers import happened
from test_bicara import says
from test_dunia_luas import NO_OP, being, play, request
from test_lanjut import carry_on, parent


def add(text, box=None):
    return {"op": "add", "text": text} | ({"box": box} if box else {})


def allocate(*boxes):
    return {"op": "allocate", "boxes": [{"name": n, "limit": limit, "when_full": full} for n, limit, full in boxes]}


def world(*days, prompt=BOX_PROMPT, last=None):
    """Satu daftar perubahan per hari untuk a01."""
    return play(*(says(day, NO_OP, files=files) for day, files in enumerate(days, 1)), prompt=prompt, days=last or len(days) + 1)


def boxes(engine, day):
    return {box["name"]: box for box in request(engine, day)[1][OWN_FILE]["boxes"]}


def texts(box):
    return [line["text"] for line in box["lines"]]


def refused(engine, day=None):
    return [p["reason"] for p in happened(engine, "file_refused", day, "a01")]


def test_everyone_starts_with_one_box_that_holds_everything():
    engine = world([add("satu"), add("dua", "umum")])
    assert boxes(engine, 2) == {"umum": {"name": "umum", "size": f"7/{ONE_FILE_LIMIT}", "when_full": "tolak", "lines": [{"no": 1, "day": 1, "text": "satu"}, {"no": 2, "day": 1, "text": "dua"}]}}
    engine.close()


def test_the_owner_decides_the_boxes_and_loses_nothing_by_it():
    engine = world(
        [add("rute"), add("janji a02"), allocate(("Peta", 700, "tolak"), ("janji", 500, "tolak"), ("harian", 300, "lepas_tertua"))],
        [{"op": "move", "lines": [2], "box": "janji"}, add("hari ini", "harian")],
        [allocate(("semua", 2000, "tolak"))],
    )
    first, second, third = (boxes(engine, day) for day in (2, 3, 4))
    assert texts(first["peta"]) == ["rute", "janji a02"] and first["harian"]["size"] == "0/300"
    assert [texts(second[name]) for name in ("peta", "janji", "harian")] == [["rute"], ["janji a02"], ["hari ini"]]
    assert list(third) == ["semua"] and texts(third["semua"]) == ["rute", "janji a02", "hari ini"]
    engine.close()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (allocate(("a", 1500, "tolak"), ("b", 501, "tolak")), "jatah_tidak_sah"), (allocate(("a", 0, "tolak")), "jatah_tidak_sah"),
        (allocate(("a", 9, "tolak"), ("A", 9, "tolak")), "nama_kotak_tidak_sah"), (allocate(("dua kata", 9, "tolak")), "nama_kotak_tidak_sah"),
        (allocate(*((f"k{n}", 9, "tolak") for n in range(7))), "bentuk_tidak_sah"), (allocate(), "bentuk_tidak_sah"),
        (allocate(("a", 9, "hapus")), "bentuk_tidak_sah"), (add("x", "lain"), "kotak_tidak_ada"),
        ({"op": "move", "lines": [1], "box": "umum"}, "sudah_di_kotak_itu"), ({"op": "move", "lines": [9], "box": "umum"}, "baris_tidak_ada"),
        ({"op": "remove"}, "bentuk_tidak_sah"), ({"op": "merge", "lines": [1, 1], "text": "x"}, "bentuk_tidak_sah"),
        ({"op": "guide", "text": "x"}, "bentuk_tidak_sah"), ({"op": "open", "file": GUIDE_FILE}, "bentuk_tidak_sah"),
    ],
)
def test_a_wrong_change_is_refused_alone(change, reason):
    engine = world([add("tetap"), change, add("juga tetap")])
    assert refused(engine) == [reason] and texts(boxes(engine, 2)["umum"]) == ["tetap", "juga tetap"]
    assert request(engine, 2)[1]["refused_file_changes"][0]["reason"] == reason
    engine.close()


def test_a_full_box_refuses_only_its_own_lines():
    engine = world([allocate(("kecil", 10, "tolak"), ("lain", 100, "tolak")), add("12345678", "kecil")], [add("123", "kecil"), add("123", "lain")])
    assert refused(engine) == ["kotak_penuh"] and texts(boxes(engine, 3)["lain"]) == ["123"]
    engine.close()


def test_only_a_box_its_owner_set_so_lets_go_of_the_longest_untouched_line():
    engine = world(
        [allocate(("harian", 10, "lepas_tertua"), ("peta", 100, "tolak")), add("aaaa", "harian"), add("bbbb", "harian")],
        [{"op": "change", "line": 1, "text": "cccc"}, add("peta", "peta")],
        [add("dddd", "harian")],
        [add("x" * 11, "harian")],
    )
    assert texts(boxes(engine, 4)["harian"]) == ["cccc", "dddd"] and texts(boxes(engine, 4)["peta"]) == ["peta"]
    assert happened(engine, "file_changed", 3, "a01")[0]["dropped"] == [2]
    assert refused(engine) == ["kotak_penuh"] and texts(boxes(engine, 5)["harian"]) == ["cccc", "dddd"]
    engine.close()


def test_a_smaller_box_that_lets_go_shrinks_to_its_limit_only_when_written():
    engine = world([add("a" * 25), add("b" * 25), add("c" * 25)], [allocate(("umum", 50, "lepas_tertua"))], [add("d" * 10)])
    assert len(boxes(engine, 3)["umum"]["lines"]) == 3 and texts(boxes(engine, 4)["umum"]) == ["c" * 25, "d" * 10]
    engine.close()


def test_a_box_made_smaller_keeps_its_lines_but_takes_no_more():
    engine = world([add("x" * 100), allocate(("umum", 50, "tolak"), ("baru", 500, "tolak"))], [add("y"), {"op": "change", "line": 1, "text": "z" * 90}, add("y", "baru")])
    after = boxes(engine, 3)
    assert refused(engine) == ["kotak_penuh"] and after["umum"]["size"] == "90/50" and texts(after["baru"]) == ["y"]
    engine.close()


def test_all_boxes_together_stay_within_the_file():
    full = [[add("x" * 200)] * 3] * 3 + [[add("x" * 200), allocate(("umum", 100, "tolak"), ("baru", 500, "tolak")), add("y", "baru")]]
    engine = world(*full)
    assert refused(engine) == ["berkas_penuh"] and request(engine, 5)[1][OWN_FILE]["size"] == f"{ONE_FILE_LIMIT}/{ONE_FILE_LIMIT}"
    engine.close()
    many = world(*([add("x")] * 3 for _ in range(11)))
    assert len(boxes(many, 12)["umum"]["lines"]) == ONE_FILE_LINES and set(refused(many)) == {"berkas_penuh"}
    many.close()


def test_merged_lines_go_where_the_owner_says():
    engine = world([allocate(("a", 100, "tolak"), ("b", 100, "tolak")), add("satu", "a"), add("dua", "b")], [{"op": "merge", "lines": [1, 2], "box": "b", "text": "satu dua"}])
    after = boxes(engine, 3)
    assert texts(after["a"]) == [] and after["b"]["lines"] == [{"no": 3, "day": 2, "text": "satu dua"}]
    engine.close()


def test_the_guide_is_named_but_read_only_when_it_matters():
    quiet = world([add("x")], [{"op": "open", "file": GUIDE_FILE}], [add("x", "salah")], [], prompt=GUIDE_PROMPT, last=12)
    shown = {day: request(quiet, day)[1][GUIDE_FILE] for day in (2, 3, 4, 5, 11, 12)}
    assert {day for day, guide in shown.items() if "text" in guide} == {3, 4, 11}
    assert shown[2] == {"size": f"{len(START_GUIDE)}/{GUIDE_LIMIT}", "changed_on": None} and shown[3]["text"] == START_GUIDE
    quiet.close()
    tight = world([allocate(("a", 100, "tolak"), ("b", 100, "lepas_tertua")), add("x" * 84, "a"), add("x" * 99, "b")], [add("y", "a")], prompt=GUIDE_PROMPT)
    assert ["text" in request(tight, day)[1][GUIDE_FILE] for day in (2, 3)] == [False, True]
    tight.close()


def test_the_guide_belongs_to_its_owner():
    engine = world([{"op": "guide", "text": "caraku"}, {"op": "open", "file": GUIDE_FILE}], [{"op": "guide", "text": "x" * (GUIDE_LIMIT + 1)}], [{"op": "guide", "text": ""}, {"op": "open", "file": GUIDE_FILE}], prompt=GUIDE_PROMPT)
    assert request(engine, 2)[1][GUIDE_FILE] == {"size": f"6/{GUIDE_LIMIT}", "changed_on": 1, "text": "caraku"}
    assert refused(engine) == ["teks_terlalu_panjang"] and request(engine, 4)[1][GUIDE_FILE] == {"size": f"0/{GUIDE_LIMIT}", "changed_on": 3, "text": ""}
    assert being(engine, "a02").desk.guide == START_GUIDE
    engine.close()


@pytest.mark.parametrize("prompt", [BOX_PROMPT, GUIDE_PROMPT])
def test_the_old_file_becomes_the_first_box_and_then_stays_as_arranged(tmp_path, prompt):
    source, before = parent(tmp_path, says(1, files=[add("rute"), add("janji")]), days=3, prompt=TALK_PROMPT, generator="diam")
    engine = carry_on(source, says(4, files=[allocate(("peta", 900, "tolak"), ("harian", 300, "lepas_tertua"))]), days=14, prompt=prompt, generator="diam")
    engine.run_until()
    replay(engine.store)
    assert [(line["no"], line["day"], line["text"]) for line in boxes(engine, 4)["umum"]["lines"]] == [(1, 1, "rute"), (2, 1, "janji")]
    assert list(boxes(engine, 5)) == ["peta", "harian"] and before.beings["a01"].desk.boxes is None
    assert (GUIDE_FILE in request(engine, 5)[1]) == (prompt == GUIDE_PROMPT)
    desk = engine.state.beings["a01"].desk
    assert boxed(desk, True).boxes == desk.boxes and boxed(desk, False).guide is None
    engine.close()


def test_a_guide_already_changed_is_not_replaced():
    desk = boxed(Desk(files={OWN_FILE: OwnFile(lines=[FileLine(number=1, day=1, text="x")], changed=1)}, last_number=1, single=True), True)
    desk.guide, desk.guide_changed = "", 5
    assert boxed(desk, True) == desk


def test_the_two_worlds_differ_only_by_the_guide():
    plain, guided, old = (world([add("x")], prompt=p) for p in (BOX_PROMPT, GUIDE_PROMPT, TALK_PROMPT))
    (s1, b1), (s2, b2) = request(plain, 2), request(guided, 2)
    assert GUIDE_FILE not in s1 + json.dumps(b1) and b2.pop(GUIDE_FILE)
    assert b1 | {"energy_left": 0} == b2 | {"energy_left": 0}
    new = [line for line in s2.splitlines() if line not in s1.splitlines()]
    assert len(new) == 2 and all(GUIDE_FILE in line for line in new) and "{{" not in s1 + s2
    assert not re.search(r"\b(bangun|beri|ajak|bantu|bekerja sama|teman|jangan|harus)\b", START_GUIDE, re.IGNORECASE)
    text = json.dumps([e.model_dump(mode="json") for e in old.store.events()])
    assert '"boxes"' not in text and '"guide' not in text
    for engine in (plain, guided, old):
        engine.close()

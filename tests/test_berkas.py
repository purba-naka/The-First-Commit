"""Kontrak natural-12: berkas pribadi. Rancangan di experiments/rancangan/paket-06-mengelola-diri.md."""

import json
import re

import pytest

from first_commit import cli
from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.reducer import ReducerError
from first_commit.replay import replay
from first_commit.worlds.natural import apply_in_place
from first_commit.worlds.natural_prompt import BUILD_PROMPT, FILE_PROMPT, ONLY_FILE_PROMPT
from first_commit.worlds.natural_types import FILE_LIMIT, FILE_LINES, LINE_LIMIT, OTHER_FILES, OWN_FILE, OWN_FILE_LIMIT
from natural_helpers import happened, make_natural, reply
from test_dunia_luas import NO_OP, OBSERVE, SAVINGS, being, plan, play, request
from test_lanjut import carry_on, parent


def says(day, *changes, who="a01", action=NO_OP, note=None, **fields):
    decision = {"action": action, "goal_changes": [], "memory_note": note, "file_changes": list(changes)}
    return reply(day, who, decision=decision, **fields)


def add(text, file=OWN_FILE):
    return {"op": "add", "file": file, "text": text}


def write(text):
    return {"op": "write", "text": text}


def world(*answers, **config):
    return play(*answers, prompt=FILE_PROMPT, **config)


def seen(engine, day, who="a01"):
    return request(engine, day, who)[1]


def refusals(engine, day, who="a01"):
    return [(p["op"], p["reason"]) for p in happened(engine, "file_refused", day, who)]


def test_every_file_starts_empty_and_nothing_is_suggested():
    engine, before = world(days=1), play(prompt=BUILD_PROMPT, days=1)
    body, (system, _), (old, _) = seen(engine, 1), request(engine, 1), request(before, 1)
    engine.close()
    before.close()
    assert body[OWN_FILE] == {"size": f"0/{OWN_FILE_LIMIT}", "lines": []}
    assert (body["your_files"], body["opened"], body["refused_file_changes"], body["older_notes_not_shown"]) == ([], None, [], 0)
    new = " ".join(line for line in system.splitlines() if line not in old.splitlines())
    assert "file_changes" in new and OWN_FILE in new
    advice = r"\b(sebaiknya|harus|usahakan|penting|tugas|misi|ayo|jangan|ingatlah|pelajaran|rapikan|simpanlah|siapa dirimu|watak)\b"
    assert not re.search(advice, new, re.IGNORECASE)


def test_lines_keep_their_number_and_show_the_day_they_were_written():
    engine = world(
        says(1, add("satu"), add("dua"), add("tiga")),
        says(2, {"op": "remove", "line": 2}, {"op": "change", "line": "#3", "text": "tiga baru"}),
        says(3, add("empat")),
        days=4,
    )
    assert seen(engine, 2)[OWN_FILE]["lines"] == ["#1 h1 satu", "#2 h1 dua", "#3 h1 tiga"]
    assert seen(engine, 3)[OWN_FILE] == {"size": "13/1200", "lines": ["#1 h1 satu", "#3 h2 tiga baru"]}
    assert seen(engine, 4)[OWN_FILE]["lines"][-1] == "#4 h3 empat"
    engine.close()


@pytest.mark.parametrize(
    ("change", "op", "reason"),
    [
        (add("x" * (LINE_LIMIT + 1)), "add", "teks_terlalu_panjang"),
        (add("  "), "add", "teks_tidak_sah"),
        (add("dua\nbaris"), "add", "teks_tidak_sah"),
        (add("kunci sk-abcdefghijklmnopqrstuvwxyz123456"), "add", "teks_tidak_sah"),
        (add("x", "../rahasia.md"), "add", "nama_berkas_tidak_sah"),
        (add("x", "peta.txt"), "add", "nama_berkas_tidak_sah"),
        (add("x", "C:/peta.md"), "add", "nama_berkas_tidak_sah"),
        ({"op": "open", "file": "peta.md"}, "open", "berkas_tidak_ada"),
        ({"op": "remove", "line": 7}, "remove", "baris_tidak_ada"),
        ({"op": "change", "line": 7, "text": "x"}, "change", "baris_tidak_ada"),
        ({"op": "find", "text": "x" * 61}, "find", "teks_terlalu_panjang"),
        ({"op": "add", "text": "x"}, "add", "bentuk_tidak_sah"),
        ({"op": "hapus semua"}, "tidak_terbaca", "bentuk_tidak_sah"),
        ("tulis sesuatu", "tidak_terbaca", "bentuk_tidak_sah"),
    ],
)
def test_a_wrong_change_is_refused_alone(change, op, reason):
    engine = world(says(1, change, add("tetap masuk"), action=OBSERVE, note=write("catatan")), days=2)
    made = happened(engine, "decision_made", 1, "a01")[0]
    assert made["valid"] and happened(engine, "action_done", 1, "a01")[0]["action"] == OBSERVE and being(engine).notes
    assert refusals(engine, 1) == [(op, reason)]
    assert seen(engine, 2)["refused_file_changes"] == [{"day": 1, "op": op, "reason": reason}]
    assert seen(engine, 2)[OWN_FILE]["lines"] == ["#1 h1 tetap masuk"]
    engine.close()


@pytest.mark.parametrize("raw", [None, [], {"op": "add", "file": "aku.md", "text": "satu"}, 7])
def test_the_list_may_be_missing_or_badly_shaped(raw):
    decision = {"action": NO_OP, "goal_changes": [], "memory_note": None}
    engine = world(reply(1, "a01", decision=decision if raw is None else {**decision, "file_changes": raw}), days=2)
    assert happened(engine, "decision_made", 1, "a01")[0]["valid"]
    assert len(refusals(engine, 1)) == (raw == 7) and len(seen(engine, 2)[OWN_FILE]["lines"]) == isinstance(raw, dict)
    engine.close()


def test_only_three_changes_and_one_lookup_count():
    engine = world(says(1, *(add(f"baris {n}") for n in range(5))), says(2, {"op": "find", "text": "apa"}, {"op": "find", "text": "itu"}), days=3)
    assert len(seen(engine, 2)[OWN_FILE]["lines"]) == 3 and refusals(engine, 1) == [("tidak_terbaca", "terlalu_banyak_perubahan")]
    assert refusals(engine, 2) == [("find", "hanya_satu_open_atau_find")] and seen(engine, 3)["opened"]["find"] == "apa"
    engine.close()


def test_a_full_file_refuses_more_and_never_cuts_what_is_there():
    size, whole = LINE_LIMIT, OWN_FILE_LIMIT // LINE_LIMIT
    fill = [add(f"{n}" * size) for n in range(whole)]
    answers = [says(1 + n // 3, *fill[n : n + 3]) for n in range(0, whole, 3)]
    day = len(answers) + 1
    rest = OWN_FILE_LIMIT - whole * size
    engine = world(
        *answers, says(day, add("z" * (rest + 1)), add("z" * rest)), says(day + 1, add("a")),
        says(day + 2, {"op": "remove", "line": 1}, add("b" * size)), says(day + 3, {"op": "change", "line": 2, "text": "c" * size}), days=day + 4,
    )
    assert refusals(engine, day) == [("add", "berkas_penuh")] and refusals(engine, day + 1) == [("add", "berkas_penuh")]
    assert seen(engine, day + 2)[OWN_FILE]["size"] == f"{OWN_FILE_LIMIT}/{OWN_FILE_LIMIT}"
    assert refusals(engine, day + 2) == [] and refusals(engine, day + 3) == []
    assert seen(engine, day + 4)[OWN_FILE]["size"] == f"{OWN_FILE_LIMIT}/{OWN_FILE_LIMIT}"
    engine.close()


def test_a_file_has_a_largest_number_of_lines():
    days = FILE_LINES // 3 + 1
    engine = world(*(says(day, *(add("x") for _ in range(3))) for day in range(1, days + 1)), days=days + 1)
    assert len(seen(engine, days + 1)[OWN_FILE]["lines"]) == FILE_LINES
    assert refusals(engine, days) == [("add", "berkas_penuh")] * (days * 3 - FILE_LINES)
    engine.close()


def test_five_other_files_and_an_emptied_one_gives_its_place_back():
    names = [f"topik{n}.md" for n in range(OTHER_FILES + 1)]
    engine = world(
        says(1, *(add("isi", name) for name in names[:3])), says(2, *(add("isi", name) for name in names[3:])), says(3, add("isi sendiri")),
        says(4, {"op": "remove", "line": 1}, add("isi", names[-1])), days=5,
    )
    assert refusals(engine, 2) == [("add", "terlalu_banyak_berkas")] and refusals(engine, 3) == [] and refusals(engine, 4) == []
    assert [f["name"] for f in seen(engine, 5)["your_files"]] == names[1:]
    assert seen(engine, 5)["your_files"][0] == {"name": "topik1.md", "size": f"3/{FILE_LIMIT}", "changed_on": 1}
    assert "isi" not in json.dumps(seen(engine, 5)["your_files"]) and len(seen(engine, 5)[OWN_FILE]["lines"]) == 1
    engine.close()


def test_an_opened_file_waits_for_the_next_question_and_is_shown_once():
    engine = world(
        says(1, add("miru ke dako", "peta.md")), says(2, {"op": "open", "file": "peta.md"}, action=plan(OBSERVE, OBSERVE)), says(5), days=6,
    )
    assert seen(engine, 2)["opened"] is None
    for day in (3, 4, 5):
        assert seen(engine, day)["opened"] == {"open": "peta.md", "lines": ["#1 h1 miru ke dako"]}
    assert [d for d in range(1, 7) if happened(engine, "decision_made", d, "a01")] == [1, 2, 5, 6]
    assert seen(engine, 6)["opened"] is None
    engine.close()


def test_a_delayed_question_keeps_what_was_opened():
    engine = world(says(1, add("isi", "peta.md"), {"op": "open", "file": "peta.md"}), reply(2, "a01", outcome="budget_denied"), days=3)
    assert seen(engine, 3)["opened"]["lines"] == ["#1 h1 isi"]
    engine.close()


def test_older_notes_can_be_found_but_visible_ones_are_not_repeated():
    texts = ["batu dan kayu jadi alat", "kayu habis", "batu kayu di keti", "kayu lagi", "kayu terakhir", "lima", "enam", "tujuh", "kayu delapan", "batu kayu sembilan"]
    answers = [says(day, note=write(text)) for day, text in enumerate(texts, 1)]
    engine = world(*answers, says(11, {"op": "find", "text": "Batu, KAYU!"}), says(12, {"op": "find", "text": "emas"}), days=13)
    body = seen(engine, 12)
    assert [n["text"] for n in body["your_notes"]] == texts[5:] and body["older_notes_not_shown"] == 5
    assert [n["text"] for n in body["opened"]["notes"]] == [texts[2], texts[0], texts[4]]
    assert seen(engine, 13)["opened"] == {"find": "emas", "notes": []}
    engine.close()


def test_the_world_before_still_shows_ten_notes_and_has_no_files():
    engine = play(*(reply(day, "a01", NO_OP, note=write(f"hari {day}")) for day in range(1, 13)), prompt=BUILD_PROMPT, days=13)
    body = seen(engine, 13)
    assert len(body["your_notes"]) == 10 and OWN_FILE not in body and "opened" not in body
    text = json.dumps([e.model_dump(mode="json") for e in engine.store.events()] + [b.model_dump(mode="json") for b in engine.state.beings.values()])
    assert '"desk"' not in text and "file_changed" not in text
    engine.close()
    for rules in (f"natural-{n}" for n in range(1, 12)):
        with pytest.raises(DecisionRefused, match="extra_forbidden"):
            parse_decision(json.dumps({"action": NO_OP, "goal_changes": [], "memory_note": None, "file_changes": []}), rules)


def test_nobody_else_sees_a_file():
    engine = world(says(1, add("rahasia-aku"), add("rahasia-topik", "peta.md")), says(2, {"op": "open", "file": "peta.md"}), days=4)
    for day in (2, 3, 4):
        for who in engine.state.beings:
            assert ("rahasia" in json.dumps(seen(engine, day, who))) == (who == "a01")
    engine.close()


def test_a_blocked_request_hides_only_the_new_lines():
    engine = world(says(1, add("aman")), says(2, add("berbahaya")), reply(3, "a01", outcome="filtered"), says(4, {"op": "remove", "line": 2}), days=5)
    assert seen(engine, 3)[OWN_FILE]["lines"] == ["#1 h1 aman", "#2 h2 berbahaya"]
    assert seen(engine, 4)[OWN_FILE]["lines"] == ["#1 h1 aman"] and refusals(engine, 4) == []
    assert happened(engine, "decision_made", 4, "a01")[0]["valid"] and len(being(engine).desk.files[OWN_FILE].lines) == 1
    engine.close()


def test_the_recorded_request_names_every_line_it_carried():
    engine = world(says(1, add("satu"), add("dua", "peta.md"), {"op": "open", "file": "peta.md"}), days=2)
    assert {"a01-b0001@1", "a01-b0002@1"} <= set(happened(engine, "decision_made", 2, "a01")[0]["context"]["items_loaded"])
    engine.close()


@pytest.mark.parametrize(
    "line", [{"number": 1, "day": 1, "text": "ulang"}, {"number": 2, "day": 1, "text": "x" * (OWN_FILE_LIMIT + 1)}],
)
def test_a_tampered_event_is_not_accepted(line):
    engine = world(says(1, add("satu")), days=1)
    real = next(e for e in engine.store.events() if e.kind == "file_changed")
    state = engine.state.model_copy(deep=True)
    false = real.model_copy(update={"seq": state.log_seq + 1, "payload": {**real.payload, "line": line}})
    with pytest.raises(ReducerError):
        apply_in_place(state, false)
    engine.close()


def test_a_continued_world_can_search_what_its_parent_wrote(tmp_path):
    notes = [reply(day, "a01", NO_OP, note=write("resep rakit" if day == 1 else f"hari {day}")) for day in range(1, 13)]
    source, old = parent(tmp_path, *notes, days=12, prompt=BUILD_PROMPT, generator="diam")
    engine = carry_on(source, says(13, {"op": "find", "text": "resep"}, add("baru")), days=14, prompt=FILE_PROMPT, generator="diam")
    engine.run_until()
    replay(engine.store)
    body = seen(engine, 14)
    assert seen(engine, 13)["older_notes_not_shown"] == 7 and [n["text"] for n in body["opened"]["notes"]] == ["resep rakit"]
    assert body[OWN_FILE]["lines"] == ["#1 h13 baru"] and engine.state.sites == old.sites
    engine.close()


def only_files(*answers, **config):
    return play(*answers, prompt=ONLY_FILE_PROMPT, **config)


def test_without_a_journal_files_are_the_only_memory():
    engine = only_files(says(1, add("satu"), note=write("catatan")), reply(2, "a01", decision={"action": OBSERVE, "goal_changes": []}), days=3)
    (system, body), made = request(engine, 2), happened(engine, "decision_made", None, "a01")
    assert all(d["valid"] and not d["note_change"] for d in made) and not being(engine).notes and not happened(engine, "note_changed")
    assert "your_notes" not in body and body[OWN_FILE]["lines"] == ["#1 h1 satu"]
    assert "memory_note" not in system and "your_notes" not in system and "tiga kunci" in system and "{" + "limits}" not in system
    advice = r"\b(sebaiknya|harus|usahakan|penting|tugas|misi|ayo|jangan|ingatlah|pelajaran|rapikan|simpanlah)\b"
    assert not re.search(advice, " ".join(line for line in system.splitlines() if "berkas" in line), re.IGNORECASE)
    engine.close()


def test_capital_letters_are_accepted_only_since_the_journal_is_gone():
    longest = "x" * 24 + ".md"
    wanted = [says(1, add("isi", "CATATAN.md"), add("isi", longest), add("isi", "x" + longest)), says(2, {"op": "open", "file": "Catatan.MD"}), says(3, {"op": "remove", "line": 1, "file": "CATATAN.md"})]
    engine = only_files(*wanted, days=4)
    assert [f["name"] for f in seen(engine, 2)["your_files"]] == ["catatan.md", longest] and refusals(engine, 1) == [("add", "nama_berkas_tidak_sah")]
    assert seen(engine, 3)["opened"]["open"] == "catatan.md" and [f["name"] for f in seen(engine, 4)["your_files"]] == [longest]
    engine.close()
    before = world(wanted[0], days=2)
    assert refusals(before, 1) == [("add", "nama_berkas_tidak_sah")] * 3
    before.close()


def test_every_note_of_the_parent_is_hidden_but_can_be_found(tmp_path):
    notes = [reply(day, "a01", NO_OP, note=write(f"hari {day} " + ("rakit" if day in (1, 12) else "biasa"))) for day in range(1, 13)]
    source, _ = parent(tmp_path, *notes, days=12, prompt=BUILD_PROMPT, generator="diam")
    engine = carry_on(source, says(13, {"op": "find", "text": "rakit"}), days=14, prompt=ONLY_FILE_PROMPT, generator="diam")
    engine.run_until()
    replay(engine.store)
    assert seen(engine, 13)["older_notes_not_shown"] == 12
    assert [n["text"] for n in seen(engine, 14)["opened"]["notes"]] == ["hari 12 rakit", "hari 1 rakit"]
    engine.close()


def test_a_busy_world_uses_every_command_and_replays(tmp_path):
    engine = world(generator="demo", days=40, seed=4)
    done = {p["op"] for p in happened(engine, "file_changed")}
    assert done == {"add", "change", "remove", "open", "find"} and {r for _, r in (x for d in range(1, 41) for a in engine.state.beings for x in refusals(engine, d, a))} >= {"baris_tidak_ada"}
    assert all(p["valid"] for p in happened(engine, "decision_made"))
    engine.close()


def test_the_owner_can_read_the_files(tmp_path, capsys):
    folder = tmp_path / "runs" / "dunia"
    folder.mkdir(parents=True)
    engine = make_natural(says(1, add("satu"), add("dua", "peta.md")), path=folder / "world.sqlite", prompt=FILE_PROMPT, days=2, **SAVINGS)
    engine.run_until()
    engine.close()
    cli.main(["files", "--runs-dir", str(tmp_path / "runs"), "--run", "dunia", "--to", str(tmp_path / "keluar")])
    assert "2 berkas sampai hari 2" in capsys.readouterr().out
    assert (tmp_path / "keluar/a01/AKU.md").read_text(encoding="utf-8") == "# AKU.md\n\n- satu (baris 1, hari 1)\n"
    assert sorted(p.name for p in (tmp_path / "keluar").rglob("*.md")) == ["AKU.md", "peta.md"]

"""Kontrak natural-17: bicara sambil bertindak, dan AKU.md sebagai satu-satunya berkas."""

import json
import re

import pytest

from first_commit.files import one_file
from first_commit.replay import replay
from first_commit.worlds.natural_prompt import TALK_PROMPT, WARN_PROMPT
from first_commit.worlds.natural_types import ONE_FILE_LIMIT, ONE_FILE_LINES, OWN_FILE, SPEECH_LIMIT, Desk, FileLine, OwnFile
from natural_helpers import happened, reply
from test_bersama import arrange
from test_dunia_luas import NO_OP, OBSERVE, being, go, plan, play, request, take
from test_lanjut import carry_on, parent


def says(day, action=NO_OP, message=None, who="a01", files=(), **more):
    return reply(day, who, decision={"check": "x", "action": action, "message": message, "goal_changes": [], "file_changes": list(files), **more})


def to(target, text="halo"):
    return {"to": target, "text": text}


def world(*answers, prompt=TALK_PROMPT, **config):
    return play(*answers, prompt=prompt, **config)


def together(monkeypatch, *names, **bags):
    arrange(monkeypatch, dict.fromkeys(names, "miru"), bags or None)


def test_an_individual_can_speak_and_act_on_the_same_day(monkeypatch):
    together(monkeypatch, "a01", "a02", a01={"water": 1})
    engine = world(says(1, take("fiber"), to("a02", "aku ambil serat")), days=2)
    act = happened(engine, "action_done", 1, "a01")[0]
    assert (act["action"]["kind"], act["status"]) == ("take", "done") and being(engine).carrying["fiber"] == 1
    heard = request(engine, 2, "a02")[1]["messages_from_others"]
    assert [(m["from"], m["day"], m["text"]) for m in heard] == [("a01", 1, "aku ambil serat")]
    assert request(engine, 2)[1]["your_last_message"] == {"day": 1, "to": "a02", "status": "done", "reason": None, "text": "aku ambil serat"}
    assert request(engine, 1)[1]["your_last_message"] is None
    engine.close()


def test_speaking_while_leaving_still_reaches_the_other(monkeypatch):
    together(monkeypatch, "a01", "a02")
    engine = world(says(1, go("dako"), to("a02", "aku ke dako")), days=2)
    assert being(engine).place_id == "dako" and len(request(engine, 2, "a02")[1]["messages_from_others"]) == 1
    engine.close()


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        (to("a03"), "penerima_tidak_hadir"), (to("a01"), "penerima_tidak_hadir"), (to("semua"), "penerima_tidak_hadir"),
        (to("a02", "x" * (SPEECH_LIMIT + 1)), "teks_terlalu_panjang"), (to("a02", " "), "teks_tidak_sah"),
        (to("a02", "kunci sk-abcdefghijklmnopqrstuvwxyz123456"), "teks_tidak_sah"), ({"to": "a02"}, "bentuk_tidak_sah"), ("halo semua", "bentuk_tidak_sah"),
    ],
)
def test_a_wrong_message_is_refused_alone(monkeypatch, message, reason):
    arrange(monkeypatch, {"a01": "miru", "a02": "miru", "a03": "keti"})
    engine = world(says(1, OBSERVE, message), days=2)
    assert happened(engine, "decision_made", 1, "a01")[0]["valid"] and happened(engine, "action_done", 1, "a01")[0]["status"] == "done"
    last = request(engine, 2)[1]["your_last_message"]
    assert (last["status"], last["reason"], last["text"]) == ("failed", reason, None) and not happened(engine, "message_sent")
    assert "sk-abc" not in json.dumps([e.model_dump(mode="json") for e in engine.store.events()])
    engine.close()


@pytest.mark.parametrize("empty", [None, {}])
def test_silence_is_a_normal_answer(empty):
    engine = world(says(1, NO_OP, empty), days=2)
    assert not happened(engine, "message_tried") and request(engine, 2)[1]["your_last_message"] is None
    engine.close()


def test_a_message_wakes_someone_who_asked_to_be_woken(monkeypatch):
    together(monkeypatch, "a01", "a02")
    steps = plan(OBSERVE, OBSERVE, OBSERVE, OBSERVE, review_on=["message_received"])
    engine = world(says(1, steps, who="a02"), says(2, NO_OP, to("a02")), days=4)
    asked = [d for d in range(1, 5) if happened(engine, "decision_made", d, "a02")]
    assert asked == [1, 3]
    engine.close()


def test_all_lines_go_to_the_one_file_whatever_name_is_written():
    files = [{"op": "add", "text": "satu"}, {"op": "add", "file": "catatan.md", "text": "dua"}, {"op": "open", "file": "catatan.md"}]
    engine = world(says(1, files=files), says(2, files=[{"op": "remove", "file": "catatan.md"}, {"op": "change", "line": 2, "file": "x.md", "text": "dua baru"}]), days=3)
    body = request(engine, 3)[1]
    assert [line["text"] for line in body[OWN_FILE]["lines"]] == ["satu", "dua baru"] and "your_files" not in body
    assert [p["reason"] for p in happened(engine, "file_refused", None, "a01")] == ["bentuk_tidak_sah"] * 2
    engine.close()


def test_the_one_file_has_more_room_but_still_an_end():
    rows = [says(day, files=[{"op": "add", "text": "x" * 200}] * 3) for day in range(1, 5)]
    engine = world(*rows, days=5)
    assert request(engine, 5)[1][OWN_FILE]["size"] == f"{ONE_FILE_LIMIT}/{ONE_FILE_LIMIT}"
    assert [p["reason"] for p in happened(engine, "file_refused", 4, "a01")] == ["berkas_penuh"] * 2
    engine.close()
    short = world(*(says(day, files=[{"op": "add", "text": "x"}] * 3) for day in range(1, 12)), days=12)
    assert len(request(short, 12)[1][OWN_FILE]["lines"]) == ONE_FILE_LINES
    short.close()


def test_what_was_written_in_other_files_moves_into_the_one_file(tmp_path):
    def old(day, *files):
        return reply(day, "a01", decision={"check": "", "action": NO_OP, "goal_changes": [], "file_changes": [{"op": "add", "file": f, "text": t} for f, t in files]})

    source, before = parent(tmp_path, old(1, ("peta.md", "miru ke dako"), ("AKU.md", "aku")), old(2, ("resep.md", "rakit")), days=3, prompt=WARN_PROMPT, generator="diam")
    engine = carry_on(source, says(4, files=[{"op": "add", "text": "baru"}]), days=14, prompt=TALK_PROMPT, generator="diam")
    engine.run_until()
    replay(engine.store)
    first = request(engine, 4)[1][OWN_FILE]
    assert [(line["no"], line["day"], line["text"]) for line in first["lines"]] == [(1, 1, "miru ke dako"), (2, 1, "aku"), (3, 2, "rakit")]
    assert request(engine, 5)[1][OWN_FILE]["lines"][-1]["no"] == 4 and len(before.beings["a01"].desk.files) == 3
    assert request(engine, 11)[1][OWN_FILE]["changes_allowed_today"] == 10 and "changes_allowed_today" not in first
    engine.close()


@pytest.mark.parametrize(("rows", "size", "kept"), [(40, 1, ONE_FILE_LINES), (20, 150, ONE_FILE_LIMIT // 150)])
def test_what_does_not_fit_drops_the_oldest_lines(rows, size, kept):
    lines = [FileLine(number=n, day=n, text="x" * size) for n in range(1, rows + 1)]
    desk = one_file(Desk(files={"b.md": OwnFile(lines=lines[::2], changed=rows), OWN_FILE: OwnFile(lines=lines[1::2], changed=rows)}, last_number=rows), 50)
    assert list(desk.files) == [OWN_FILE] and desk.last_number == rows
    assert [line.number for line in desk.files[OWN_FILE].lines] == list(range(rows - kept + 1, rows + 1))


def test_the_new_rules_drop_say_and_only_tell_facts():
    engine, before = world(days=1), world(prompt=WARN_PROMPT, days=1)
    system, old = request(engine, 1)[0], request(before, 1)[0]
    assert "- say:" not in system and "- say:" in old and "lima kunci" in system and "pada say" not in system and "{{" not in system
    assert system.index("- action: objek") < system.index("- message: ") < system.index("- goal_changes: ")
    new = " ".join(line for line in system.splitlines() if line not in old.splitlines())
    assert not re.search(r"\b(sebaiknya|harus|usahakan|penting|jangan|sapa|ajak|bekerja sama|bantu)\b", new, re.IGNORECASE)
    text = json.dumps([e.model_dump(mode="json") for e in before.store.events()])
    assert "last_said" not in text and '"single"' not in text
    engine.close()
    before.close()

"""Penjalan dunia uji: bergantian, berhenti sebelum plafon, dan bisa dilanjutkan."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from first_commit.aether import Ledger
from first_commit.keeper import Turn
from first_commit.store import RunStore
from first_commit.worlds.natural_prompt import BOX_PROMPT, BUILD_PROMPT, CHECK_PROMPT, GUIDE_PROMPT, TALK_PROMPT, TIDY_PROMPT
from fake_cosmosin import completion
from test_keeper import Server
from test_lanjut import parent

spec = importlib.util.spec_from_file_location("uji_dunia", Path(__file__).resolve().parents[1] / "deploy/uji/uji_dunia.py")
uji = importlib.util.module_from_spec(spec)
sys.modules["uji_dunia"] = uji
spec.loader.exec_module(uji)


class Fake:
    def __init__(self, notes):
        self.notes, self.turns = list(notes), 0

    def turn(self):
        self.turns += 1
        return Turn(1, self.notes.pop(0) if len(self.notes) > 1 else self.notes[0])

    def _note(self, turn):
        pass


def worlds(tmp_path, **notes):
    return [uji.World(name, Fake(found), tmp_path / f"{name}.sqlite") for name, found in notes.items()]


def test_worlds_take_turns_and_a_finished_one_is_left_alone(tmp_path):
    said = []
    both = worlds(tmp_path, a=["hari 1", "hari 2", "selesai: hari terakhir, 2"], b=["hari 1", "selesai: hari terakhir, 1"])
    assert uji.play(both, 100_000, said.append, lambda _: None) == "selesai: semua dunia"
    assert [line.split(" ·")[0] for line in said] == ["a", "b", "a", "b", "a"] and both[1].keeper.turns == 2


def test_it_stops_before_the_next_day_could_pass_the_cap(tmp_path, monkeypatch):
    day = uji.PEOPLE * uji.WORST_REQUEST_AE
    bills = iter([0, 0, 5_000, 0, 10_001, 0])
    monkeypatch.setattr(uji, "spent", lambda _: next(bills))
    both = worlds(tmp_path, a=["hari 1"], b=["hari 1"])
    assert uji.play(both, day + 10_000, lambda _: None, lambda _: None) == f"plafon: terpakai 10001 dari {day + 10_000}"
    assert both[0].keeper.turns + both[1].keeper.turns == 2


def test_a_world_that_stays_stuck_ends_the_trial(tmp_path):
    both = worlds(tmp_path, a=["hari 1"] * 9 + ["selesai"], b=["tertahan: saldo habis"])
    assert uji.play(both, 100_000, lambda _: None, lambda _: None) == "b tertahan: tertahan: saldo habis"
    assert both[1].keeper.turns == uji.LOST_DAYS


@pytest.mark.parametrize(("variant", "prompt"), [("merapikan", TIDY_PROMPT), ("coretan", CHECK_PROMPT), ("bicara", TALK_PROMPT), ("kotak", BOX_PROMPT), ("kelola", GUIDE_PROMPT)])
def test_a_real_world_runs_to_its_last_day_with_its_own_ledger(tmp_path, monkeypatch, variant, prompt):
    source, _ = parent(tmp_path, prompt=BUILD_PROMPT, days=5)
    server = Server(tmp_path)
    decision = {"action": {"kind": "no_op"}, "goal_changes": [], "file_changes": []}
    server.fake.default = completion(content=json.dumps(decision))
    access = server.access()
    monkeypatch.setattr(uji, "load_settings", lambda: access.settings)
    monkeypatch.setattr(uji.LiveAccess, "from_settings", lambda settings: uji.replace(access, settings=settings))
    home = tmp_path / "rumah"
    world = uji.prepare(home, source, "dunia-x", variant, 8, server.clock)
    assert uji.play([world], 1_000_000, lambda _: None, lambda _: server.clock.sleep(5)) == "selesai: semua dunia"
    with RunStore.read_only(home / "dunia-x/runs/dunia-x/world.sqlite") as store:
        assert store.checkpoint().day == 8 and store.manifest().prompt_version == prompt and store.manifest().origin.day == 5
    ledger = Ledger.read_only(home / "dunia-x/private/billing.sqlite", server.clock)
    assert ledger.audit() == []
    ledger.close()
    assert uji.spent(world.ledger) > 0
    assert json.loads((home / "dunia-x/tampilan.json").read_text(encoding="utf-8")) == {"induk": str(source), "hari": 8}


def test_each_world_can_have_its_own_parent(tmp_path):
    for name in ("induk.sqlite", "lain-1.sqlite"):
        (tmp_path / name).touch()
    parent = tmp_path / "induk.sqlite"
    assert uji.parse("a-1=coretan", tmp_path, parent) == ("a-1", "coretan", parent)
    assert uji.parse("a-1=bicara@lain-1.sqlite", tmp_path, parent) == ("a-1", "bicara", tmp_path / "lain-1.sqlite")
    for wrong in ("a-1", "a-1=tidakada", "a-1=coretan@hilang.sqlite", "a-1=coretan@../induk.sqlite", "=coretan"):
        with pytest.raises(SystemExit):
            uji.parse(wrong, tmp_path, parent)

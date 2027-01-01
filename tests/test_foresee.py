"""Pemeriksa rencana: hanya meramal yang pasti, dari hal yang dilihat individu sendiri."""

import json

import pytest

from first_commit.foresee import Problem, foresee
from first_commit.worlds.natural_land import WIDE_PATHS
from first_commit.worlds.natural_prompt import NEW_PROMPTS
from first_commit.worlds.natural_types import NaturalObservation
from natural_helpers import happened, make_natural, reply
from test_bersama import almost, arrange, build
from test_dunia_luas import SAVINGS, drop, go, mix, plan, play, sight, take


def view(monkeypatch, place="miru", bag=None, tools=(), prompt=NEW_PROMPTS[4], answers=(), day=1, **more):
    arrange(monkeypatch, {"a01": place}, {"a01": bag or {}}, tools=tools, **more)
    engine = play(*answers, prompt=prompt, days=day)
    obs = sight(engine, day)
    engine.close()
    return obs


@pytest.mark.parametrize(
    ("bag", "action", "expected"),
    [
        ({"water": 4}, take("fiber"), (0, "take", "bawaan_penuh")),
        ({"water": 3}, take("fiber"), None),
        ({"water": 3}, plan(take("fiber"), take("fiber")), (1, "take", "bawaan_penuh")),
        ({"water": 4}, plan(drop("water"), take("fiber")), None),
        ({"water": 1}, drop("fiber"), (0, "drop", "tidak_punya_barang")),
        ({"fiber": 1}, plan(drop("fiber"), drop("fiber")), (1, "drop", "tidak_punya_barang")),
        ({"fiber": 1}, mix("fiber", "fiber"), (0, "combine", "tidak_punya_barang")),
        ({"fiber": 2}, mix("fiber", "fiber"), None),
        ({"wood": 1}, build("wood"), None),
        ({"clay": 1}, build("clay"), (0, "build", "bahan_tidak_dibutuhkan")),
        ({"wood": 1}, go("keti"), (0, "move", "bukan_tetangga")),
        ({"wood": 1}, plan(go("dako"), go("vosa")), None),
    ],
)
def test_what_is_certain_from_the_bag_and_the_place(monkeypatch, bag, action, expected):
    assert foresee(view(monkeypatch, bag=bag), action) == (expected and Problem(*expected))


@pytest.mark.parametrize(
    ("place", "bag", "tools", "to", "reason"),
    [
        ("dako", {}, (), "vosa", "butuh_satu_water"),
        ("dako", {"water": 1}, (), "vosa", None),
        ("dako", {}, [("jar", "a01", 30)], "vosa", None),
        ("gimo", {"water": 1}, (), "osta", "terhalang_air"),
        ("gimo", {}, [("raft", "a01", 30)], "osta", None),
    ],
)
def test_roads_need_what_they_need(monkeypatch, place, bag, tools, to, reason):
    found = foresee(view(monkeypatch, place, bag, tools), go(to))
    assert (found and found.reason) == reason


def test_a_basket_gives_room_and_uses_a_place_itself(monkeypatch):
    obs = view(monkeypatch, bag={"water": 4}, tools=[("basket", "a01", 30)])
    assert foresee(obs, plan(take("fiber"), take("fiber"))) is None
    assert foresee(obs, plan(take("fiber"), take("fiber"), take("fiber"))) == Problem(2, "take", "bawaan_penuh")


def test_only_a_failure_the_individual_knows_is_foreseen(monkeypatch):
    first = view(monkeypatch, bag={"wood": 2})
    assert foresee(first, mix("wood", "wood")) is None
    later = first.model_copy(update={"tried": {"wood+wood": None}})
    assert foresee(later, mix("wood", "wood")) == Problem(0, "combine", "tidak_menghasilkan")


def test_a_finished_building_needs_nothing(monkeypatch):
    obs = view(monkeypatch, bag={"stone": 1}, placed=almost("miru", "stone"), answers=[reply(1, "a01", build("stone"))], day=2)
    obs = obs.model_copy(update={"carrying": {**obs.carrying, "stone": 1}})
    assert foresee(obs, build("stone")) == Problem(0, "build", "bangunan_sudah_jadi")


@pytest.mark.parametrize("prompt", NEW_PROMPTS[2:])
def test_a_single_action_that_is_foreseen_never_succeeds(prompt):
    engine = make_natural(generator="demo", days=40, seed=12, prompt=prompt, **SAVINGS)
    engine.run_until()
    views = {(o["agent_id"], o["day"]): NaturalObservation.model_validate_json(json.dumps(o)) for o in happened(engine, "observation_frozen")}
    warned = 0
    for event in engine.store.events():
        if event.kind != "action_done" or event.payload["action_source"] != "decision":
            continue
        act = event.payload
        if act["action"]["kind"] != "set_plan" and foresee(views[act["agent_id"], event.day], act["action"]):
            warned += 1
            assert act["status"] != "done", act
    assert warned > 5
    engine.close()


def test_the_roads_it_reads_are_the_real_ones():
    assert {kind for *_, kind in WIDE_PATHS} == {"biasa", "kering", "air"}

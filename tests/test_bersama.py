"""Kontrak natural-11: bengkel, kebun dan jembatan dari bahan siapa pun. Rancangan di experiments/rancangan/paket-05-bekerja-bersama.md."""

import json
import re

import pytest

from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.worlds import natural
from first_commit.worlds.natural_land import GOODS, SITES, WATER, WIDE_CAPACITY, land_of
from first_commit.worlds.natural_prompt import BUILD_PROMPT, SHARE_PROMPT
from natural_helpers import happened, reply
from test_dunia_luas import NO_OP, being, go, mix, plan, play, request, result, start

ALL = [f"a{n:02d}" for n in range(1, 11)]


def build(item):
    return {"kind": "build", "item": item}


def world(*answers, **config):
    return play(*answers, prompt=BUILD_PROMPT, **config)


def arrange(monkeypatch, places=None, bags=None, tools=(), placed=None, stands=None, stock=None):
    start(monkeypatch, places, bags, tools, stock)
    ready = natural.initial_state

    def with_sites(manifest):
        state = ready(manifest)
        for place, pile in (placed or {}).items():
            state.sites[place].placed = {item: pile.get(item, 0) for item in state.sites[place].needs}
        for place, until in (stands or {}).items():
            state.sites[place].placed = dict(state.sites[place].needs)
            state.sites[place].stands_until = until
        return state

    monkeypatch.setattr(natural, "initial_state", with_sites)


def almost(place, item):
    needs = SITES[place][1]
    return {place: {k: n - (k == item) for k, n in needs.items()}}


def site(engine, place):
    return engine.state.sites[place]


def test_every_building_can_be_made_from_goods_that_exist():
    land = land_of("natural-11")
    assert {kind for kind, _ in SITES.values()} == {"workshop", "garden", "bridge"}
    for place, (_, needs) in land.sites.items():
        assert place in WIDE_CAPACITY and sum(needs.values()) == 9
        assert all(any(room[GOODS.index(item)] for room in WIDE_CAPACITY.values()) for item in needs)
    assert not land_of("natural-10").sites


@pytest.mark.parametrize(
    ("place", "bag", "item", "expected"),
    [
        ("miru", {"wood": 1}, "wood", ("done", None)),
        ("miru", {"clay": 1}, "clay", ("failed", "bahan_tidak_dibutuhkan")),
        ("miru", {"water": 1}, "water", ("failed", "bahan_tidak_dibutuhkan")),
        ("miru", {"fiber": 1}, "wood", ("failed", "tidak_punya_barang")),
        ("miru", {"fiber": 1}, "emas", ("failed", "bahan_tidak_dibutuhkan")),
        ("dako", {"wood": 1}, "wood", ("failed", "tidak_ada_bangunan")),
    ],
)
def test_only_what_is_missing_can_be_placed(monkeypatch, place, bag, item, expected):
    arrange(monkeypatch, {"a01": place}, {"a01": bag})
    engine = world(reply(1, "a01", build(item)), days=1)
    assert result(engine, 1) == expected
    left = {k: v for k, v in being(engine).carrying.items() if v}
    assert left == ({} if expected[0] == "done" else bag)
    assert site(engine, "miru").placed_by == ({"a01": 1} if expected[0] == "done" else {})
    engine.close()


def test_the_last_missing_unit_is_taken_from_only_one(monkeypatch):
    arrange(monkeypatch, dict.fromkeys(ALL, "miru"), dict.fromkeys(ALL, {"stone": 1}), placed=almost("miru", "stone"))
    engine = world(*(reply(1, who, build("stone")) for who in ALL), days=1)
    found = sorted(result(engine, 1, who)[0] for who in ALL)
    assert found.count("done") == 1 and {result(engine, 1, who)[1] for who in ALL} == {None, "bangunan_sudah_jadi"}
    done = happened(engine, "site_done")
    assert len(done) == 1 and done[0]["stands_until"] == 61 and site(engine, "miru").stands_until == 61
    engine.close()


def test_a_building_is_done_only_with_every_unit_and_refuses_what_it_already_has(monkeypatch):
    needs = SITES["miru"][1]
    arrange(monkeypatch, {"a01": "miru", "a02": "miru"}, {"a01": {"wood": 1}, "a02": {"stone": 1}}, placed={"miru": {**needs, "fiber": needs["fiber"] - 1, "stone": 0}})
    engine = world(reply(1, "a01", build("wood")), reply(1, "a02", build("stone")), days=2)
    assert result(engine, 1) == ("failed", "bahan_tidak_dibutuhkan") and being(engine).carrying["wood"] == 1
    assert result(engine, 1, "a02") == ("done", None) and site(engine, "miru").stands_until is None and not happened(engine, "site_done")
    assert request(engine, 2)[1]["place"]["site"]["still_needed"] == {"fiber": 1}
    engine.close()


def test_an_unfinished_building_loses_one_unit_every_fourth_day(monkeypatch):
    arrange(monkeypatch, placed={"miru": {"fiber": 2, "wood": 1}})
    engine = world(days=16)
    assert [e.day for e in engine.store.events() if e.kind == "site_worn"] == [4, 8, 12]
    assert not any(site(engine, "miru").placed.values())
    engine.close()


def test_a_finished_building_stands_sixty_days_and_can_be_made_again(monkeypatch):
    arrange(monkeypatch, {"a01": "miru"}, {"a01": {"stone": 1, "fiber": 1}}, placed=almost("miru", "stone"))
    engine = world(reply(1, "a01", build("stone")), reply(2, "a01", build("fiber")), reply(62, "a01", build("fiber")), days=63)
    assert result(engine, 2) == ("failed", "bangunan_sudah_jadi") and result(engine, 62) == ("done", None)
    assert [e.day for e in engine.store.events() if e.kind == "site_gone"] == [62]
    assert not [e for e in engine.store.events() if e.kind == "site_worn" and e.day < 62]
    assert request(engine, 61)[1]["place"]["site"]["done"] is True and request(engine, 62)[1]["place"]["site"]["done"] is False
    assert site(engine, "miru").placed_by == {"a01": 1}
    engine.close()


@pytest.mark.parametrize(("place", "stands", "days"), [("miru", True, 90), ("miru", False, 30), ("dako", True, 30)])
def test_tools_from_the_workshop_last_longer_for_anyone(monkeypatch, place, stands, days):
    arrange(monkeypatch, {"a01": place}, {"a01": {"fiber": 2}}, stands={"miru": 60} if stands else {})
    engine = world(reply(1, "a01", mix("fiber", "fiber")), days=2)
    assert natural.held(engine.state, "a01")[0].last_day == 1 + days
    assert request(engine, 2)[1]["your_tools"][0]["last_day"] == 1 + days
    engine.close()


def test_the_garden_doubles_growth_only_where_it_stands(monkeypatch):
    def growth(stands):
        with monkeypatch.context() as patch:
            empty = {name: dict.fromkeys(GOODS, 0) for name in WIDE_CAPACITY}
            arrange(patch, stock=empty, stands={"selo": 60} if stands else {})
            engine = world(days=5)
            found = {}
            for p in happened(engine, "regrown"):
                found[p["place_id"], p["item"]] = found.get((p["place_id"], p["item"]), 0) + 1
            engine.close()
            return found

    before, after = growth(False), growth(True)
    assert [before["selo", item] for item in ("fiber", "wood")] == [2, 1]
    assert [after["selo", item] for item in ("fiber", "wood")] == [4, 2]
    slow = [{k: v for k, v in found.items() if k[0] != "selo" and k[1] in ("wood", "clay", "stone")} for found in (before, after)]
    assert slow[0] == slow[1] and len(slow[0]) >= 5


@pytest.mark.parametrize(("begin", "end"), [("gimo", "osta"), ("osta", "gimo")])
@pytest.mark.parametrize("stands", [True, False])
def test_the_bridge_opens_one_water_path_for_everyone(monkeypatch, begin, end, stands):
    arrange(monkeypatch, {"a01": begin, "a02": "hura"}, {"a01": {}, "a02": {}}, stands={"gimo": 60} if stands else {})
    engine = world(reply(1, "a01", go(end)), reply(1, "a02", go("lumi")), days=1)
    assert result(engine, 1) == (("done", None) if stands else ("failed", "terhalang_air"))
    assert result(engine, 1, "a02") == ("failed", "terhalang_air")
    assert request(engine, 1)[1]["place"]["neighbours"][end] == ("biasa" if stands else WATER)
    engine.close()


def test_a_fallen_bridge_leaves_nobody_without_a_way_back(monkeypatch):
    arrange(monkeypatch, {"a01": "osta"}, {"a01": {}}, stands={"gimo": 1})
    wood, fiber = ({"kind": "take", "item": item} for item in ("wood", "fiber"))
    engine = world(reply(2, "a01", go("gimo")), reply(3, "a01", wood), reply(4, "a01", fiber), reply(5, "a01", mix("wood", "fiber")), reply(6, "a01", go("gimo")), days=6)
    assert result(engine, 2) == ("failed", "terhalang_air") and being(engine).place_id == "gimo"
    engine.close()


def test_everyone_present_sees_the_same_plain_facts(monkeypatch):
    arrange(monkeypatch, {"a01": "miru", "a02": "miru", "a03": "dako"}, {"a01": {"wood": 1}})
    engine = world(reply(1, "a01", build("wood")), days=2)
    mine, other, away = (request(engine, 2, who)[1]["place"]["site"] for who in ("a01", "a02", "a03"))
    assert mine == other and away is None
    assert mine == {
        "kind": "workshop", "benefit": "alat yang dibuat di lokasi ini bertahan 90 hari, bukan 30", "done": False,
        "still_needed": {"fiber": 5, "wood": 2, "stone": 1}, "placed": {"wood": 1}, "placed_by": {"a01": 1},
    }
    told = request(engine, 2)[1]["what_happened_to_you"][-1]
    assert (told["action"], told["what"]) == ("build", "1 wood ke bangunan")
    engine.close()


def test_a_place_is_remembered_with_its_building(monkeypatch):
    arrange(monkeypatch, {"a01": "miru"})
    engine = world(reply(1, "a01", go("dako")), days=2)
    known = {k["id"]: k for k in request(engine, 2)[1]["places_you_know"]}
    assert known["miru"]["site"] == "workshop, belum jadi"
    engine.close()


def test_building_can_be_a_step_and_older_worlds_do_not_know_it(monkeypatch):
    arrange(monkeypatch, {"a01": "miru"}, {"a01": {"wood": 1, "fiber": 1}})
    engine = world(reply(1, "a01", plan(build("wood"), build("fiber"))), days=3)
    assert happened(engine, "plan_closed", 3, "a01")[0]["reason"] == "plan_finished" and site(engine, "miru").placed_by == {"a01": 2}
    engine.close()
    for rules in (f"natural-{n}" for n in range(1, 11)):
        with pytest.raises(DecisionRefused, match="union_tag_invalid"):
            parse_decision(json.dumps({"action": build("wood"), "goal_changes": [], "memory_note": None}), rules)


def test_the_rules_describe_buildings_without_asking_for_them():
    engine, before = world(days=1), play(prompt=SHARE_PROMPT, days=1)
    system, old = request(engine, 1)[0], request(before, 1)[0]
    engine.close()
    before.close()
    new = [line for line in system.splitlines() if line not in old.splitlines()]
    assert any(line.startswith("- build:") for line in new) and any("site:" in line for line in new)
    advice = r"\b(sebaiknya|harus|usahakan|bantu|membantu|bersama|kerja sama|gotong|menyumbang|sumbangan|penting|tugas|misi|ayo|jangan)\b"
    assert not re.search(advice, " ".join(new), re.IGNORECASE)
    assert "aus setelah 30 hari, kecuali tertulis lain." in system and "kecuali tertulis lain" not in old
    assert not set(re.findall(r"[a-z]+", system)) & {"workshop", "garden", "bridge", *WIDE_CAPACITY}


def test_idle_worlds_never_finish_anything():
    engine = world(*(reply(1, who, NO_OP) for who in ALL), days=30)
    assert not happened(engine, "site_done") and not happened(engine, "site_worn")
    engine.close()

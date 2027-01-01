"""Kontrak natural-7 sampai natural-9: peta luas dan barang berguna. Rancangan di experiments/rancangan/paket-03-dunia-luas.md."""

import hashlib
import json
import re
from itertools import combinations_with_replacement
from typing import get_args

import pytest

from first_commit.chronos import Engine
from first_commit.estimate import fullest_new
from first_commit.observer import natural_report, render_day, render_summary
from first_commit.pricing import known_prices
from first_commit.providers import natural as provider
from first_commit.providers.natural import NaturalTransport
from first_commit.psyche import DecisionRefused, parse_decision
from first_commit.replay import replay
from first_commit.settings import Settings
from first_commit.store import RunStore
from first_commit.token_cap import LARGEST_REQUEST
from first_commit.worlds import natural
from first_commit.worlds.natural_land import DRY, GOODS, RECIPES, WATER, WIDE_CAPACITY, land_of
from first_commit.worlds.natural_prompt import (
    CHECK_PROMPT,
    FILE_PROMPT,
    NEW_PROMPTS,
    ONLY_FILE_PROMPT,
    PLAN_PROMPT,
    RULES_OF_PROMPT,
    BOX_PROMPT,
    GUIDE_PROMPT,
    TALK_PROMPT,
    TIDY_PROMPT,
    USEFUL_PROMPT,
    VARIANTS,
    WARN_PROMPT,
    WIDE_PROMPT,
    WIDE_USEFUL_PROMPT,
    build_natural_messages,
)
from first_commit.worlds.natural_types import TOOL_DAYS, NaturalObservation, Tool
from helpers import FakeClock
from natural_helpers import happened, make_natural, reply

SAVINGS = {"refill": "tabungan", "energy_ae": 6_000_000}
NO_OP, OBSERVE = {"kind": "no_op"}, {"kind": "observe"}
HIDDEN_GOODS = {"wood", "clay", "stone"}
TOOL_NAMES = {"basket", "raft", "jar", "tool"}


def go(to):
    return {"kind": "move", "to": to}


def take(item):
    return {"kind": "take", "item": item}


def drop(item):
    return {"kind": "drop", "item": item}


def mix(*items):
    return {"kind": "combine", "items": list(items)}


def plan(*steps, **options):
    return {"kind": "set_plan", "steps": list(steps), **options}


def start(monkeypatch, places=None, bags=None, tools=(), stock=None):
    """Mengatur keadaan awal lewat pintu yang sama dengan dunia sungguhan, jadi replay tetap memeriksanya."""
    build = natural.initial_state

    def arranged(manifest):
        state = build(manifest)
        for name, place in (places or {}).items():
            state.beings[name].place_id = place
        for name, bag in (bags or {}).items():
            state.beings[name].carrying = dict.fromkeys(state.beings[name].carrying, 0) | bag
        for index, (kind, holder, last) in enumerate(tools):
            tool = Tool(tool_id=f"alat-uji-{index}", kind=kind, made_by="a01", made_day=0, last_day=last, holder=holder)
            state.tools[tool.tool_id] = tool
        for place, pile in (stock or {}).items():
            state.places[place].stock |= pile
        return state

    monkeypatch.setattr(natural, "initial_state", arranged)


def play(*answers, prompt=WIDE_USEFUL_PROMPT, days=4, **config):
    engine = make_natural(*answers, days=days, prompt=prompt, **{**SAVINGS, **config})
    engine.run_until()
    replay(engine.store)
    return engine


def result(engine, day, agent="a01"):
    p = happened(engine, "action_done", day, agent)[0]
    return p["status"], p["reason"]


def sight(engine, day, agent="a01"):
    return NaturalObservation.model_validate_json(json.dumps(happened(engine, "observation_frozen", day, agent)[0]))


def request(engine, day, agent="a01"):
    system, user = build_natural_messages(sight(engine, day, agent), "undi", engine.manifest.prompt_version, 47)
    return system["content"], json.loads(user["content"])


def being(engine, name="a01"):
    return engine.state.beings[name]


# Dunia lama


def test_the_previous_prompt_is_byte_for_byte_the_same():
    engine = make_natural(generator="demo", days=20, prompt=PLAN_PROMPT, **SAVINGS)
    engine.run_until()
    views = [NaturalObservation.model_validate_json(json.dumps(p)) for p in happened(engine, "observation_frozen")]
    bodies = [build_natural_messages(o, order, PLAN_PROMPT, 47) for o in views for order in ("undi", "baku", "terbalik")]
    events = [e.model_dump(mode="json") for e in engine.store.events()]
    engine.close()
    seals = [hashlib.sha256(json.dumps(body, ensure_ascii=False).encode()).hexdigest()[:24] for body in (bodies, events)]
    assert seals == ["d8a4cce62ac7b8412f80580e", "a0eba83a701b6609a5a679bf"]


PACKET_THREE = {
    "alam-id-20": ("4c2cf5e0542d2131e1fa6adf", "a9f41981c80775148a628542"),
    "alam-id-19": ("3480600a979f56c2e784813a", "d8f5a24929d7a3bf65c6a677"),
    "alam-id-18": ("6265182294f836957dd1bb2d", "44f3e21351fa471c7ea2ace8"),
    "alam-id-17": ("2ecea53d8e3bf0fc71b2b68a", "860e0826bca8055093324292"),
    "alam-id-16": ("0744bb800fe49dcca6803c4e", "042f61d91ae8f27efd18d2ae"),
    "alam-id-15": ("7b2b7cbc33c2f0441a2eb91e", "78456f4aed9266017e9b8068"),
    "alam-id-14": ("7947951e6c528ddd58e6ff75", "b32ecf5766eede3ed5ca9fba"),
    "alam-id-13": ("0975397100f0c3bb39b3d723", "1f187c727634b7da7f8d822b"),
    "alam-id-10": ("34e1d4aeed630997f887646d", "90794bafeaf8d1e48aaf66c8"),
    "alam-id-11": ("328fc8b73b60332ed02074e4", "a748c7304c213bf915543f61"),
    "alam-id-12": ("8ba9cbe8099e94122b3d7fb8", "c41f459fdd6e3fec91790be8"),
}


@pytest.mark.parametrize("prompt", sorted(PACKET_THREE))
def test_the_wide_worlds_stay_the_same_after_sharing_was_added(prompt):
    engine = make_natural(generator="demo", days=40, seed=7, prompt=prompt, **SAVINGS)
    engine.run_until()
    views = [NaturalObservation.model_validate_json(json.dumps(p)) for p in happened(engine, "observation_frozen")]
    bodies = [build_natural_messages(o, "undi", prompt, 47) for o in views]
    events = [e.model_dump(mode="json") for e in engine.store.events()]
    engine.close()
    assert tuple(hashlib.sha256(json.dumps(b, ensure_ascii=False).encode()).hexdigest()[:24] for b in (bodies, events)) == PACKET_THREE[prompt]


def test_old_events_never_carry_the_new_fields():
    engine = make_natural(generator="demo", days=12, prompt=PLAN_PROMPT, **SAVINGS)
    engine.run_until()
    text = json.dumps([e.model_dump(mode="json") for e in engine.store.events()])
    engine.close()
    assert not re.search(r'"(known_places|tools|tools_here|tried|carry_limit|what|seen|tool|wood|clay|stone)":', text)


def test_every_variant_can_be_chosen_in_the_settings():
    assert get_args(Settings.model_fields["variant"].annotation) == tuple(VARIANTS)
    assert Settings().variant == "gabungan"


def test_each_switch_has_its_own_variant():
    assert {name: RULES_OF_PROMPT[VARIANTS[name]] for name in ("luas", "guna", "luas-guna", "berbagi", "bersama", "berkas", "ingatan", "merapikan", "coretan", "pemeriksa", "bicara", "kotak", "kelola")} == {
        "luas": "natural-7", "guna": "natural-8", "luas-guna": "natural-9", "berbagi": "natural-10",
        "bersama": "natural-11", "berkas": "natural-12", "ingatan": "natural-13", "merapikan": "natural-14", "coretan": "natural-15", "pemeriksa": "natural-16", "bicara": "natural-17", "kotak": "natural-18", "kelola": "natural-19",
    }
    assert (land_of("natural-7").recipes, land_of("natural-8").paths) == ({}, None)
    assert land_of("natural-9").recipes and land_of("natural-9").paths and land_of("natural-6") is None


@pytest.mark.parametrize(
    ("rules", "accepted", "refused"),
    [
        ("natural-6", [{"kind": "move", "direction": 1, "steps": 1}, take("water")], [go("miru"), take("wood"), mix("fiber", "fiber")]),
        ("natural-7", [go("miru"), take("water")], [{"kind": "move", "direction": 1, "steps": 1}, take("wood"), mix("fiber", "fiber")]),
        ("natural-8", [{"kind": "move", "direction": 1, "steps": 2}, take("wood"), mix("fiber", "fiber")], [go("miru")]),
        ("natural-9", [go("miru"), take("wood"), mix("fiber", "fiber")], [{"kind": "move", "direction": 1, "steps": 1}, mix("fiber"), go("MIRU !")]),
    ],
)
def test_each_world_only_accepts_its_own_actions(rules, accepted, refused):
    def body(action):
        return json.dumps({"action": action, "goal_changes": [], "memory_note": None})

    for action in accepted:
        assert parse_decision(body(action), rules) and parse_decision(body(plan(action)), rules)
    for action in refused:
        for wrapped in (action, plan(action)):
            with pytest.raises(DecisionRefused):
                parse_decision(body(wrapped), rules)


# Peta


def reachable(paths, begin, closed=()):
    seen, queue = {begin}, [begin]
    while queue:
        for name, kind in paths[queue.pop()].items():
            if name not in seen and kind not in closed:
                seen.add(name)
                queue.append(name)
    return seen


@pytest.mark.parametrize("rules", ["natural-7", "natural-9"])
def test_every_place_can_be_reached(rules):
    land = land_of(rules)
    assert all(land.paths[b][a] == kind for a, near in land.paths.items() for b, kind in near.items())
    assert all(reachable(land.paths, place) == set(WIDE_CAPACITY) for place in WIDE_CAPACITY)
    dry_land = reachable(land.paths, "dako", closed=(WATER,))
    assert dry_land == set(WIDE_CAPACITY) - ({"lumi", "osta"} if rules == "natural-9" else set())
    assert len(land.starts) == 5 and all(any(room.values()) for room in land.capacity.values())


@pytest.mark.parametrize(
    ("place", "to", "bag", "tools", "expected", "water"),
    [
        ("dako", "miru", {}, (), ("done", None), 0),
        ("dako", "selo", {}, (), ("failed", "bukan_tetangga"), 0),
        ("dako", "atlantis", {}, (), ("failed", "bukan_tetangga"), 0),
        ("dako", "dako", {}, (), ("failed", "bukan_tetangga"), 0),
        ("tavi", "hura", {"water": 2}, (), ("done", None), 1),
        ("tavi", "hura", {"fiber": 2}, (), ("failed", "butuh_satu_water"), 0),
        ("tavi", "hura", {"water": 2}, ("jar",), ("done", None), 2),
        ("tavi", "hura", {}, ("jar",), ("done", None), 0),
        ("gimo", "osta", {"water": 2}, (), ("failed", "terhalang_air"), 2),
        ("gimo", "osta", {"water": 2}, ("raft",), ("done", None), 2),
    ],
)
def test_paths_follow_their_kind(monkeypatch, place, to, bag, tools, expected, water):
    start(monkeypatch, {"a01": place}, {"a01": bag}, [(kind, "a01", 30) for kind in tools])
    engine = play(reply(1, "a01", go(to)), days=1)
    assert result(engine, 1) == expected
    assert being(engine).place_id == (to if expected[0] == "done" else place)
    assert being(engine).carrying["water"] == water
    engine.close()


def test_water_paths_are_open_when_goods_have_no_use(monkeypatch):
    start(monkeypatch, {"a01": "gimo"})
    engine = play(reply(1, "a01", go("osta")), prompt=WIDE_PROMPT, days=1)
    assert result(engine, 1) == ("done", None)
    engine.close()


def test_observe_shows_the_neighbours_tomorrow_and_a_visit_adds_the_paths(monkeypatch):
    start(monkeypatch, {"a01": "gimo"})
    engine = play(reply(1, "a01", OBSERVE), reply(2, "a01", go("pola")), reply(3, "a01", go("gimo")), days=4)
    assert request(engine, 1)[1]["places_you_know"] == []
    known = {k["id"]: k for k in request(engine, 2)[1]["places_you_know"]}
    assert set(known) == {"pola", "selo", "osta"} and all(k["seen_on"] == 1 and "neighbours" not in k for k in known.values())
    assert known["osta"]["stock"].keys() == {"water", "fiber", "wood"}
    known = {k["id"]: k for k in request(engine, 4)[1]["places_you_know"]}
    assert known["pola"]["neighbours"] == {"neru": "biasa", "gimo": "biasa"} and known["pola"]["seen_on"] == 3
    assert "gimo" not in known
    engine.close()


def test_looking_again_keeps_the_paths_and_what_is_remembered_can_be_old(monkeypatch):
    start(monkeypatch, {"a01": "gimo", "a02": "pola"})
    others = [reply(day, "a02", take("wood")) for day in (3, 4)]
    engine = play(reply(1, "a01", go("pola")), reply(2, "a01", go("gimo")), reply(5, "a01", OBSERVE), *others, days=6)
    before, after = ({k.place_id: k for k in sight(engine, day).known_places}["pola"] for day in (5, 6))
    assert (before.day, before.stock["wood"]) == (2, 5) and (after.day, after.stock["wood"]) == (5, 3)
    assert before.paths == after.paths and after.paths
    engine.close()


# Barang dan resep


@pytest.mark.parametrize("prompt", [USEFUL_PROMPT, WIDE_USEFUL_PROMPT])
def test_every_pair_gives_exactly_what_the_table_says(monkeypatch, prompt):
    recipes = land_of(RULES_OF_PROMPT[prompt]).recipes
    assert set(recipes) == set(RECIPES) - (set() if prompt == WIDE_USEFUL_PROMPT else {("fiber", "wood")})
    pairs = [tuple(sorted(pair)) for pair in combinations_with_replacement(GOODS, 2)]
    for first in range(0, len(pairs), 10):
        with monkeypatch.context() as patch:
            some = dict(zip((f"a{n:02d}" for n in range(1, 11)), pairs[first : first + 10]))
            start(patch, bags={who: {i: pair.count(i) for i in pair} for who, pair in some.items()})
            engine = play(*(reply(1, who, mix(*reversed(pair))) for who, pair in some.items()), prompt=prompt, days=2)
            for who, pair in some.items():
                made, tools = recipes.get(pair), natural.held(engine.state, who)
                assert result(engine, 1, who) == (("done", None) if made else ("failed", "tidak_menghasilkan"))
                assert [t.kind for t in tools] == ([made] if made else [])
                assert sum(being(engine, who).carrying.values()) == (0 if made else 2)
                tried = request(engine, 2, who)[1]["combinations_you_tried"]
                assert tried == [{"items": list(pair), "result": made}]
            engine.close()


@pytest.mark.parametrize(("bag", "pair"), [({"fiber": 1}, ("fiber", "fiber")), ({"fiber": 2}, ("fiber", "wood")), ({}, ("gold", "gold"))])
def test_missing_goods_teach_nothing(monkeypatch, bag, pair):
    start(monkeypatch, bags={"a01": bag})
    engine = play(reply(1, "a01", mix(*pair)), days=2)
    assert result(engine, 1) == ("failed", "tidak_punya_barang") and being(engine).tried == {}
    assert not engine.state.tools
    engine.close()


def test_a_basket_widens_the_bag_and_a_worn_one_leaves_what_is_carried(monkeypatch):
    start(monkeypatch, {"a01": "miru"}, {"a01": {"fiber": 3}}, [("basket", "a01", 5)])
    grab = [reply(day, "a01", take("water")) for day in range(1, 8)]
    engine = play(*grab, days=8)
    assert [result(engine, day)[0] for day in range(1, 5)] == ["done", "done", "done", "failed"]
    assert request(engine, 5)[1]["room_left"] == 0 and request(engine, 5)[1]["carry_limit"] == 7
    view = request(engine, 6)[1]
    assert (view["carry_limit"], view["room_left"], view["your_tools"]) == (4, 0, [])
    assert sum(view["carrying"].values()) == 6 and result(engine, 6) == ("failed", "bawaan_penuh")
    assert [f["what"] for f in view["what_happened_to_you"] if f["action"] == "tool_worn"] == ["basket"]
    engine.close()


def test_the_tool_takes_two_only_when_two_exist_and_fit(monkeypatch):
    start(monkeypatch, {"a01": "miru", "a02": "miru", "a03": "keti"}, {"a01": {}, "a02": {"fiber": 2}, "a03": {}},
          [("tool", name, 30) for name in ("a01", "a02", "a03")])
    engine = play(reply(1, "a01", take("water")), reply(1, "a02", take("water")), reply(1, "a03", take("water")), days=1)
    assert [being(engine, name).carrying["water"] for name in ("a01", "a02", "a03")] == [2, 1, 1]
    engine.close()


def test_a_tool_lasts_thirty_days_even_while_its_owner_sleeps(monkeypatch):
    start(monkeypatch, bags={"a01": {"fiber": 2}})
    naps = [reply(day, "a01", {"kind": "rest", "days": 7}) for day in (26, 33)]
    engine = play(reply(1, "a01", mix("fiber", "fiber")), *naps, days=35)
    worn = [e for e in engine.store.events() if e.kind == "tool_worn"]
    assert [(e.day, e.payload["holder"]) for e in worn] == [(1 + TOOL_DAYS + 1, "a01")]
    assert request(engine, 26)[1]["your_tools"][0]["last_day"] == 31
    engine.close()


def test_a_tool_changes_hands_through_the_ground_from_the_next_day(monkeypatch):
    start(monkeypatch, {"a01": "dako", "a02": "dako", "a03": "dako"}, {}, [("raft", "a01", 30)])
    engine = play(
        reply(1, "a01", drop("raft")), reply(1, "a02", take("raft")), reply(2, "a02", take("raft")), reply(2, "a03", take("raft")), days=3
    )
    assert result(engine, 1) == ("done", None) and result(engine, 1, "a02") == ("failed", "stok_kosong")
    assert sorted(result(engine, 2, who) for who in ("a02", "a03")) == [("conflict", "keduluan"), ("done", None)]
    assert request(engine, 2, "a02")[1]["place"]["tools"] == ["raft"] and request(engine, 3, "a01")[1]["place"]["tools"] == []
    assert [t.holder in ("a02", "a03") for t in engine.state.tools.values()] == [True]
    engine.close()


def test_nobody_can_take_a_tool_on_the_day_it_is_put_down(monkeypatch):
    others = [f"a{n:02d}" for n in range(2, 11)]
    start(monkeypatch, dict.fromkeys(["a01", *others], "dako"), {}, [("raft", "a01", 30)])
    engine = play(reply(1, "a01", drop("raft")), *(reply(1, who, take("raft")) for who in others), days=1)
    order = [p["agent_id"] for p in happened(engine, "action_done")]
    assert order.index("a01") < len(order) - 1 and {result(engine, 1, who)[0] for who in others} == {"failed"}
    engine.close()


def test_the_jar_also_works_on_the_old_ring(monkeypatch):
    start(monkeypatch, {"a01": "l0", "a02": "l0"}, {"a01": {}, "a02": {}}, [("jar", "a01", 30)])
    far = {"kind": "move", "direction": 1, "steps": 2}
    engine = play(reply(1, "a01", far), reply(1, "a02", far), prompt=USEFUL_PROMPT, days=1)
    assert (result(engine, 1), result(engine, 1, "a02")) == (("done", None), ("failed", "butuh_satu_water"))
    engine.close()


def test_ground_never_refuses_goods_so_a_full_bag_is_never_a_trap(monkeypatch):
    start(monkeypatch, {"a01": "osta"}, {"a01": {"stone": 4}})
    engine = play(*(reply(day, "a01", drop("stone")) for day in range(1, 5)), days=4)
    assert [result(engine, day)[0] for day in range(1, 5)] == ["done"] * 4 and being(engine).carrying["stone"] == 0
    engine.close()


def test_goods_grow_back_at_their_own_pace(monkeypatch):
    empty = {name: dict.fromkeys(GOODS, 0) for name in WIDE_CAPACITY}
    start(monkeypatch, stock=empty)
    engine = play(days=60)
    days = {}
    for e in engine.store.events():
        if e.kind == "regrown":
            days.setdefault((e.payload["place_id"], e.payload["item"]), []).append(e.day)
    pace = {"water": 1, "fiber": 2, "wood": 4, "clay": 6, "stone": 10}
    for (place, item), found in days.items():
        assert all((b - a) % pace[item] == 0 for a, b in zip(found, found[1:])), (place, item)
        assert WIDE_CAPACITY[place][GOODS.index(item)] and found[0] <= pace[item]
    assert {item for _, item in days} == set(GOODS)
    engine.close()


def test_plans_can_walk_and_combine(monkeypatch):
    start(monkeypatch, {"a01": "selo"}, {"a01": {"fiber": 1}})
    engine = play(reply(1, "a01", plan(take("wood"), mix("wood", "fiber"), go("gimo"), go("osta"))), days=6)
    assert happened(engine, "plan_closed", None, "a01") == [{"agent_id": "a01", "plan_id": "a01-p001", "reason": "plan_finished", "decision_id": "a01-d001"}]
    assert being(engine).place_id == "osta"
    engine.close()


# Tidak ada yang terjebak


def escape(obs, home="dako"):
    """Pulang hanya dengan memakai yang terlihat. Resep rakit dan peta dianggap sudah dikenal."""
    paths, bag = land_of("natural-9").paths, {k: v for k, v in obs.carrying.items() if v}
    tools, here = {t.kind for t in obs.tools}, obs.place_id
    room = obs.carry_limit - sum(bag.values()) - len(obs.tools)
    across = here in ("osta", "lumi")
    if across and "raft" not in tools:
        if bag.get("wood") and bag.get("fiber"):
            return mix("wood", "fiber")
        if here == "lumi":
            return go("osta")
        needed = "fiber" if bag.get("wood") else "wood"
        if room > 0:
            return take(needed) if obs.stock[needed] else NO_OP
        extra = next((i for i, n in bag.items() if n > (i in ("wood", "fiber"))), None)
        return drop(extra or obs.tools[0].kind)
    if here in ("hura", "keti", "vosa") and not bag.get("water") and "jar" not in tools:
        if not obs.stock["water"]:
            return go("keti") if here in ("hura", "vosa") else go("vosa")
        return take("water") if room > 0 else drop(next(iter(bag), None) or obs.tools[0].kind)
    route = {"osta": "gimo", "lumi": "osta", "gimo": "selo", "selo": "miru", "miru": "dako", "tavi": "selo", "neru": "miru",
             "pola": "neru", "hura": "keti", "keti": "vosa", "vosa": "dako"}
    return NO_OP if here == home else go(route[here]) if route[here] in paths[here] else NO_OP


@pytest.mark.parametrize("place", sorted(WIDE_CAPACITY))
@pytest.mark.parametrize("bag", [{"stone": 4}, {"wood": 4}, {"fiber": 4}, {"clay": 3, "stone": 1}, {}])
def test_ten_crowded_individuals_always_get_home_from_anywhere(monkeypatch, place, bag):
    everyone = [f"a{n:02d}" for n in range(1, 11)]
    start(monkeypatch, dict.fromkeys(everyone, place), dict.fromkeys(everyone, bag), stock={p: dict.fromkeys(GOODS, 0) for p in WIDE_CAPACITY})
    monkeypatch.setattr(provider, "invent", lambda generator, obs, seed: {"action": escape(obs), "goal_changes": [], "memory_note": None})
    engine = make_natural(days=150, prompt=WIDE_USEFUL_PROMPT, **SAVINGS)
    while engine.next_event() is not None and any(b.place_id != "dako" for b in engine.state.beings.values()):
        pass
    left = {b.agent_id: b.place_id for b in engine.state.beings.values() if b.place_id != "dako"}
    engine.close()
    assert not left


# Tidak ada yang bocor


@pytest.mark.parametrize("prompt", NEW_PROMPTS)
def test_the_rules_name_no_place_no_hidden_good_and_no_recipe(prompt):
    engine = play(prompt=prompt, days=1)
    system = request(engine, 1)[0]
    engine.close()
    words = set(re.findall(r"[a-z_]+", system))
    assert not words & (set(WIDE_CAPACITY) | HIDDEN_GOODS | TOOL_NAMES | {"dua belas", "sepuluh"})
    if prompt != USEFUL_PROMPT:
        assert "lima lokasi" not in system and "melingkar" not in system
    advice = r"\b(sebaiknya|usahakan|jelajahi|harus|penting|bagus|jangan|lebih baik|coba)\b"
    assert not re.search(advice, system.replace("yang pernah kamu coba", ""), re.IGNORECASE)


@pytest.mark.parametrize("prompt", NEW_PROMPTS)
@pytest.mark.parametrize("seed", [3, 47])
def test_nobody_is_told_what_they_have_not_seen(prompt, seed):
    engine = make_natural(generator="demo", days=50, seed=seed, prompt=prompt, **SAVINGS)
    engine.run_until()
    places, goods = {}, {}
    names = set(WIDE_CAPACITY)
    for e in engine.store.events():
        p, who = e.payload, e.payload.get("agent_id")
        if e.kind == "observation_frozen":
            seen, had = places.setdefault(who, set()), goods.setdefault(who, {"water", "fiber"})
            if prompt != USEFUL_PROMPT:
                seen |= {p["place_id"], *p["neighbours"]}
            had |= {k for k, n in p["stock"].items() if n} | {k for k, n in p["capacity"].items() if n}
            had |= {t["kind"] for t in p.get("tools_here", [])}
            if site := p.get("site"):
                had |= set(site["needs"])
            had |= {k for s in p["present"] for k in [*s.get("carrying", {}), *s.get("tools", [])]} | {r["item"] for r in p.get("requests", [])}
            text = build_natural_messages(NaturalObservation.model_validate_json(json.dumps(p)), "undi", prompt, seed)[1]["content"]
            words = set(re.findall(r'"([a-z]+)"|([a-z]+)->([a-z]+)', text))
            words = {w for group in words for w in group if w} | set(re.findall(r"\d ([a-z]+)", text))
            assert not (words & names) - seen, (who, e.day)
            assert not (words & (HIDDEN_GOODS | TOOL_NAMES)) - had, (who, e.day)
        elif e.kind == "action_done":
            goods[who] |= {t["kind"] for t in [p["changes"].get("tool")] if t}
            if given := p["changes"].get("given"):
                goods.setdefault(given["to"], set()).add(given["item"])
            for stock in p["changes"].get("seen", {}).values():
                goods[who] |= set(stock)
    engine.close()


# Keutuhan


def audit(engine):
    """Menghitung ulang semua barang dan alat hanya dari event."""
    land = land_of(engine.manifest.rules_version)
    stock = {place: dict(room) for place, room in land.capacity.items()}
    waiting = {place: dict.fromkeys(land.things, 0) for place in stock}
    bags = {f"a{n:02d}": dict.fromkeys(land.things, 0) | {"water": 1, "fiber": 1} for n in range(1, 11)}
    tools, at, lost = {}, {}, {}
    sites = {place: dict.fromkeys(needs, 0) for place, (_, needs) in land.sites.items()}
    for e in engine.store.events():
        p = e.payload
        if e.kind == "drop_released":
            waiting[p["place_id"]][p["item"]] -= p["qty"]
            stock[p["place_id"]][p["item"]] += p["qty"]
        elif e.kind == "regrown":
            assert stock[p["place_id"]][p["item"]] < land.capacity[p["place_id"]][p["item"]]
            stock[p["place_id"]][p["item"]] += p["qty"]
        elif e.kind == "decayed":
            lost[e.day] = lost.get(e.day, 0) + p["qty"]
            stock[p["place_id"]][p["item"]] -= p["qty"]
        elif e.kind == "site_worn":
            sites[p["place_id"]][p["item"]] -= 1
            assert e.day % 4 == 0 and sites[p["place_id"]][p["item"]] >= 0
        elif e.kind == "site_done":
            assert sites[p["place_id"]] == land.sites[p["place_id"]][1] and p["stands_until"] == e.day + 60
        elif e.kind == "site_gone":
            sites[p["place_id"]] = dict.fromkeys(sites[p["place_id"]], 0)
        elif e.kind == "tool_worn":
            assert e.day == tools.pop(p["tool_id"])["last_day"] + 1
        elif e.kind == "observation_frozen":
            who = p["agent_id"]
            assert (p["stock"], p["carrying"]) == (stock[p["place_id"]], bags[who]) and at.get(who, p["place_id"]) == p["place_id"]
            at[who] = p["place_id"]
            mine = [t for t in tools.values() if t["holder"] == who]
            if land.recipes:
                assert {t["tool_id"] for t in p["tools"]} == {t["tool_id"] for t in mine}
                assert sum(bags[who].values()) + len(mine) <= 7
        elif e.kind == "action_done":
            who, place, change = p["agent_id"], p["from_place"], p["changes"]
            assert at.get(who, place) == place
            for pile, name in ((bags[who], "carrying"), (stock[place], "stock"), (waiting[place], "waiting")):
                for item, qty in change[name].items():
                    pile[item] += qty
                    assert pile[item] >= 0
            if p["action"]["kind"] == "take" and p["status"] == "done" and not change.get("tool"):
                assert change["carrying"] == {k: -v for k, v in change["stock"].items()}
            if built := change.get("built"):
                assert change["carrying"] == {built["item"]: -1} and change["used"] == {built["item"]: 1}
                sites[place][built["item"]] += 1
                assert sites[place][built["item"]] <= land.sites[place][1][built["item"]]
            given = change.get("given")
            assert bool(given) == (p["action"]["kind"] == "give" and p["status"] == "done")
            if given:
                assert at.get(given["to"], place) == place and given["to"] != who
                if not change.get("tool"):
                    assert change["carrying"] == {given["item"]: -1}
                    bags[given["to"]][given["item"]] += 1
            if tool := change.get("tool"):
                before = tools.get(tool["tool_id"])
                assert (before is None) == (p["action"]["kind"] == "combine")
                assert before is None or {before["holder"], tool["holder"]} == {who, given["to"] if given else place}
                tools[tool["tool_id"]] = tool
            at[who] = change["place_id"] or place
    assert set(lost.values()) == {1}
    final = engine.state
    assert {n: b.carrying for n, b in final.beings.items()} == bags and {n: p.stock for n, p in final.places.items()} == stock
    assert {n: t.model_dump(mode="json") for n, t in final.tools.items()} == tools
    assert {n: s.placed for n, s in final.sites.items()} == sites
    return tools


@pytest.mark.parametrize("prompt", NEW_PROMPTS)
@pytest.mark.parametrize("seed", range(5))
def test_random_worlds_keep_every_unit(prompt, seed):
    engine = make_natural(generator="demo", days=60, seed=seed, prompt=prompt, **SAVINGS)
    engine.run_until()
    audit(engine)
    for day in (0, 1, 31, 59):
        replay(engine.store, from_day=day)
    decisions = happened(engine, "decision_made")
    wrong = {d["outcome"] for d in decisions if not d["valid"]}
    assert decisions and wrong <= ({"budget_denied"} if prompt in (FILE_PROMPT, ONLY_FILE_PROMPT, TIDY_PROMPT, CHECK_PROMPT, WARN_PROMPT, TALK_PROMPT, BOX_PROMPT, GUIDE_PROMPT) else set())
    engine.close()


@pytest.mark.parametrize("prompt", NEW_PROMPTS)
def test_stopping_after_any_event_changes_nothing(tmp_path, prompt):
    config = {"generator": "demo", "days": 5, "seed": 9, "prompt": prompt, **SAVINGS}
    straight = make_natural(**config)
    straight.run_until()
    expected = [e.model_dump(mode="json") for e in straight.store.events()]
    clock, path = FakeClock(), tmp_path / "w.sqlite"
    engine = make_natural(path=path, clock=clock, **config)
    while engine.next_event() is not None:
        engine.close()
        engine = Engine(RunStore(path, clock), clock)
    assert [e.model_dump(mode="json") for e in engine.store.events()] == expected and engine.state == straight.state
    engine.close()
    straight.close()


@pytest.mark.parametrize("prompt", NEW_PROMPTS)
def test_real_requests_stay_below_the_largest_one(prompt):
    price = known_prices()["cx/gpt-6-luna"]
    transport = NaturalTransport(None, price, "undi", prompt, 47)
    most = len(transport.body(fullest_new(prompt)))
    engine = make_natural(generator="demo", days=60, seed=5, prompt=prompt, **SAVINGS)
    engine.run_until()
    sizes = [d["context"]["body_bytes"] for d in happened(engine, "decision_made")]
    engine.close()
    assert max(sizes) < most < LARGEST_REQUEST


def test_the_official_report_reads_the_new_worlds():
    engine = make_natural(generator="demo", days=12, prompt=WIDE_USEFUL_PROMPT, **SAVINGS)
    engine.run_until()
    report = natural_report(engine.store)
    assert render_summary(report["summary"]) and "combine" in report["summary"]["tried"]
    assert all(render_day(engine.manifest, engine.store.events(), "a01", day) for day in range(1, 13))
    engine.close()


def test_dry_and_water_paths_both_exist():
    kinds = [kind for near in land_of("natural-9").paths.values() for kind in near.values()]
    assert (kinds.count(DRY), kinds.count(WATER)) == (4, 4)

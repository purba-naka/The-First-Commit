"""Peta, letak barang dan resep dunia sejak natural-7. Versi lama tidak memakainya."""

from __future__ import annotations

from typing import NamedTuple

from .natural_types import BOX_RULES, BUILD_RULES, CAPACITY, FILE_RULES, GUIDE_RULES, ONLY_FILE_RULES, PLACES, SHARE_RULES, TALK_RULES, THINGS, TIDY_RULES, WARN_RULES, USEFUL_RULES, WIDE_RULES

PLAIN, DRY, WATER = "biasa", "kering", "air"
GOODS = ("water", "fiber", "wood", "clay", "stone")
STARTS = ("dako", "miru", "selo", "tavi", "neru")
WIDE_CAPACITY = {
    "dako": (4, 3, 0, 0, 0),
    "miru": (5, 2, 0, 0, 0),
    "selo": (0, 4, 2, 0, 0),
    "tavi": (3, 0, 2, 0, 0),
    "neru": (2, 4, 0, 0, 0),
    "pola": (0, 2, 5, 0, 0),
    "gimo": (3, 0, 0, 0, 2),
    "hura": (0, 2, 0, 3, 0),
    "keti": (1, 0, 2, 0, 4),
    "vosa": (2, 0, 0, 4, 0),
    "lumi": (4, 0, 0, 3, 3),
    "osta": (5, 5, 4, 0, 0),
}
WIDE_PATHS = (
    ("dako", "miru", PLAIN), ("miru", "selo", PLAIN), ("selo", "tavi", PLAIN), ("miru", "neru", PLAIN),
    ("neru", "pola", PLAIN), ("pola", "gimo", PLAIN), ("selo", "gimo", PLAIN), ("hura", "keti", PLAIN),
    ("keti", "vosa", PLAIN), ("lumi", "osta", PLAIN), ("tavi", "hura", DRY), ("dako", "vosa", DRY),
    ("gimo", "osta", WATER), ("hura", "lumi", WATER),
)
RING_EXTRA = {"wood": (0, 3, 0, 2, 0), "clay": (0, 0, 3, 0, 0), "stone": (0, 0, 0, 0, 3)}
SLOW = {"water": 1, "fiber": 2, "wood": 4, "clay": 6, "stone": 10}
RECIPES = {
    ("fiber", "fiber"): "basket",
    ("fiber", "wood"): "raft",
    ("clay", "water"): "jar",
    ("stone", "wood"): "tool",
}

SITES = {
    "miru": ("workshop", {"fiber": 5, "wood": 3, "stone": 1}),
    "selo": ("garden", {"fiber": 5, "wood": 3, "clay": 1}),
    "gimo": ("bridge", {"wood": 5, "fiber": 3, "stone": 1}),
}
BRIDGED = frozenset({"gimo", "osta"})


class Land(NamedTuple):
    things: tuple[str, ...]
    starts: tuple[str, ...]
    capacity: dict[str, dict[str, int]]
    paths: dict[str, dict[str, str]] | None
    grows: dict[str, int]
    recipes: dict[tuple[str, str], str]
    shares: bool = False
    sites: dict[str, tuple[str, dict[str, int]]] = {}
    files: bool = False
    journal: bool = True
    tidies: bool = False
    warns: bool = False
    talks: bool = False
    boxes: bool = False
    guides: bool = False


def _paths(open_water: bool) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {name: {} for name in WIDE_CAPACITY}
    for a, b, kind in WIDE_PATHS:
        found[a][b] = found[b][a] = PLAIN if open_water and kind == WATER else kind
    return found


def _build(rules: str) -> Land:
    wide, useful = rules in WIDE_RULES, rules in USEFUL_RULES
    things = GOODS if useful else THINGS
    if wide:
        capacity = {place: dict(zip(things, room)) for place, room in WIDE_CAPACITY.items()}
    else:
        table = CAPACITY | RING_EXTRA
        capacity = {place: {thing: table[thing][index] for thing in things} for index, place in enumerate(PLACES)}
    recipes = {pair: made for pair, made in RECIPES.items() if wide or made != "raft"} if useful else {}
    return Land(
        things=things,
        starts=STARTS if wide else PLACES,
        capacity=capacity,
        paths=_paths(open_water=not useful) if wide else None,
        grows={thing: SLOW[thing] if useful else 1 for thing in things},
        recipes=recipes,
        shares=rules in SHARE_RULES,
        sites=SITES if rules in BUILD_RULES else {},
        files=rules in FILE_RULES,
        journal=rules not in ONLY_FILE_RULES,
        tidies=rules in TIDY_RULES,
        warns=rules in WARN_RULES,
        talks=rules in TALK_RULES,
        boxes=rules in BOX_RULES,
        guides=rules in GUIDE_RULES,
    )


LANDS = {rules: _build(rules) for rules in sorted(WIDE_RULES | USEFUL_RULES)}


def land_of(rules: str) -> Land | None:
    return LANDS.get(rules)

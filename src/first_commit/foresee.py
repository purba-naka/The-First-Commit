"""Meramal kegagalan yang sudah pasti dari hal yang dilihat individu: isi tas, batas bawaan, jalur dan percobaan lama.

Tidak pernah memakai keadaan dunia yang tersembunyi. Yang belum pasti dianggap berhasil, jadi peringatannya sedikit tetapi dapat dipercaya."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .worlds.natural_land import DRY, WATER
from .worlds.natural_types import BASKET_LIMIT, NaturalObservation

TOOLS = ("basket", "raft", "jar", "tool")


@dataclass(frozen=True)
class Problem:
    step: int
    action: str
    reason: str


@dataclass
class _Bag:
    place: str
    goods: dict[str, int]
    tools: list[str]
    limit: int
    roads: dict[str, dict[str, str]]
    moved: bool = False

    @property
    def room(self) -> int:
        return self.limit - sum(self.goods.values()) - len(self.tools)

    def has(self, item: str) -> bool:
        return item in self.tools or self.goods.get(item, 0) > 0

    def give_up(self, item: str) -> None:
        if item in self.tools:
            self.tools.remove(item)
        else:
            self.goods[item] -= 1

    def add(self, item: str) -> None:
        if item in TOOLS:
            self.tools.append(item)
            self.limit = BASKET_LIMIT if item == "basket" else self.limit
        else:
            self.goods[item] = self.goods.get(item, 0) + 1


def _try(bag: _Bag, obs: NaturalObservation, act: dict[str, Any]) -> str | None:
    kind, item = act["kind"], act.get("item")
    if kind == "take":
        if bag.room <= 0:
            return "bawaan_penuh"
        bag.add(item)
    elif kind in ("drop", "give", "build"):
        if kind == "build" and not bag.moved:
            if obs.site is None:
                return "tidak_ada_bangunan"
            if obs.site.stands_until is not None:
                return "bangunan_sudah_jadi"
            if item not in obs.site.needs or obs.site.placed[item] >= obs.site.needs[item]:
                return "bahan_tidak_dibutuhkan"
        if not bag.has(item):
            return "tidak_punya_barang"
        bag.give_up(item)
    elif kind == "combine":
        pair = list(act["items"])
        if any(bag.goods.get(name, 0) < pair.count(name) for name in pair):
            return "tidak_punya_barang"
        known = {tuple(sorted(key.split("+"))): made for key, made in (obs.tried or {}).items()}
        key = tuple(sorted(pair))
        if key in known and known[key] is None:
            return "tidak_menghasilkan"
        if made := known.get(key):
            for name in pair:
                bag.goods[name] -= 1
            bag.add(made)
        else:
            bag.limit += 1
    elif kind == "move" and "to" in act:
        near = bag.roads.get(bag.place)
        if near is not None:
            road = near.get(act["to"])
            if road is None:
                return "bukan_tetangga"
            if road == WATER and "raft" not in bag.tools:
                return "terhalang_air"
            if road == DRY and "jar" not in bag.tools:
                if not bag.goods.get("water"):
                    return "butuh_satu_water"
                bag.goods["water"] -= 1
        bag.place, bag.moved = act["to"], True
    return None


def foresee(obs: NaturalObservation, action: dict[str, Any]) -> Problem | None:
    """Langkah pertama yang pasti gagal, atau None. Untuk tindakan tunggal, langkahnya 0."""
    roads = {known.place_id: known.paths for known in obs.known_places or [] if known.paths}
    bag = _Bag(
        place=obs.place_id, goods=dict(obs.carrying), tools=[tool.kind for tool in obs.tools or []],
        limit=obs.carry_limit or 4, roads=roads | {obs.place_id: obs.neighbours},
    )
    steps = action["steps"] if action["kind"] == "set_plan" else [action]
    for index, step in enumerate(steps):
        if reason := _try(bag, obs, step):
            return Problem(index, step["kind"], reason)
    return None

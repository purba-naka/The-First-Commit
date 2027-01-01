from __future__ import annotations

from typing import Any

from ..rng import SplitMix64
from ..worlds.natural_types import CARRY_LIMIT, THINGS, NaturalObservation


def _reply(action: dict[str, Any]) -> dict[str, Any]:
    return {"action": action, "goal_changes": [], "memory_note": None}


def _feasible(obs: NaturalObservation, rng: SplitMix64) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = [
        {"kind": "no_op"},
        {"kind": "observe"},
        {"kind": "rest", "days": 1 + rng.next() % 3},
        {"kind": "move", "direction": 1 if rng.next() % 2 else -1, "steps": 1},
    ]
    if obs.carrying["water"]:
        options.append({"kind": "move", "direction": 1 if rng.next() % 2 else -1, "steps": 2})
    options += [{"kind": "drop", "item": item} for item in THINGS if obs.carrying[item] and obs.stock[item] < obs.capacity[item]]
    if sum(obs.carrying.values()) < CARRY_LIMIT:
        options += [{"kind": "take", "item": item} for item in THINGS if obs.stock[item]]
    if obs.carrying["fiber"]:
        options.append({"kind": "leave_mark", "text": f"contoh tanda {obs.agent_id} hari {obs.day}"})
    if obs.present:
        target = obs.present[rng.next() % len(obs.present)].id
        options.append({"kind": "say", "target_id": target, "text": f"contoh pesan {obs.agent_id} hari {obs.day}"})
    steps = [{"kind": "observe"}, {"kind": "move", "direction": 1, "steps": 1}, {"kind": "no_op"}]
    review = ["message_received"] if rng.next() % 2 else []
    options.append({"kind": "set_plan", "steps": steps[: 1 + rng.next() % 3], "review_on": review})
    return options


def _new_feasible(obs: NaturalObservation, rng: SplitMix64) -> list[dict[str, Any]]:
    """Seperti _feasible untuk dunia sejak natural-7. Tidak dipakai dunia lama, supaya undiannya tidak bergeser."""

    def some(items: Any) -> Any:
        items = list(items)
        return items[rng.next() % len(items)]

    useful, limit = obs.tools is not None, obs.carry_limit or CARRY_LIMIT
    room = limit - sum(obs.carrying.values()) - len(obs.tools or [])
    mine = [item for item, qty in obs.carrying.items() if qty]
    step = {"kind": "move", "to": some(obs.neighbours)} if obs.known_places is not None else {"kind": "move", "direction": some((1, -1)), "steps": some((1, 2))}
    options = [{"kind": "no_op"}, {"kind": "observe"}, {"kind": "rest", "days": some((1, 2, 3))}, step, dict(step)]
    if room > 0:
        options += [{"kind": "take", "item": item} for item, qty in obs.stock.items() if qty]
        options += [{"kind": "take", "item": tool.kind} for tool in obs.tools_here or []]
    options += [{"kind": "drop", "item": item} for item in mine if useful or obs.stock[item] < obs.capacity[item]]
    if useful and mine:
        options += [{"kind": "combine", "items": [some(mine), some(mine)]} for _ in range(2)]
    if obs.tools:
        options.append({"kind": "drop", "item": some(obs.tools).kind})
    if obs.carrying["fiber"]:
        options.append({"kind": "leave_mark", "text": f"contoh tanda {obs.agent_id} hari {obs.day}"})
    if obs.present:
        options.append({"kind": "say", "target_id": some(obs.present).id, "text": f"contoh pesan {obs.agent_id} hari {obs.day}"})
    steps = [step, {"kind": "observe"}, *([{"kind": "combine", "items": ["fiber", "fiber"]}] if useful else []), {"kind": "no_op"}]
    options.append({"kind": "set_plan", "steps": steps[: 1 + rng.next() % len(steps)], "review_on": some(([], ["message_received"]))})
    if obs.requests is not None and obs.present:
        friend = some(obs.present)
        if mine:
            options += [{"kind": "give", "target_id": friend.id, "item": some(mine)}] * 2
        if obs.tools:
            options.append({"kind": "give", "target_id": friend.id, "item": some(obs.tools).kind})
        options.append({"kind": "ask", "target_id": friend.id, "item": some(["fiber", "water", *(friend.carrying or {}), *(friend.tools or [])])})
        options += [{"kind": "give", "target_id": r.sender, "item": r.item} for r in obs.requests] * 2
        steps.insert(1, {"kind": "give", "target_id": friend.id, "item": "fiber"})
    if obs.site is not None:
        options += [{"kind": "build", "item": item} for item in mine] * 3
        steps.insert(0, {"kind": "build", "item": some(obs.site.needs)})
    if obs.plan:
        options += [{"kind": "continue_plan", "plan_id": obs.plan.plan_id}] * 2
    return options


def _file_changes(obs: NaturalObservation, rng: SplitMix64) -> list[dict[str, Any]]:
    """Semua perintah berkas, termasuk yang pasti ditolak, supaya dunia contoh melewati setiap jalur."""
    roll, own = rng.next() % 9, obs.desk.lines
    if obs.desk.whole is not None:
        every = [line.number for line in [*own, *(row for lines in obs.desk.whole.values() for row in lines)]]
        changes: list[dict[str, Any]] = [{"op": "merge", "lines": every[:2], "text": f"gabungan hari {obs.day}"}] if len(every) > 3 else []
        changes += [{"op": "remove", "lines": every[2:4]}] if len(every) > 4 else []
        return [*changes, *({"op": "remove", "file": name} for name in list(obs.desk.whole)[:1])]
    if own and (roll < 2 or obs.desk.used > 1000):
        row = own[rng.next() % len(own)].number
        return [{"op": "remove", "line": row}, {"op": "add", "file": "AKU.md", "text": f"ganti baris {row} hari {obs.day}"}]
    if own and roll == 2:
        return [{"op": "change", "line": own[0].number, "text": f"contoh baris diubah hari {obs.day}"}]
    if obs.desk.files and roll == 3:
        return [{"op": "open", "file": obs.desk.files[rng.next() % len(obs.desk.files)].name}]
    if roll == 4:
        return [{"op": "find", "text": "contoh catatan"}]
    if roll == 5:
        return [{"op": "remove", "line": 999_999}]
    name = ("AKU.md", "AKU.md", f"topik{rng.next() % 7}.md")[rng.next() % 3]
    return [{"op": "add", "file": name, "text": f"contoh baris {obs.agent_id} hari {obs.day} " + "x" * (rng.next() % 90)}]


def _box_changes(obs: NaturalObservation, rng: SplitMix64) -> list[dict[str, Any]]:
    """Seperti _file_changes, untuk AKU.md yang terbagi dalam kotak."""
    desk, roll = obs.desk, rng.next() % 12
    numbers, names = [line.number for line in desk.lines], [box.name for box in desk.boxes]
    add = {"op": "add", "box": names[rng.next() % len(names)], "text": f"contoh baris {obs.agent_id} hari {obs.day} " + "x" * (rng.next() % 150)}
    if roll == 0:
        shares = [("umum", 900, "tolak"), ("harian", 300, "lepas_tertua"), ("peta", 500, "tolak"), ("janji", 300, "tolak")]
        first = rng.next() % 3
        return [{"op": "allocate", "boxes": [{"name": n, "limit": limit, "when_full": full} for n, limit, full in shares[first:]]}, add]
    if roll == 1 and numbers:
        return [{"op": "move", "lines": numbers[:2], "box": names[-1]}, add]
    if roll == 2 and len(numbers) > 2:
        return [{"op": "merge", "lines": numbers[:2], "text": f"gabungan hari {obs.day}"}, {"op": "remove", "lines": numbers[2:3]}]
    if roll == 3 and numbers:
        return [{"op": "change", "line": numbers[-1], "text": f"contoh baris diubah hari {obs.day}"}, {"op": "remove", "line": numbers[0]}]
    if roll == 4:
        return [{"op": "find", "text": "contoh catatan"}, {"op": "add", "box": "tidak-ada", "text": "contoh"}]
    if roll == 5:
        return [{"op": "guide", "text": f"contoh panduan {obs.agent_id} hari {obs.day}"}, {"op": "remove", "line": 999_999}]
    if roll == 6:
        return [{"op": "open", "file": "KELOLA.md"}, {"op": "allocate", "boxes": [{"name": "umum", "limit": 2001}]}]
    return [add]


def invent(generator: str, obs: NaturalObservation, seed: int) -> dict[str, Any]:
    if generator == "diam":
        return _reply({"kind": "no_op"})
    rng = SplitMix64.from_seed(seed, f"contoh:{obs.agent_id}:{obs.day}")
    new = obs.known_places is not None or obs.tools is not None
    options = _new_feasible(obs, rng) if new else _feasible(obs, rng)
    answer = _reply(options[rng.next() % len(options)])
    if obs.desk is not None:
        answer["memory_note"] = {"op": "write", "text": f"contoh catatan {obs.agent_id} hari {obs.day}"}
        answer["file_changes"] = (_box_changes if obs.desk.boxes else _file_changes)(obs, rng)
        if obs.desk.single and obs.present and rng.next() % 3:
            target = obs.present[rng.next() % len(obs.present)].id if rng.next() % 5 else "a99"
            answer["message"] = {"to": target, "text": f"contoh ucapan {obs.agent_id} hari {obs.day}"}
    return answer

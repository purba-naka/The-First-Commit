"""Kotak di dalam AKU.md sejak natural-18, dan KELOLA.md sejak natural-19. Individu yang menentukan kotak, jatah, dan panduannya."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from .files import ChangeRefused, Habits, apply_change, file_events, find_notes, home_of, line_text, new_line, tidy_due, used, visible
from .worlds.natural_types import (
    BOX_CHANGE,
    FILE_CHANGES,
    FIRST_BOX,
    GUIDE_CHANGE,
    GUIDE_FILE,
    GUIDE_LIMIT,
    GUIDE_SHOWN_AT,
    LONG_LINE,
    ONE_FILE_LIMIT,
    ONE_FILE_LINES,
    OWN_FILE,
    QUERY_LIMIT,
    START_GUIDE,
    TIDY_CHANGES,
    AddBoxed,
    Allocate,
    Being,
    Box,
    BoxView,
    Desk,
    DeskView,
    FileLine,
    Lookup,
    MergeBoxed,
    MoveLines,
    Note,
    Opened,
    OwnFile,
    RemoveBoxed,
    SetGuide,
)

BOX_NAME = re.compile(r"[a-z0-9_-]{1,16}")
BOX_OPS = ("add", "change", "merge", "move", "remove", "find", "allocate")
GUIDE_OPS = (*BOX_OPS, "guide", "open")


def box_habits(whole_shown: bool, guided: bool) -> Habits:
    return Habits(True, LONG_LINE, TIDY_CHANGES if whole_shown else FILE_CHANGES, True, True, GUIDE_OPS if guided else BOX_OPS)


def boxed(desk: Desk, guided: bool) -> Desk:
    """Berkas dari natural-17 menjadi satu kotak. Kotak dan panduan yang sudah ada tidak disentuh."""
    change: dict[str, Any] = {}
    if desk.boxes is None:
        change = {"boxes": [Box(name=FIRST_BOX, limit=ONE_FILE_LIMIT)], "files": {FIRST_BOX: desk.files[OWN_FILE]} if OWN_FILE in desk.files else {}}
    if not guided:
        change |= {"guide": None, "guide_changed": None}
    elif desk.guide is None:
        change["guide"] = START_GUIDE
    return desk.model_copy(update=change)


def _box(desk: Desk, name: str) -> Box:
    for box in desk.boxes:
        if box.name == name.lower():
            return box
    raise ChangeRefused("kotak_tidak_ada")


def _dropped(desk: Desk, box: Box, length: int, rows: int, without: set[int]) -> list[int]:
    """Baris yang dilepas supaya tulisan ini muat. Hanya dari kotak ini, dan hanya bila pemiliknya memilih lepas_tertua.

    Kotak tolak yang isinya melebihi jatah barunya tetap boleh ditulis ulang selama tidak bertambah panjang."""
    every = [line for file in desk.files.values() for line in file.lines if line.number not in without]
    file = desk.files.get(box.name)
    mine = sorted((line for line in (file.lines if file else []) if line.number not in without), key=lambda line: (line.day, line.number))
    allowed = max(box.limit, used(file)) if box.when_full == "tolak" else box.limit
    total, size, count, gone = sum(len(line.text) for line in every), sum(len(line.text) for line in mine), len(every), []
    while True:
        tight = size + length > allowed
        if not tight and total + length <= ONE_FILE_LIMIT and count + rows <= ONE_FILE_LINES:
            return gone
        if box.when_full == "tolak" or not mine:
            raise ChangeRefused("kotak_penuh" if tight else "berkas_penuh")
        line = mine.pop(0)
        gone.append(line.number)
        total, size, count = total - len(line.text), size - len(line.text), count - 1


def _with_dropped(done: dict[str, Any], gone: list[int]) -> dict[str, Any]:
    return done | {"dropped": gone} if gone else done


def _plan_allocate(change: Allocate) -> dict[str, Any]:
    boxes = [box.model_copy(update={"name": box.name.lower()}) for box in change.boxes]
    names = [box.name for box in boxes]
    if len(set(names)) < len(names) or not all(BOX_NAME.fullmatch(name) for name in names):
        raise ChangeRefused("nama_kotak_tidak_sah")
    if any(box.limit < 1 for box in boxes) or sum(box.limit for box in boxes) > ONE_FILE_LIMIT:
        raise ChangeRefused("jatah_tidak_sah")
    return {"op": "allocate", "boxes": [box.model_dump(mode="json") for box in boxes]}


def _numbers(desk: Desk, wanted: list[int]) -> list[int]:
    numbers = list(dict.fromkeys(wanted))
    for number in numbers:
        home_of(desk, number, None)
    return numbers


def _plan(desk: Desk, raw: Any, day: int, way: Habits) -> dict[str, Any]:
    try:
        change = (GUIDE_CHANGE if "guide" in way.ops else BOX_CHANGE).validate_python(raw, strict=True)
    except ValidationError:
        raise ChangeRefused("bentuk_tidak_sah") from None
    if isinstance(change, Allocate):
        return _plan_allocate(change)
    if isinstance(change, SetGuide):
        return {"op": "guide", "text": line_text(change.text, GUIDE_LIMIT) if change.text.strip() else ""}
    if change.op == "open":
        return {"op": "open", "file": GUIDE_FILE}
    if change.op == "find":
        return {"op": "find", "text": line_text(change.text, QUERY_LIMIT)}
    if isinstance(change, RemoveBoxed):
        wanted = [*([] if change.line is None else [change.line]), *(change.lines or [])]
        if bool(wanted) == (change.note is not None):
            raise ChangeRefused("bentuk_tidak_sah")
        return {"op": "remove", "numbers": _numbers(desk, wanted)} if wanted else {"op": "remove", "note": change.note}
    if isinstance(change, AddBoxed):
        box, text = desk.boxes[0] if change.box is None else _box(desk, change.box), line_text(change.text, way.line_limit)
        gone = _dropped(desk, box, len(text), 1, set())
        return _with_dropped({"op": "add", "file": box.name, "line": {"number": desk.last_number + 1, "day": day, "text": text}}, gone)
    if isinstance(change, MoveLines):
        box = _box(desk, change.box)
        numbers = [n for n in _numbers(desk, change.lines) if home_of(desk, n, None) != box.name]
        if not numbers:
            raise ChangeRefused("sudah_di_kotak_itu")
        length = sum(len(line.text) for file in desk.files.values() for line in file.lines if line.number in numbers)
        return _with_dropped({"op": "move", "file": box.name, "numbers": numbers}, _dropped(desk, box, length, len(numbers), set(numbers)))
    if isinstance(change, MergeBoxed):
        numbers, text = _numbers(desk, change.lines), line_text(change.text, way.line_limit)
        if len(numbers) < 2:
            raise ChangeRefused("bentuk_tidak_sah")
        box = _box(desk, change.box or home_of(desk, numbers[0], None))
        line = {"number": desk.last_number + 1, "day": day, "text": text}
        return _with_dropped({"op": "merge", "file": box.name, "numbers": numbers, "line": line}, _dropped(desk, box, len(text), 1, set(numbers)))
    box, text = _box(desk, home_of(desk, change.line, change.box and change.box.lower())), line_text(change.text, way.line_limit)
    line = {"number": change.line, "day": day, "text": text}
    return _with_dropped({"op": "change", "file": box.name, "line": line}, _dropped(desk, box, len(text), 1, {change.line}))


def box_events(being: Being, raw: Any, day: int, way: Habits, decision_id: str) -> list[tuple[str, dict[str, Any]]]:
    return file_events(being, raw, day, way, decision_id, plan=_plan, apply=_apply)


def _rewrite(files: dict[str, list[FileLine]], desk: Desk, done: dict[str, Any]) -> set[str]:
    """Mengubah files di tempat, dan mengembalikan kotak yang isinya berubah."""
    op, target = done["op"], done.get("file")
    homes = {line.number: name for name, lines in files.items() for line in lines}
    numbers, gone = done.get("numbers", []), done.get("dropped", [])
    if {*numbers, *gone} - set(homes):
        raise ValueError("baris yang diubah tidak ada")
    touched = {homes[n] for n in (*numbers, *gone)} | ({target} if target else set())
    moved = [line for lines in files.values() for line in lines if line.number in numbers] if op == "move" else []
    if target:
        files.setdefault(target, [])
    if op == "merge":
        at = next((i for i, line in enumerate(files[target]) if line.number == numbers[0]), len(files[target]))
        files[target].insert(at, new_line(desk, done))
    if op == "change":
        at = next(i for i, line in enumerate(files[target]) if line.number == done["line"]["number"])
        files[target][at] = FileLine.model_validate(done["line"])
    for name in files:
        files[name] = [line for line in files[name] if line.number not in {*numbers, *gone}]
    if op == "add":
        files[target].append(new_line(desk, done))
    if op == "move":
        files[target] += moved
    return touched


def _apply(desk: Desk, kind: str, done: dict[str, Any], day: int) -> None:
    op = done["op"]
    if kind == "file_refused" or op == "find":
        apply_change(desk, kind, done, day)
        return
    if op == "open":
        desk.lookup = Lookup(kind="open", what=done["file"])
        return
    if op == "guide":
        desk.guide, desk.guide_changed = done["text"], day
        return
    files = {name: list(file.lines) for name, file in desk.files.items()}
    if op == "allocate":
        desk.boxes = [Box.model_validate(box) for box in done["boxes"]]
        names = {box.name for box in desk.boxes}
        first, lost = desk.boxes[0].name, [name for name in files if name not in names]
        touched = {first} if lost else set()
        files[first] = sorted([*files.get(first, []), *(line for name in lost for line in files.pop(name))], key=lambda line: line.number)
    else:
        touched = _rewrite(files, desk, done)
    every = [line for lines in files.values() for line in lines]
    if sum(len(line.text) for line in every) > ONE_FILE_LIMIT or len(every) > ONE_FILE_LINES:
        raise ValueError(f"{OWN_FILE} melewati batas")
    for name in touched & set(files):
        desk.files[name] = OwnFile(lines=files[name], changed=day)
    desk.files = {name: desk.files[name] for name in files if files[name]}
    if desk.tidied is None and desk.files:
        desk.tidied = day


def apply_box(being: Being, kind: str, payload: dict[str, Any], day: int) -> None:
    _apply(being.desk, kind, payload, day)


def _guide_shown(desk: Desk, due: bool) -> bool:
    tight = any(box.when_full == "tolak" and used(desk.files.get(box.name)) * 100 >= box.limit * GUIDE_SHOWN_AT for box in desk.boxes)
    full = sum(used(file) for file in desk.files.values()) * 100 >= ONE_FILE_LIMIT * GUIDE_SHOWN_AT
    return due or tight or full or bool(desk.refused) or bool(desk.lookup and desk.lookup.kind == "open")


def box_view(being: Being, older: list[Note], day: int) -> DeskView:
    desk = being.desk
    due, shown = tidy_due(desk, day), {box.name: visible(being, desk.files[box.name].lines) if box.name in desk.files else [] for box in desk.boxes}
    guided, looked = desk.guide is not None, desk.lookup
    return DeskView(
        used=sum(used(file) for file in desk.files.values()),
        lines=[line for lines in shown.values() for line in lines],
        files=[],
        opened=Opened(kind="find", what=looked.what, notes=find_notes(older, looked.what)) if looked and looked.kind == "find" else None,
        refused=desk.refused,
        notes_hidden=len(older),
        whole={} if due else None,
        single=True,
        boxes=[
            BoxView(name=box.name, limit=box.limit, when_full=box.when_full, used=used(desk.files.get(box.name)), numbers=[line.number for line in shown[box.name]])
            for box in desk.boxes
        ],
        guide=desk.guide if guided and _guide_shown(desk, due) else None,
        guide_used=len(desk.guide) if guided else None,
        guide_changed=desk.guide_changed,
    )

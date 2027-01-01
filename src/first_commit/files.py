"""Berkas pribadi individu sejak natural-12. Isinya hidup sebagai event, bukan berkas di disk."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, NamedTuple

from pydantic import ValidationError

from .sanitize import SECRET
from .worlds.natural_types import (
    FILE_CHANGE,
    FILE_CHANGES,
    FILE_LIMIT,
    FILE_LINES,
    FOUND_NOTES,
    LINE_LIMIT,
    LONG_LINE,
    ONE_CHANGE,
    ONE_FILE_LIMIT,
    ONE_FILE_LINES,
    OTHER_FILES,
    OWN_FILE,
    OWN_FILE_LIMIT,
    PREVIEW,
    QUERY_LIMIT,
    TIDY_CHANGE,
    TIDY_CHANGES,
    TIDY_EVERY,
    AddLine,
    AddOwn,
    Being,
    Desk,
    FileCard,
    FileLine,
    Lookup,
    MergeLines,
    Note,
    NoteVersion,
    Opened,
    OpenFile,
    OwnFile,
    Refusal,
    Remove,
    RemoveLine,
)

NAME = re.compile(r"[a-z0-9_-]{1,16}\.md")
FREE_NAME = re.compile(r"[a-z0-9_-]{1,24}\.md")
OPS = ("add", "change", "remove", "open", "find")
TIDY_OPS = (*OPS, "merge")


class ChangeRefused(ValueError):
    pass


class Habits(NamedTuple):
    """Yang berbeda antar versi aturan. forgets berarti boleh menggabungkan dan menghapus lebih dari satu baris."""

    free_names: bool = False
    line_limit: int = LINE_LIMIT
    changes: int = FILE_CHANGES
    forgets: bool = False
    single: bool = False
    ops: tuple[str, ...] = ()


def habits(journal: bool, tidies: bool, whole_shown: bool, single: bool = False) -> Habits:
    if tidies:
        return Habits(True, LONG_LINE, TIDY_CHANGES if whole_shown else FILE_CHANGES, True, single)
    return Habits(free_names=not journal)


def limit_of(desk: Desk, name: str) -> tuple[int, int]:
    """Batas karakter dan batas baris."""
    if desk.single:
        return ONE_FILE_LIMIT, ONE_FILE_LINES
    return OWN_FILE_LIMIT if name == OWN_FILE else FILE_LIMIT, FILE_LINES


def one_file(desk: Desk | None, day: int) -> Desk:
    """Semua berkas lama disatukan ke AKU.md menurut urutan ditulis. Bila tidak muat, yang tertua dilepas."""
    old = desk or Desk()
    lines = sorted((line for file in old.files.values() for line in file.lines), key=lambda line: (line.day, line.number))
    while len(lines) > ONE_FILE_LINES or sum(len(line.text) for line in lines) > ONE_FILE_LIMIT:
        lines.pop(0)
    files = {OWN_FILE: OwnFile(lines=lines, changed=max(line.day for line in lines))} if lines else {}
    return Desk(files=files, last_number=old.last_number, tidied=(old.tidied or day) if lines else None, single=True)


def used(file: OwnFile | None) -> int:
    return sum(len(line.text) for line in file.lines) if file else 0


def line_id(agent_id: str, line: FileLine) -> str:
    return f"{agent_id}-b{line.number:04d}@{line.day}"


def own_lines(being: Being) -> list[FileLine]:
    return [line for file in being.desk.files.values() for line in file.lines] if being.desk else []


def _name(raw: str, free: bool) -> str:
    """Sejak natural-13 huruf besar diterima dan disamakan menjadi huruf kecil."""
    if raw.lower() == OWN_FILE.lower():
        return OWN_FILE
    raw = raw.lower() if free and raw.isascii() else raw
    if not (FREE_NAME if free else NAME).fullmatch(raw):
        raise ChangeRefused("nama_berkas_tidak_sah")
    return raw


def line_text(raw: str, limit: int) -> str:
    if not raw.strip() or not raw.isprintable() or SECRET.search(raw):
        raise ChangeRefused("teks_tidak_sah")
    if len(raw) > limit:
        raise ChangeRefused("teks_terlalu_panjang")
    return raw


def home_of(desk: Desk, number: int, name: str | None) -> str:
    for home, file in desk.files.items():
        if any(line.number == number for line in file.lines) and name in (None, home):
            return home
    raise ChangeRefused("baris_tidak_ada")


def _fits(desk: Desk, name: str, text: str, without: int | None = None) -> None:
    file = desk.files.get(name)
    old = sum(len(line.text) for line in file.lines if line.number == without) if file else 0
    most, rows = limit_of(desk, name)
    if used(file) - old + len(text) > most or (file and without is None and len(file.lines) >= rows):
        raise ChangeRefused("berkas_penuh")


def _plan(desk: Desk, raw: Any, day: int, way: Habits) -> dict[str, Any]:
    try:
        change = (ONE_CHANGE if way.single else TIDY_CHANGE if way.forgets else FILE_CHANGE).validate_python(raw, strict=True)
    except ValidationError:
        raise ChangeRefused("bentuk_tidak_sah") from None
    free = way.free_names
    if way.single and getattr(change, "file", None) is not None:
        change.file = None
    if isinstance(change, AddLine | AddOwn):
        name, text = OWN_FILE if way.single else _name(change.file, free), line_text(change.text, way.line_limit)
        if name != OWN_FILE and name not in desk.files and sum(n != OWN_FILE for n in desk.files) >= OTHER_FILES:
            raise ChangeRefused("terlalu_banyak_berkas")
        _fits(desk, name, text)
        return {"op": "add", "file": name, "line": {"number": desk.last_number + 1, "day": day, "text": text}}
    if isinstance(change, OpenFile):
        name = _name(change.file, free)
        if name not in desk.files:
            raise ChangeRefused("berkas_tidak_ada")
        return {"op": "open", "file": name}
    if change.op == "find":
        return {"op": "find", "text": line_text(change.text, QUERY_LIMIT)}
    if isinstance(change, Remove):
        return _plan_remove(desk, change, free)
    if isinstance(change, MergeLines):
        return _plan_merge(desk, change, day, way)
    name = home_of(desk, change.line, change.file and _name(change.file, free))
    if isinstance(change, RemoveLine):
        return {"op": "remove", "file": name, "number": change.line}
    text = line_text(change.text, way.line_limit)
    _fits(desk, name, text, without=change.line)
    return {"op": "change", "file": name, "line": {"number": change.line, "day": day, "text": text}}


def _plan_remove(desk: Desk, change: Remove, free: bool) -> dict[str, Any]:
    numbers = [*([] if change.line is None else [change.line]), *(change.lines or [])]
    if change.note is not None:
        if numbers or change.file is not None:
            raise ChangeRefused("bentuk_tidak_sah")
        return {"op": "remove", "note": change.note}
    name = None if change.file is None else _name(change.file, free)
    if numbers:
        for number in numbers:
            home_of(desk, number, name)
        return {"op": "remove", "numbers": list(dict.fromkeys(numbers))}
    if name is None:
        raise ChangeRefused("bentuk_tidak_sah")
    if name not in desk.files:
        raise ChangeRefused("berkas_tidak_ada")
    return {"op": "remove", "file": name, "numbers": [line.number for line in desk.files[name].lines]}


def _plan_merge(desk: Desk, change: MergeLines, day: int, way: Habits) -> dict[str, Any]:
    numbers = list(dict.fromkeys(change.lines))
    if len(numbers) < 2:
        raise ChangeRefused("bentuk_tidak_sah")
    homes, text = [home_of(desk, number, None) for number in numbers], line_text(change.text, way.line_limit)
    kept = sum(len(line.text) for line in desk.files[homes[0]].lines if line.number not in numbers)
    if kept + len(text) > limit_of(desk, homes[0])[0]:
        raise ChangeRefused("berkas_penuh")
    return {"op": "merge", "file": homes[0], "numbers": numbers, "line": {"number": desk.last_number + 1, "day": day, "text": text}}


def _forget_note(being: Being, name: str, gone: set[str], day: int, decision_id: str) -> dict[str, Any]:
    note = being.notes.get(name)
    if note is None or note.now.text is None or name in gone:
        raise ChangeRefused("catatan_tidak_ada")
    gone.add(name)
    version = NoteVersion(revision=note.now.revision + 1, text=None, day=day, origin_decision_id=decision_id)
    return {"agent_id": being.agent_id, "note_id": name, "op": "retract", "version": version.model_dump(mode="json")}


def file_events(
    being: Being, raw: Any, day: int, way: Habits, decision_id: str, plan: Callable[..., dict[str, Any]] = _plan, apply: Callable[..., None] | None = None
) -> list[tuple[str, dict[str, Any]]]:
    """Menilai perubahan satu per satu pada salinan, jadi menghapus lalu menambah di berkas penuh bisa berhasil."""
    wanted = [] if raw is None else raw if isinstance(raw, list) else [raw]
    desk, events, gone = (being.desk or Desk()).model_copy(deep=True), [], set()
    desk.lookup, desk.refused, over = None, [], len(wanted) > way.changes
    known = way.ops or (TIDY_OPS if way.forgets else OPS)
    for change in wanted[: way.changes]:
        try:
            done = plan(desk, change, day, way)
            if done["op"] in ("open", "find") and desk.lookup:
                raise ChangeRefused("hanya_satu_open_atau_find")
            if "note" in done:
                events.append(("note_changed", _forget_note(being, done["note"], gone, day, decision_id)))
                continue
        except ChangeRefused as refused:
            op = change.get("op") if isinstance(change, dict) else None
            done = {"op": op if op in known else "tidak_terbaca", "reason": str(refused)}
        kind = "file_refused" if "reason" in done else "file_changed"
        events.append((kind, {"agent_id": being.agent_id, **done}))
        (apply or apply_change)(desk, kind, done, day)
    if over:
        events.append(("file_refused", {"agent_id": being.agent_id, "op": "tidak_terbaca", "reason": "terlalu_banyak_perubahan"}))
    return events


def new_line(desk: Desk, done: dict[str, Any]) -> FileLine:
    line = FileLine.model_validate(done["line"])
    if line.number != desk.last_number + 1:
        raise ValueError(f"nomor baris {line.number} tidak berurutan")
    desk.last_number = line.number
    return line


def apply_change(desk: Desk, kind: str, done: dict[str, Any], day: int) -> None:
    op = done["op"]
    if kind == "file_refused":
        desk.refused = [*desk.refused, Refusal(day=day, op=op, reason=done["reason"])]
        return
    if op in ("open", "find"):
        desk.lookup = Lookup(kind=op, what=done["file"] if op == "open" else done["text"])
        if op == "open":
            desk.files[done["file"]].opened = day
        return
    files = {name: list(file.lines) for name, file in desk.files.items()}
    touched = {done["file"]} if "file" in done else set()
    if op == "add":
        files.setdefault(done["file"], []).append(new_line(desk, done))
    elif op == "change":
        lines = files[done["file"]]
        at = next(index for index, line in enumerate(lines) if line.number == done["line"]["number"])
        lines[at] = FileLine.model_validate(done["line"])
    else:
        numbers = set(done["numbers"]) if "numbers" in done else {done["number"]}
        if op == "merge":
            at = next(index for index, line in enumerate(files[done["file"]]) if line.number == done["numbers"][0])
            files[done["file"]].insert(at, new_line(desk, done))
        if numbers - {line.number for lines in files.values() for line in lines}:
            raise ValueError("baris yang dihapus tidak ada")
        touched |= {name for name, lines in files.items() if any(line.number in numbers for line in lines)}
        files = {name: [line for line in lines if line.number not in numbers] for name, lines in files.items()}
    for name in touched:
        most, rows = limit_of(desk, name)
        if sum(len(line.text) for line in files[name]) > most or len(files[name]) > rows:
            raise ValueError(f"{name} melewati batas")
        before = desk.files.get(name)
        desk.files[name] = OwnFile(lines=files[name], changed=day, opened=before and before.opened)
    desk.files = {name: file for name, file in desk.files.items() if file.lines}
    if desk.tidied is None:
        desk.tidied = day


def apply_file(being: Being, kind: str, payload: dict[str, Any], day: int) -> None:
    desk = being.desk or Desk()
    apply_change(desk, kind, payload, day)
    being.desk = desk


def clear_answered(being: Being) -> None:
    if being.desk:
        being.desk.lookup, being.desk.refused = None, []


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if len(word) > 1}


def find_notes(notes: list[Note], query: str) -> list[Note]:
    """Kata yang sama persis. Yang paling banyak cocok lebih dulu, lalu yang terbaru."""
    words = _words(query)
    scored = [(len(words & _words(note.now.text)), note) for note in notes]
    found = sorted((s for s in scored if s[0]), key=lambda s: (-s[0], -s[1].now.day, s[1].note_id))
    return [note for _, note in found[:FOUND_NOTES]]


def tidy_due(desk: Desk | None, day: int) -> bool:
    return bool(desk and desk.files) and day - desk.tidied >= TIDY_EVERY


def tidied(being: Being, day: int) -> None:
    being.desk.tidied = day
    for file in being.desk.files.values():
        file.opened = day


def cards(being: Being, preview: bool) -> list[FileCard]:
    found = []
    for name, file in sorted(being.desk.files.items() if being.desk else ()):
        if name == OWN_FILE:
            continue
        shown = visible(being, file.lines) if preview else []
        last = shown[-1].model_copy(update={"text": shown[-1].text[:PREVIEW]}) if shown else None
        found.append(FileCard(name=name, used=used(file), changed=file.changed, opened=file.opened if preview else None, last=last))
    return found


def opened(being: Being, older: list[Note]) -> Opened | None:
    desk = being.desk
    if desk is None or desk.lookup is None:
        return None
    kind, what = desk.lookup.kind, desk.lookup.what
    if kind == "find":
        return Opened(kind=kind, what=what, notes=find_notes(older, what))
    file = desk.files.get(what)
    return Opened(kind=kind, what=what, lines=visible(being, file.lines) if file else [])


def visible(being: Being, lines: list[FileLine]) -> list[FileLine]:
    return [line for line in lines if line_id(being.agent_id, line) not in being.withheld]


def as_markdown(name: str, file: OwnFile) -> str:
    return "\n".join([f"# {name}", "", *(f"- {line.text} (baris {line.number}, hari {line.day})" for line in file.lines), ""])

"""Berkas pribadi individu sejak natural-12. Isinya hidup sebagai event, bukan berkas di disk."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from .sanitize import SECRET
from .worlds.natural_types import (
    FILE_CHANGE,
    FILE_CHANGES,
    FILE_LIMIT,
    FILE_LINES,
    FOUND_NOTES,
    LINE_LIMIT,
    OTHER_FILES,
    OWN_FILE,
    OWN_FILE_LIMIT,
    QUERY_LIMIT,
    AddLine,
    Being,
    Desk,
    FileCard,
    FileLine,
    Lookup,
    Note,
    Opened,
    OpenFile,
    OwnFile,
    Refusal,
    RemoveLine,
)

NAME = re.compile(r"[a-z0-9_-]{1,16}\.md")
FREE_NAME = re.compile(r"[a-z0-9_-]{1,24}\.md")
OPS = ("add", "change", "remove", "open", "find")


class ChangeRefused(ValueError):
    pass


def limit_of(name: str) -> int:
    return OWN_FILE_LIMIT if name == OWN_FILE else FILE_LIMIT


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


def _text(raw: str, limit: int) -> str:
    if not raw.strip() or not raw.isprintable() or SECRET.search(raw):
        raise ChangeRefused("teks_tidak_sah")
    if len(raw) > limit:
        raise ChangeRefused("teks_terlalu_panjang")
    return raw


def _home(desk: Desk, number: int, name: str | None) -> str:
    for home, file in desk.files.items():
        if any(line.number == number for line in file.lines) and name in (None, home):
            return home
    raise ChangeRefused("baris_tidak_ada")


def _fits(desk: Desk, name: str, text: str, without: int | None = None) -> None:
    file = desk.files.get(name)
    old = sum(len(line.text) for line in file.lines if line.number == without) if file else 0
    if used(file) - old + len(text) > limit_of(name) or (file and without is None and len(file.lines) >= FILE_LINES):
        raise ChangeRefused("berkas_penuh")


def _plan(desk: Desk, raw: Any, day: int, free: bool) -> dict[str, Any]:
    try:
        change = FILE_CHANGE.validate_python(raw, strict=True)
    except ValidationError:
        raise ChangeRefused("bentuk_tidak_sah") from None
    if isinstance(change, AddLine):
        name, text = _name(change.file, free), _text(change.text, LINE_LIMIT)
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
        return {"op": "find", "text": _text(change.text, QUERY_LIMIT)}
    name = _home(desk, change.line, change.file and _name(change.file, free))
    if isinstance(change, RemoveLine):
        return {"op": "remove", "file": name, "number": change.line}
    text = _text(change.text, LINE_LIMIT)
    _fits(desk, name, text, without=change.line)
    return {"op": "change", "file": name, "line": {"number": change.line, "day": day, "text": text}}


def file_events(being: Being, raw: Any, day: int, free_names: bool = False) -> list[tuple[str, dict[str, Any]]]:
    """Menilai perubahan satu per satu pada salinan, jadi menghapus lalu menambah di berkas penuh bisa berhasil."""
    wanted = [] if raw is None else raw if isinstance(raw, list) else [raw]
    desk, events = (being.desk or Desk()).model_copy(deep=True), []
    desk.lookup, desk.refused, over = None, [], len(wanted) > FILE_CHANGES
    for change in wanted[:FILE_CHANGES]:
        try:
            done = _plan(desk, change, day, free_names)
            if done["op"] in ("open", "find") and desk.lookup:
                raise ChangeRefused("hanya_satu_open_atau_find")
        except ChangeRefused as refused:
            op = change.get("op") if isinstance(change, dict) else None
            done = {"op": op if op in OPS else "tidak_terbaca", "reason": str(refused)}
        kind = "file_refused" if "reason" in done else "file_changed"
        events.append((kind, {"agent_id": being.agent_id, **done}))
        _apply(desk, kind, done, day)
    if over:
        events.append(("file_refused", {"agent_id": being.agent_id, "op": "tidak_terbaca", "reason": "terlalu_banyak_perubahan"}))
    return events


def _apply(desk: Desk, kind: str, done: dict[str, Any], day: int) -> None:
    op = done["op"]
    if kind == "file_refused":
        desk.refused = [*desk.refused, Refusal(day=day, op=op, reason=done["reason"])]
        return
    if op in ("open", "find"):
        desk.lookup = Lookup(kind=op, what=done["file"] if op == "open" else done["text"])
        return
    name, file = done["file"], desk.files.get(done["file"])
    lines = list(file.lines) if file else []
    if op == "add":
        line = FileLine.model_validate(done["line"])
        if line.number != desk.last_number + 1:
            raise ValueError(f"nomor baris {line.number} tidak berurutan")
        desk.last_number = line.number
        lines.append(line)
    else:
        number = done["number"] if op == "remove" else done["line"]["number"]
        at = next(index for index, line in enumerate(lines) if line.number == number)
        lines[at : at + 1] = [] if op == "remove" else [FileLine.model_validate(done["line"])]
    if sum(len(line.text) for line in lines) > limit_of(name) or len(lines) > FILE_LINES:
        raise ValueError(f"{name} melewati batas")
    files = {**desk.files, name: OwnFile(lines=lines, changed=day)}
    desk.files = {n: f for n, f in files.items() if f.lines}


def apply_file(being: Being, kind: str, payload: dict[str, Any], day: int) -> None:
    desk = being.desk or Desk()
    _apply(desk, kind, payload, day)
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


def cards(desk: Desk) -> list[FileCard]:
    return [FileCard(name=n, used=used(f), changed=f.changed) for n, f in sorted(desk.files.items()) if n != OWN_FILE]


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

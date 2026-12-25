from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .assembly import render_laws
from .clock import Clock
from .migrate import SchemaMismatch, current_manifest, current_state, migrate, rebuild_state
from .models import SCHEMA_VERSION, Event, Outcome, RunManifest, Skill, Strict, WorldState
from .reducer import check_sequence, reduce
from .report import ITEM_TEXT
from .runs import open_laboratory
from .sanitize import digest, refuse_secrets, sanitize_event, sanitize_manifest, sanitize_state, state_text
from .story import narrate, render_story

ARCHIVE_VERSION = 1
ERA_DAYS = 10
MARKER = "CHRONICLE.md"
ALLOWED = re.compile(
    r"CHRONICLE\.md|\.gitattributes|"
    r"[a-z0-9_]+-s\d+-[0-9a-f]{8}/"
    r"(manifest\.json|laws\.md|story\.md|snapshots/d\d{4}\.json|events/d\d{4}\.jsonl|technology/[a-z0-9_]{3,40}@\d+\.json)"
)
IDENTITY = (
    "-c", "user.name=The First Commit", "-c", "user.email=chronicle@localhost", "-c", "commit.gpgsign=false",
    "-c", "core.autocrlf=false", "-c", "core.hooksPath=.git/no-hooks",
)
ABOUT = """# Catatan sejarah The First Commit

Repo ini ditulis oleh program. Setiap folder adalah satu dunia. Isinya sudah disaring: tanpa kunci, tagihan nyata,
respons mentah provider atau catatan privat warga. Periksa dengan `first-commit chronicle verify`.
"""


class ArchiveConflict(ValueError):
    pass


class ArchiveMismatch(ValueError):
    pass


class Era(Strict):
    day: int
    log_seq: int
    reason: str
    events: int
    events_sha256: str
    snapshot_sha256: str


class ChronicleHead(Strict):
    archive_version: int = ARCHIVE_VERSION
    world_id: str
    parent_id: str | None
    fork_event_id: str | None
    schema_version: int
    rules_version: str
    prompt_version: str
    seed: int
    model: str
    manifest: RunManifest
    opening_day: int
    opening_sha256: str
    closed: dict[str, Outcome] = {}
    eras: list[Era] = []


@dataclass(frozen=True)
class Archive:
    head: ChronicleHead
    opening: WorldState
    events: list[Event]
    latest: WorldState

    @property
    def manifest(self) -> RunManifest:
        return self.head.manifest

    def at(self, day: int) -> WorldState:
        if not self.opening.day <= day <= self.latest.day:
            raise LookupError(f"arsip {self.head.world_id} mencakup hari {self.opening.day} sampai {self.latest.day}")
        return reduce(self.opening, [e for e in self.events if e.day <= day])


def _git(root: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run(["git", *IDENTITY, *args], cwd=root, env=env, capture_output=True, encoding="utf-8")
    if done.returncode:
        raise ArchiveConflict(f"git {args[0]} gagal: {done.stderr.strip()}")
    return done.stdout


def _write(root: Path, name: str, text: str) -> str:
    if not ALLOWED.fullmatch(name):
        raise ArchiveConflict(f"{name} tidak ada di daftar berkas yang boleh ditulis")
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(refuse_secrets(name, text), encoding="utf-8", newline="\n")
    return name


def _commit(root: Path, names: list[str], message: str) -> bool:
    _git(root, "add", "--", *names)
    staged = [name for name in _git(root, "diff", "--cached", "--name-only", "-z").split("\0") if name]
    if foreign := [name for name in staged if name not in names]:
        raise ArchiveConflict(f"berkas asing di antrean commit: {', '.join(foreign)}")
    if staged:
        _git(root, "commit", "-q", "-m", message)
    return bool(staged)


def open_chronicle(root: Path) -> None:
    if (root / MARKER).is_file() and (root / ".git").exists():
        return
    if root.exists() and any(root.iterdir()):
        raise ArchiveConflict(f"{root} bukan repo sejarah, pilih folder kosong")
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q", "-b", "main")
    names = [_write(root, MARKER, ABOUT), _write(root, ".gitattributes", "* -text\n")]
    _commit(root, names, "Buka catatan sejarah")


def _milestone(event: Event) -> str | None:
    p = event.payload
    if event.kind == "supply_changed":
        return f"produksi {ITEM_TEXT[p['item']]} {p['previous']} menjadi {p['per_producer']}"
    if event.kind == "group_founded":
        return f"{p['name']} berdiri"
    if event.kind == "law_enacted":
        return f"hukum versi {p['law_version']} berlaku"
    if event.kind == "skill_disabled":
        return f"{p['skill']} dinonaktifkan"
    return None


def _era_reasons(events: list[Event], after_day: int, last_day: int) -> dict[int, str]:
    reasons: dict[int, list[str]] = {day: [] for day in range(after_day + 1, last_day + 1) if day % ERA_DAYS == 0}
    if last_day > after_day:
        reasons.setdefault(last_day, [])
    for event in events:
        text = _milestone(event)
        if text and after_day < event.day <= last_day:
            reasons.setdefault(event.day, []).append(text)
    return {day: ", ".join(texts) or "catatan berkala" for day, texts in sorted(reasons.items())}


def _events_text(events: list[Event]) -> str:
    return "".join(e.model_dump_json() + "\n" for e in events)


def _head_text(head: ChronicleHead) -> str:
    body = head.model_dump(mode="json")
    seal = digest(json.dumps(body, sort_keys=True))
    return json.dumps({**body, "checksum": seal}, ensure_ascii=False, indent=2) + "\n"


def _technology(opening: WorldState, events: list[Event]) -> dict[str, Skill]:
    known = {key: held.skill for owned in opening.licenses.values() for key, held in owned.items()}
    for e in events:
        if e.kind == "skill_licensed":
            skill = Skill.model_validate(e.payload["skill"])
            known[skill.key] = skill
    return known


def write_chronicle(run: Path, root: Path, clock: Clock, log: Callable[[str], None] = print) -> ChronicleHead:
    store = open_laboratory(run, clock, "chronicle")
    try:
        manifest = sanitize_manifest(current_manifest(store.manifest()))
        live = manifest.config.mode == "live"
        opening = sanitize_state(current_state(store.opening()), live)
        last_day = store.checkpoint().day
        events = [sanitize_event(e, live) for e in store.events() if e.day <= last_day]
        closed = store.closed_decisions()
        recorded = sanitize_state(rebuild_state(store), live)
    finally:
        store.close()
    if not events:
        raise LookupError(f"{run.name} belum punya hari yang selesai untuk dicatat")
    if reduce(opening, events) != recorded:
        raise ArchiveMismatch(f"rekaman {run.name} tidak menghasilkan keadaan akhirnya setelah disaring")

    open_chronicle(root)
    world, config = manifest.world_id, manifest.config
    if (root / world / "manifest.json").is_file():
        head = read_archive(root, world).head
        if head.manifest.content_sha256 != manifest.content_sha256:
            raise ArchiveConflict(f"{world} sudah tercatat dengan aturan berbeda")
    else:
        head = ChronicleHead(
            world_id=world,
            parent_id=manifest.parent_id,
            fork_event_id=manifest.fork.fork_event_id if manifest.fork else None,
            schema_version=SCHEMA_VERSION,
            rules_version=manifest.rules_version,
            prompt_version=manifest.prompt_version,
            seed=config.seed,
            model=config.model_id or f"aturan:{config.fixture_policy or config.policy}",
            manifest=manifest,
            opening_day=opening.day,
            opening_sha256=digest(state_text(opening)),
        )
    before = opening.log_seq
    for era in head.eras:
        if digest(_events_text([e for e in events if before < e.seq <= era.log_seq])) != era.events_sha256:
            raise ArchiveConflict(f"{world} sudah tercatat dengan rekaman berbeda pada hari {era.day}")
        before = era.log_seq

    state = reduce(opening, [e for e in events if e.seq <= before])
    for day, reason in _era_reasons(events, head.eras[-1].day if head.eras else opening.day, last_day).items():
        part = [e for e in events if e.seq > state.log_seq and e.day <= day]
        told = [e for e in events if e.day <= day]
        state = reduce(state, part)
        files = {f"events/d{day:04d}.jsonl": _events_text(part), f"snapshots/d{day:04d}.json": state_text(state)}
        if not head.eras:
            files[f"snapshots/d{opening.day:04d}.json"] = state_text(opening)
        era = Era(
            day=day,
            log_seq=state.log_seq,
            reason=reason,
            events=len(part),
            events_sha256=digest(files[f"events/d{day:04d}.jsonl"]),
            snapshot_sha256=digest(files[f"snapshots/d{day:04d}.json"]),
        )
        head = head.model_copy(update={"eras": [*head.eras, era], "closed": closed})
        files["story.md"] = render_story(manifest, narrate(manifest, told, opening))
        if config.senate:
            files["laws.md"] = f"# Hukum · {world}\n\n{render_laws(manifest, told, opening)}\n"
        for key, skill in _technology(opening, told).items():
            files[f"technology/{key}.json"] = skill.model_dump_json(indent=2) + "\n"
        files["manifest.json"] = _head_text(head)
        names = [_write(root, f"{world}/{name}", text) for name, text in files.items()]
        _commit(root, names, f"{world} hari {day}: {reason}")
        log(f"hari {day}: {reason}")
    return head


def _load(path: Path, world: str) -> str:
    if not path.is_file():
        raise ArchiveMismatch(f"arsip {world} tidak cocok, berkas {path.name} hilang")
    return path.read_bytes().decode("utf-8")


def _snapshot(folder: Path, world: str, day: int, seal: str) -> WorldState:
    text = _load(folder / "snapshots" / f"d{day:04d}.json", world)
    if digest(text) != seal:
        raise ArchiveMismatch(f"arsip {world} tidak cocok, checksum snapshot hari {day} berbeda")
    return WorldState.model_validate_json(json.dumps(migrate("state", json.loads(text))))


def _read_head(folder: Path) -> ChronicleHead:
    world = folder.name
    body: dict[str, Any] = json.loads(_load(folder / "manifest.json", world))
    if body.pop("checksum", None) != digest(json.dumps(body, sort_keys=True)):
        raise ArchiveMismatch(f"arsip {world} tidak cocok, checksum manifest berbeda")
    if body["archive_version"] != ARCHIVE_VERSION:
        raise SchemaMismatch(f"arsip {world} memakai format {body['archive_version']}, program mengenal {ARCHIVE_VERSION}")
    body["manifest"] = migrate("manifest", body["manifest"])
    head = ChronicleHead.model_validate_json(json.dumps(body))
    if head.world_id != world or head.manifest.world_id != world:
        raise ArchiveMismatch(f"arsip {world} tidak cocok, manifest milik {head.world_id}")
    return head


def read_archive(root: Path, world: str) -> Archive:
    folder = root / world
    head = _read_head(folder)
    opening = state = _snapshot(folder, world, head.opening_day, head.opening_sha256)
    events: list[Event] = []
    for era in head.eras:
        text = _load(folder / "events" / f"d{era.day:04d}.jsonl", world)
        part = [Event.model_validate_json(line) for line in text.split("\n") if line]
        check_sequence(part, state.log_seq, era.log_seq)
        if digest(text) != era.events_sha256:
            raise ArchiveMismatch(f"arsip {world} tidak cocok, checksum event sampai hari {era.day} berbeda")
        state = reduce(state, part)
        if state != _snapshot(folder, world, era.day, era.snapshot_sha256):
            raise ArchiveMismatch(f"arsip {world} tidak cocok, hasil putar ulang hari {era.day} berbeda dari snapshot")
        events += part
    return Archive(head, opening, events, state)


def check_link(root: Path, archive: Archive) -> str:
    fork = archive.manifest.fork
    if fork is None:
        return "dunia asal"
    parent_id = archive.manifest.parent_id
    if not (root / parent_id).is_dir():
        return f"induk {parent_id} tidak ada di arsip ini"
    parent = read_archive(root, parent_id)
    if parent.latest.day < fork.fork_day:
        return f"arsip induk {parent_id} belum sampai hari {fork.fork_day}"
    state = parent.at(fork.fork_day)
    last = next((e.event_id for e in reversed(parent.events) if e.seq == state.log_seq), None)
    if last is None and parent.manifest.fork:
        last = parent.manifest.fork.fork_event_id
    if (last, state.log_seq, digest(state_text(state))) != (
        fork.fork_event_id,
        fork.fork_seq,
        fork.parent_state_sha256,
    ):
        raise ArchiveMismatch(f"arsip {archive.head.world_id} tidak cocok dengan induknya di {fork.fork_event_id}")
    return f"tertaut ke {parent_id} pada {fork.fork_event_id or 'hari 0'}"


def worlds(root: Path) -> list[str]:
    return sorted(path.parent.name for path in root.glob("*/manifest.json"))

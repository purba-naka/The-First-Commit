from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .chronos import Engine
from .models import RunManifest
from .providers.replay import JournalProvider, ReplayPortraits, ReplayProvider
from .reducer import check_sequence
from .store import RunStore
from .worlds import NATURAL, UnsupportedWorld, check_rules
from .worlds.natural import MixedRecording
from .worlds.natural_types import NaturalManifest


class ReplayMismatch(Exception):
    pass


@dataclass(frozen=True)
class ReplayResult:
    from_day: int
    to_day: int
    events: int
    score: int | None


def _minds(source: RunStore, manifest: RunManifest | NaturalManifest) -> dict[str, Any]:
    if manifest.world_kind == NATURAL:
        return {"provider": JournalProvider(source)}
    return {
        "provider": ReplayProvider(source),
        "portraits": ReplayPortraits(source),
        "civics": ReplayPortraits(source),
        "voices": ReplayPortraits(source),
    }


def replay(source: RunStore, from_day: int = 0) -> ReplayResult:
    manifest = source.manifest()
    try:
        check_rules(manifest)
    except UnsupportedWorld as error:
        raise ReplayMismatch(str(error)) from None
    natural = manifest.world_kind == NATURAL
    first = manifest.fork.fork_day if not natural and manifest.fork else manifest.origin.day if natural and manifest.origin else 0
    start = source.checkpoint(max(from_day, first))
    recorded = source.events(after=start.log_seq)
    check_sequence(recorded, start.log_seq)

    scratch = RunStore(":memory:")
    try:
        scratch.initialize(manifest, start, source.closed_in_parent())
        for day, letter in source.inbox():
            if day > start.day:
                scratch.deliver(letter, day)
        try:
            engine = Engine(scratch, state=start, **_minds(source, manifest))
        except MixedRecording as error:
            raise ReplayMismatch(str(error)) from None
        position = start.log_seq
        last = recorded[-1].seq if recorded else position
        while engine.state.log_seq < last:
            if engine.next_event() is None:
                raise ReplayMismatch(f"dunia berhenti sebelum event urutan {last}")
            for event in scratch.events(after=position):
                original = recorded[event.seq - start.log_seq - 1] if event.seq <= last else None
                if original != event:
                    raise ReplayMismatch(f"{event.event_id} berbeda dari rekaman")
                position = event.seq
        if engine.state != engine.rules.reduce(start, recorded):
            raise ReplayMismatch("state akhir berbeda dari rekaman")
        return ReplayResult(start.day, engine.state.day, len(recorded), None if natural else engine.state.score)
    finally:
        scratch.close()

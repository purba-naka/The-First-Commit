from __future__ import annotations

from dataclasses import dataclass

from .chronos import Engine
from .models import RULES_VERSION
from .providers.replay import ReplayPortraits, ReplayProvider
from .reducer import check_sequence, reduce
from .store import RunStore


class ReplayMismatch(Exception):
    pass


@dataclass(frozen=True)
class ReplayResult:
    from_day: int
    to_day: int
    events: int
    score: int


def replay(source: RunStore, from_day: int = 0) -> ReplayResult:
    manifest = source.manifest()
    if manifest.rules_version != RULES_VERSION:
        raise ReplayMismatch(f"rekaman memakai aturan {manifest.rules_version}, engine memakai {RULES_VERSION}")
    first = manifest.fork.fork_day if manifest.fork else 0
    start = source.checkpoint(max(from_day, first))
    recorded = source.events(after=start.log_seq)
    check_sequence(recorded, start.log_seq)

    scratch = RunStore(":memory:")
    try:
        scratch.initialize(manifest, start, source.closed_in_parent())
        for day, letter in source.inbox():
            if day > start.day:
                scratch.deliver(letter, day)
        engine = Engine(
            scratch,
            state=start,
            provider=ReplayProvider(source),
            portraits=ReplayPortraits(source),
            civics=ReplayPortraits(source),
            voices=ReplayPortraits(source),
        )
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
        if engine.state != reduce(start, recorded):
            raise ReplayMismatch("state akhir berbeda dari rekaman")
        return ReplayResult(start.day, engine.state.day, len(recorded), engine.state.score)
    finally:
        scratch.close()

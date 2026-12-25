from __future__ import annotations

from typing import Any

from ..models import Observation, ProviderResult, Source
from ..store import RunStore


ANSWERS = frozenset(
    {"decision_made", "portrait_written", "civic_answer", "words_spoken", "words_heard", "letter_sent", "letter_read"}
)


class MissingDecisionTrace(LookupError):
    def __init__(self, decision_id: str):
        super().__init__(f"jejak keputusan {decision_id} hilang dari rekaman")
        self.decision_id = decision_id


class JournalProvider:
    def __init__(self, recording: RunStore):
        self._recording = recording
        self.source: Source = "api" if recording.manifest().config.mode == "live" else "fixture"

    def handles(self, decision_id: str, obs: Any) -> bool:
        return True

    def lost(self, decision_id: str) -> ProviderResult:
        raise MissingDecisionTrace(decision_id)

    def late_bills(self, day: int) -> list[dict[str, Any]]:
        return [e.payload for e in self._recording.events() if e.kind == "energy_corrected" and e.day == day]

    def decide(self, decision_id: str, obs: Any) -> ProviderResult:
        entry = self._recording.journal_entry(decision_id)
        if entry is None or entry[1] is None:
            raise MissingDecisionTrace(decision_id)
        return entry[1]


class ReplayProvider:
    def __init__(self, recording: RunStore):
        self._recording = recording
        self.source: Source = "api" if recording.manifest().config.mode == "live" else "fixture"
        self._sources = {
            e.payload["decision_id"]: e.payload["source"]
            for e in recording.events()
            if e.kind in ANSWERS
        }

    def handles(self, decision_id: str, obs: Observation) -> bool:
        if decision_id not in self._sources:
            raise MissingDecisionTrace(decision_id)
        return self._sources[decision_id] != "rule"

    def lost(self, decision_id: str) -> ProviderResult:
        raise MissingDecisionTrace(decision_id)

    def decide(self, decision_id: str, obs: Observation) -> ProviderResult:
        entry = self._recording.journal_entry(decision_id)
        if entry is None or entry[1] is None:
            raise MissingDecisionTrace(decision_id)
        return entry[1]


class ReplayPortraits(ReplayProvider):
    def handles(self, decision_id: str, obs: Observation) -> bool:
        return decision_id in self._sources
